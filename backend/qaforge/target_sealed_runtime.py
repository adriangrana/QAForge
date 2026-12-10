"""Trusted role entrypoints for a disconnected manifest-bound deployment.

Only loopback namespaces are accepted. No external connector/broker/browser is
started, no DNS lookup, socket connection or approval claim occurs. The sole
privileged process installs or reads nftables in the exact held namespace.
"""
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time

from .target_firewall import render_public_firewall
from .target_kernel import MAX_RULESET_BYTES, require_empty_ruleset, verify_ruleset
from .target_runtime import PLAN_PATH, load_manifest
from .target_launch import MAX_PLAN_BYTES, decode_plan

PRIVATE_DIRS = ("/plan", "/connector", "/ipc")
UID = 10001
NET_ADMIN = 1 << 12
CHOWN = 1


def _status():
    with open("/proc/self/status", encoding="ascii") as stream:
        return dict(line.rstrip().split(":\t", 1) for line in stream if ":\t" in line)


def sealed_namespace(*, uid, capability=0, expected=None):
    info = _status()
    if (os.geteuid() != uid or os.getegid() != uid
            or any(int(info[k], 16) != capability for k in ("CapEff", "CapPrm", "CapBnd"))
            or int(info["CapAmb"], 16) != 0 or info["NoNewPrivs"] != "1"
            or any(name.startswith("QAFORGE_DB_") for name in os.environ)
            or "QAFORGE_API_TOKEN" in os.environ
            or {name for _, name in socket.if_nameindex()} != {"lo"}):
        raise ValueError("Sealed namespace prerequisites not met")
    # Interface-only check plus absence of IPv4/IPv6 routes via non-loopback.
    for path, index, skip in (("/proc/net/route", 0, 1), ("/proc/net/ipv6_route", -1, 0)):
        rows = Path(path).read_text(encoding="ascii").splitlines()[skip:]
        if any(row.split()[index] != "lo" for row in rows if row.strip()):
            raise ValueError("Unexpected route in sealed namespace")
    namespace = os.readlink("/proc/self/ns/net")
    if not re.fullmatch(r"net:\[\d+\]", namespace) or (expected is not None and namespace != expected):
        raise ValueError("Sealed namespace identity mismatch")
    return namespace


def init_volume(path):
    sealed_namespace(uid=0, capability=CHOWN)
    if path not in PRIVATE_DIRS:
        raise ValueError("Unknown private volume")
    directory = Path(path)
    current = directory.lstat()
    if (not stat.S_ISDIR(current.st_mode) or current.st_uid != 0
            or current.st_gid != 0 or any(directory.iterdir())):
        raise ValueError("Expected empty root-owned private volume")
    directory.chmod(0o700)
    os.chown(directory, UID, UID)
    result = directory.stat()
    if (result.st_uid, result.st_gid, stat.S_IMODE(result.st_mode)) != (UID, UID, 0o700):
        raise ValueError("Private volume initialization failed")


def _nft(*args, raw=None):
    operation = "install-ruleset" if args == ("-f", "-") else "list-ruleset"
    try:
        result = subprocess.run(["nft", *args], input=raw, capture_output=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        # Fixed category only; never expose native diagnostics or manifest bytes.
        print(f"Sealed nft operation failed: {operation}", file=sys.stderr)
        raise
    if len(result.stdout) > MAX_RULESET_BYTES or len(result.stderr) > MAX_RULESET_BYTES:
        raise ValueError("Kernel output exceeds bound")
    return result.stdout


def _kernel_snapshot():
    # JSON emits numeric ports and priorities by default. Avoid full
    # numeric mode changing symbolic conntrack states into bitmasks.
    return _nft("-j", "list", "ruleset")


def read_staged(digest):
    # The unprivileged owner, not the NET_ADMIN role, reads the private plan.
    sealed_namespace(uid=UID)
    return load_manifest(PLAN_PATH, digest).encode()


def _kernel_plan(digest, namespace, raw):
    try:
        sealed_namespace(uid=0, capability=NET_ADMIN, expected=namespace)
        if any(Path(path).exists() for path in (*PRIVATE_DIRS, "/cert", "/trust")):
            raise ValueError("Privileged helper must not mount runtime material")
    except (ValueError, OSError):
        print("Sealed kernel namespace prerequisites denied", file=sys.stderr)
        raise
    try:
        return decode_plan(raw, digest)
    except ValueError:
        print("Sealed kernel manifest input denied", file=sys.stderr)
        raise


def install(digest, namespace, raw):
    plan = _kernel_plan(digest, namespace, raw)
    require_empty_ruleset(_kernel_snapshot())
    firewall = render_public_firewall(plan.binding.addresses).encode("ascii")
    _nft("-f", "-", raw=firewall)
    # Installation success is deliberately not verification.
    return {"manifest_sha256": plan.digest, "namespace": namespace,
            "firewall_sha256": sha256(firewall).hexdigest(), "installed": True,
            "kernel_verified": False, "external_execution": False}


def inspect(digest, namespace, raw):
    plan = _kernel_plan(digest, namespace, raw)
    snapshot = _kernel_snapshot()
    try:
        semantic = verify_ruleset(snapshot, plan.binding.addresses)
    except (ValueError, TypeError, KeyError, RecursionError):
        # Private host artifact only. No raw target response, credentials or
        # public traffic; retain the exact bounded kernel bytes on failure.
        print(json.dumps({"schema": "qaforge-sealed-kernel-rejection-v1",
                          "manifest_sha256": plan.digest, "namespace": namespace,
                          "kernel_snapshot_base64": b64encode(snapshot).decode("ascii")},
                         sort_keys=True, separators=(",", ":")))
        raise ValueError("Kernel policy verification denied") from None
    return {"schema": "qaforge-sealed-kernel-evidence-v1", "session_id": str(plan.intent.id),
            "manifest_sha256": plan.digest, "namespace": namespace, "addresses": list(plan.binding.addresses),
            "firewall_sha256": sha256(render_public_firewall(plan.binding.addresses).encode("ascii")).hexdigest(),
            "kernel_snapshot_sha256": sha256(snapshot).hexdigest(), "kernel_policy_sha256": semantic,
            "kernel_snapshot_base64": b64encode(snapshot).decode("ascii"),
            "kernel_verified": True, "network_sealed": True, "external_execution": False}


def hold():
    namespace = sealed_namespace(uid=UID)
    if any(Path(path).exists() for path in (*PRIVATE_DIRS, "/cert", "/trust")):
        raise ValueError("Holder must not mount runtime material")
    print(namespace, flush=True)
    time.sleep(180)


def main():
    try:
        args = sys.argv[1:]
        if args == ["hold"]:
            hold()
        elif len(args) == 2 and args[0] == "init-volume":
            init_volume(args[1])
            print("Private volume initialized")
        elif len(args) == 2 and args[0] == "read-staged":
            sys.stdout.buffer.write(read_staged(args[1]))
        elif len(args) == 3 and args[0] in ("install", "inspect"):
            raw = sys.stdin.buffer.read(MAX_PLAN_BYTES + 1)
            report = (install if args[0] == "install" else inspect)(args[1], args[2], raw)
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
        elif len(args) == 2 and args[0] == "unprivileged":
            sealed_namespace(uid=UID, expected=args[1])
            result = subprocess.run(["nft", "-j", "list", "ruleset"], capture_output=True, timeout=5)
            if result.returncode == 0:
                raise ValueError("Unprivileged nft access unexpectedly allowed")
            print("Unprivileged namespace access denied")
        else:
            raise ValueError("Unsupported sealed role operation")
    except Exception:
        print("Sealed role operation denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
