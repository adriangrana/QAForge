"""Trusted broker terminal control, independent of browser request counts.

The marker belongs to a fresh broker-private filesystem, never the browser
IPC volume. Only the trusted host may publish a terminal decision. This is
not a container launcher or a substitute for hard host-side cleanup.
"""
import os
from pathlib import Path
import socket
import stat
import sys
import tempfile
import time

TERMINAL_PATH = Path('/tmp/qaforge-launch-terminal')
REASONS = frozenset({'completed', 'failed', 'cancelled'})


def publish_terminal(path, reason):
    if type(reason) is not str or reason not in REASONS:
        raise ValueError('Invalid terminal decision')
    path = Path(path)
    # Publish only a fully written file, once, without replacing an old marker.
    fd, temporary = tempfile.mkstemp(prefix='.terminal-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(reason.encode('ascii'))
        os.link(temporary, path, follow_symlinks=False)
    finally:
        os.unlink(temporary)


def read_terminal(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or not 1 <= metadata.st_size <= 9:
            raise ValueError('Invalid terminal marker')
        raw = stream.read(10)
    if raw not in {reason.encode('ascii') for reason in REASONS}:
        raise ValueError('Invalid terminal marker')
    return raw.decode('ascii')


def serve_until_terminal(listener, serve, *, deadline, path=TERMINAL_PATH):
    """Accept zero or more requests until a trusted terminal decision or timeout.

    Callers retain the existing per-request policy and absolute I/O deadline.
    This loop does not instantly interrupt an already dispatched operation.
    """
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Broker lifetime exceeded')
        reason = read_terminal(path)
        if reason is not None:
            return reason
        listener.settimeout(min(0.1, remaining))
        try:
            peer, _ = listener.accept()
        except socket.timeout:
            continue
        with peer:
            if time.monotonic() >= deadline:
                raise TimeoutError('Broker lifetime exceeded')
            reason = read_terminal(path)
            if reason is not None:
                return reason
            serve(peer)


def serve_private_socket(address, serve, *, deadline, path=TERMINAL_PATH, ready=lambda: None):
    """Serve in a fresh role-private volume; never reuse an old socket.

    The caller owns OS network/mount isolation and the absolute deadline.
    The terminal file is not located in the shared IPC directory.
    """
    address = Path(address)
    parent = os.lstat(address.parent)
    if (not stat.S_ISDIR(parent.st_mode) or stat.S_IMODE(parent.st_mode) != 0o700
            or parent.st_uid != os.geteuid()):
        raise ValueError('Private socket directory required')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(address))
        os.chmod(address, 0o600)
        listener.listen(2)
        ready()
        return serve_until_terminal(listener, serve, deadline=deadline, path=path)


def main():
    try:
        role, digest, reason = sys.argv[1:]
        if role != 'signal':
            raise ValueError('Unsupported lifecycle operation')
        from .target_runtime import PLAN_PATH, load_manifest
        load_manifest(PLAN_PATH, digest)
        publish_terminal(TERMINAL_PATH, reason)
        print('Trusted terminal decision published')
    except Exception:
        print('Terminal decision denied', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
