"""Fixed private lab identities; no external target address accepted."""
from .target_scope import ProposedReadScope

ORIGINS = {
    "clean": "https://northstar-clean.qaforge.example",
    "defective": "https://northstar-defective.qaforge.example",
}
PATHS = ("/", "/catalog", "/orders", "/support")
REQUESTS = 4
SECONDS = 35
HOURS = 1


def profile_for(origin):
    return next((profile for profile, value in ORIGINS.items() if value == origin), None)


def lab_scope(profile):
    if type(profile) is not str or profile not in ORIGINS:
        raise ValueError("Unknown lab profile")
    return ProposedReadScope(ORIGINS[profile], PATHS)


def require_lab_policy(row):
    profile = profile_for(row["origin"])
    if (profile is None or tuple(row["paths"]) != PATHS
            or row["max_requests"] != REQUESTS or row["validity_hours"] != HOURS):
        raise ValueError("Invalid fixed lab policy")
    return profile
