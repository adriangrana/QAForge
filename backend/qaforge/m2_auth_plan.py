"""Trusted local synthetic authentication plan preparation; read-only DB."""
import sys
from uuid import UUID

from . import m1_environments
from .auth_plan import prepare_auth_plan


def main():
    try:
        project, environment, identity, confirmation = sys.argv[1:]
        if confirmation != "confirm-synthetic":
            raise ValueError("Explicit confirmation required")
        project, environment = UUID(project), UUID(environment)
        plan = prepare_auth_plan(project, environment, m1_environments.get(project, environment),
                                 identity, confirmed=True)
        sys.stdout.buffer.write(plan.encode() + b"\n" + plan.digest.encode("ascii") + b"\n")
    except Exception:
        print("Synthetic authentication preparation denied", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
