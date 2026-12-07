"""Trusted local CLI to recover an expired manifest-bound session.

The caller is responsible for exclusive ownership and verified Docker cleanup.
No HTTP entry point, session creation, transport, restart or target discovery.
"""
import sys

from .target_launch import MAX_PLAN_BYTES


def main():
    try:
        args = sys.argv[1:]
        if len(args) != 3 or args[2] != "cleanup-verified":
            raise ValueError("Invalid controlled recovery operation")
        profile, digest, _ = args
        raw = sys.stdin.buffer.read(MAX_PLAN_BYTES + 3)
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        elif raw.endswith(b"\n"):
            raw = raw[:-1]
        if not 1 <= len(raw) <= MAX_PLAN_BYTES:
            raise ValueError("Invalid controlled recovery manifest size")
        if profile == "static":
            from .target_launch import decode_plan
            from .m2_target_sessions import recover_expired
            plan = decode_plan(raw, digest)
            recover_expired(plan.intent, cleanup_verified=True,
                            expected_manifest_sha256=plan.digest)
        elif profile == "json":
            from .m2_target_json_launch import recover_manifest
            recover_manifest(raw, digest, cleanup_verified=True)
        else:
            raise ValueError("Invalid controlled recovery profile")
        print("Expired manifest-bound session marked failed after verified host cleanup")
    except Exception:
        print("Controlled session recovery denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
