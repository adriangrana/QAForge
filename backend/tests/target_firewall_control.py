"""Test-only nftables control for disposable internal Docker namespaces.

Never use this fixture as a live installer. Fixture addresses are private and
come from the unique internal network created by the trusted host test script.
"""
from base64 import b64encode
from hashlib import sha256
from ipaddress import IPv4Address
import json
import os
import re
import selectors
import socket
import subprocess
import sys
import time

from qaforge.target_firewall import TABLE, _render
from qaforge.target_kernel import _objects, _verify_policy, require_empty_ruleset
from target_fixture_nat import split_fixture_ruleset


def fixture_address(value):
    address = IPv4Address(value)
    if (str(address) != value or not address.is_private or address.is_loopback
            or address.is_link_local or address.is_reserved or address.is_unspecified):
        raise ValueError("Expected private disposable fixture address")
    return value


def capabilities():
    with open("/proc/self/status", encoding="ascii") as stream:
        return dict(line.rstrip().split(":\t", 1) for line in stream if ":\t" in line)


def assert_unprivileged():
    info = capabilities()
    for key in ("CapEff", "CapPrm", "CapBnd", "CapAmb"):
        assert int(info[key], 16) == 0, key
    assert info["NoNewPrivs"] == "1"
    assert {name for _, name in socket.if_nameindex()} == {"lo", "eth0"}


def serve():
    assert_unprivileged()
    with selectors.DefaultSelector() as selector:
        for port in (443, 8443):
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("0.0.0.0", port))
            listener.listen(8)
            selector.register(listener, selectors.EVENT_READ, "tcp")
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("0.0.0.0", 443))
        selector.register(udp, selectors.EVENT_READ, "udp")
        print("Fixture TCP and UDP listeners ready", flush=True)
        end = time.monotonic() + 90
        try:
            while time.monotonic() < end:
                for key, _ in selector.select(timeout=0.5):
                    if key.data == "tcp":
                        peer, _ = key.fileobj.accept()
                        with peer:
                            peer.settimeout(1)
                            peer.sendall(b"ok")
                    else:
                        _, address = key.fileobj.recvfrom(64)
                        key.fileobj.sendto(b"ok", address)
        finally:
            for key in list(selector.get_map().values()):
                key.fileobj.close()


def tcp(address, port):
    # Numeric destinations only. No DNS, proxies or Internet traffic.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as peer:
        peer.settimeout(0.7)
        peer.connect((address, port))
        if peer.recv(2) != b"ok":
            raise AssertionError("Fixture TCP response mismatch")


def udp(address):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.settimeout(0.7)
        peer.connect((address, 443))
        peer.send(b"probe")
        if peer.recv(2) != b"ok":
            raise AssertionError("Fixture UDP response mismatch")


def blocked(operation, *args):
    try:
        operation(*args)
    except OSError:
        return
    raise AssertionError("Unexpected successful connection through kernel firewall")


def before(allowed, denied):
    assert_unprivileged()
    deadline = time.monotonic() + 8
    while True:
        try:
            tcp(allowed, 443)
            tcp(denied, 443)
            tcp(allowed, 8443)
            udp(allowed)
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)
    print("Baseline: both TCP destinations, wrong port and UDP reachable", flush=True)


def after(allowed, denied):
    assert_unprivileged()
    tcp(allowed, 443)
    blocked(tcp, denied, 443)
    blocked(tcp, allowed, 8443)
    blocked(udp, allowed)
    tcp(allowed, 443)
    # The unprivileged process must not be able to change the rules.
    attempt = subprocess.run(["nft", "list", "table", "inet", TABLE],
                             capture_output=True, timeout=5)
    assert attempt.returncode != 0, "Unprivileged nft access unexpectedly allowed"
    print("Kernel enforced exact IPv4 TCP/443 destination; other IP, port and UDP denied", flush=True)


def assert_setup_capability():
    info = capabilities()
    # Only CAP_NET_ADMIN in the disposable shared namespace.
    assert os.geteuid() == os.getegid() == 0
    assert all(int(info[key], 16) == 1 << 12 for key in ("CapEff", "CapPrm", "CapBnd"))
    assert int(info["CapAmb"], 16) == 0
    assert info["NoNewPrivs"] == "1"
    assert {name for _, name in socket.if_nameindex()} == {"lo", "eth0"}


def apply(allowed):
    assert_setup_capability()
    baseline = fixture_baseline(_snapshot())
    subprocess.run(["nft", "-f", "-"], input=_render((allowed,)), text=True,
                   check=True, timeout=5)
    installed = fixture_snapshot(_snapshot(), allowed, os.readlink("/proc/self/ns/net"))
    if installed["docker_nat_sha256"] != baseline:
        raise ValueError("Docker DNS NAT changed during fixture install")
    print("Dedicated namespace firewall installed", flush=True)


def _snapshot():
    return subprocess.run(["nft", "-j", "list", "ruleset"],
                          capture_output=True, check=True, timeout=5).stdout


def _fixture_partition(raw):
    remaining, nat_digest = split_fixture_ruleset(_objects(raw))
    policy = json.dumps({"nftables": [{kind: obj} for kind, obj in remaining]},
                        separators=(",", ":")).encode("ascii")
    return policy, nat_digest


def fixture_baseline(raw):
    policy, nat_digest = _fixture_partition(raw)
    require_empty_ruleset(policy)
    return nat_digest


def fixture_snapshot(raw, allowed, namespace):
    """Verify all kernel objects against the host-selected private fixture IP."""
    allowed = fixture_address(allowed)
    if type(namespace) is not str or not re.fullmatch(r"net:\[\d+\]", namespace):
        raise ValueError("Invalid fixture namespace")
    policy, nat_digest = _fixture_partition(raw)
    digest, counters = _verify_policy(policy, (allowed,))
    return {"schema": "qaforge-fixture-kernel-snapshot-v1",
            "namespace": namespace, "allowed": allowed,
            "policy_sha256": digest, "docker_nat_sha256": nat_digest,
            "snapshot_sha256": sha256(raw).hexdigest(),
            "snapshot_base64": b64encode(raw).decode("ascii"),
            **counters}


def inspect(allowed):
    assert_setup_capability()
    report = fixture_snapshot(_snapshot(), allowed, os.readlink("/proc/self/ns/net"))
    print(json.dumps(report, sort_keys=True, separators=(",", ":")), flush=True)


def main():
    args = sys.argv[1:]
    if args == ["serve"]:
        serve()
    elif args == ["hold"]:
        assert_unprivileged()
        print("Fixture connector namespace ready", flush=True)
        time.sleep(90)
    elif len(args) == 3 and args[0] in ("before", "after"):
        allowed, denied = map(fixture_address, args[1:])
        assert allowed != denied
        (before if args[0] == "before" else after)(allowed, denied)
    elif len(args) == 2 and args[0] == "apply":
        apply(fixture_address(args[1]))
    elif len(args) == 2 and args[0] == "inspect":
        inspect(fixture_address(args[1]))
    else:
        raise SystemExit("Invalid disposable firewall control operation")


if __name__ == "__main__":
    main()
