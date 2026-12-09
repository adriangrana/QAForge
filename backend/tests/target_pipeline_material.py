"""Prepare private disposable fixture volumes; never called by production code."""
import os
from pathlib import Path
import stat
import subprocess
import sys

UID = GID = 10001


def require_private(path, owner):
    info = path.stat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != owner
            or stat.S_IMODE(info.st_mode) != 0o700
            or (owner == UID and info.st_gid != GID)):
        raise RuntimeError(f"Fixture directory has unexpected owner/mode: uid={info.st_uid}, gid={info.st_gid}, mode={stat.S_IMODE(info.st_mode):04o}")


def initialize(path):
    if os.geteuid() != 0 or path.is_symlink() or path.stat().st_uid != 0 or any(path.iterdir()):
        raise RuntimeError("Expected empty root-owned disposable fixture directory")
    path.chmod(0o700)
    os.chown(path, UID, GID)
    require_private(path, UID)
    print("Fixture volume initialized: uid=10001 gid=10001 mode=0700", flush=True)


def generate_certificate(path, hostname="example.com"):
    # This helper also runs directly as a file without PYTHONPATH.
    if hostname not in ("example.com", "northstar-clean.qaforge.example",
                        "northstar-defective.qaforge.example"):
        raise ValueError("Unsupported fixture certificate name")
    if os.geteuid() != UID or os.getegid() != GID:
        raise RuntimeError("Certificate generation requires fixture user 10001:10001")
    require_private(path, UID)
    if any(path.iterdir()):
        raise RuntimeError("Expected empty certificate directory")
    key, cert = path / "key.pem", path / "cert.pem"
    previous_umask = os.umask(0o077)
    try:
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=" + hostname, "-addext", "subjectAltName=DNS:" + hostname,
            "-keyout", str(key), "-out", str(cert),
        ], check=True, capture_output=True, timeout=15)
    finally:
        os.umask(previous_umask)
    for file in (key, cert):
        file.chmod(0o600)
        info = file.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != UID or info.st_gid != GID
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size == 0):
            raise RuntimeError("Invalid fixture certificate file ownership/mode")
    print("Ephemeral TLS certificate prepared: uid=10001 gid=10001 mode=0600", flush=True)


def main():
    args = sys.argv[1:]
    if args in (["init", "/ipc"], ["init", "/cert"], ["init", "/connector"], ["init", "/trust"], ["init", "/plan"]):
        initialize(Path(args[1]))
    elif args == ["certificate", "/cert"]:
        generate_certificate(Path(args[1]))
    elif args[:1] == ["certificate-and-trust"] and len(args) in (1, 2):
        generate_certificate(Path("/cert"), args[1] if len(args) == 2 else "example.com")
        trust = Path("/trust")
        require_private(trust, UID)
        if any(trust.iterdir()):
            raise RuntimeError("Expected empty trust volume")
        with (trust / "cert.pem").open("xb") as output:
            output.write(Path("/cert/cert.pem").read_bytes())
        (trust / "cert.pem").chmod(0o600)
        assert sorted(p.name for p in trust.iterdir()) == ["cert.pem"]
    else:
        raise SystemExit("Invalid disposable fixture material operation")


if __name__ == "__main__":
    main()
