"""Read-only static deployment blueprint from a verified launch manifest.

This describes required role separation and exact public firewall bytes; it
does not install rules, create containers, grant authorization or dial.
The future provisioner must validate the actual kernel and mount topology,
the independently reviewed IP set, immutable image IDs and host ownership.
"""
from hashlib import sha256
import json

from .target_firewall import render_public_firewall
from .target_launch import decode_plan


def provisioning_review(raw, expected_sha256):
    plan = decode_plan(raw, expected_sha256)
    firewall = render_public_firewall(plan.binding.addresses)
    # No secrets, arbitrary image names, commands, Docker socket or mount paths
    # supplied by a caller. The host still needs to enforce this boundary.
    roles = [
        {"role": "holder", "network": "dedicated-egress", "uid": 10001,
         "capabilities": [], "mounts": [], "database_access": False},
        # Host supplies the exact validated manifest via bounded stdin.
        {"role": "firewall-installer", "network": "holder-namespace", "uid": 0,
         "capabilities": ["NET_ADMIN"], "mounts": [], "database_access": False},
        {"role": "connector", "network": "holder-namespace", "uid": 10001,
         "capabilities": [], "mounts": ["connector:rw", "plan:ro"], "database_access": False},
        {"role": "broker", "network": "internal-storage", "uid": 10001,
         "capabilities": [], "mounts": ["connector:ro", "ipc:rw", "plan:ro"], "database_access": True},
        {"role": "browser", "network": "none", "uid": 10001,
         "capabilities": [], "mounts": ["ipc:ro", "plan:ro"], "database_access": False},
    ]
    review = {"schema": "qaforge-static-provisioning-review-v1",
              "manifest_sha256": plan.digest, "session_id": str(plan.intent.id),
              "egress_sha256": plan.binding.digest,
              "addresses": list(plan.binding.addresses),
              "max_requests": plan.intent.max_requests, "seconds": plan.intent.seconds,
              "firewall_sha256": sha256(firewall.encode("ascii")).hexdigest(),
              "roles": roles, "external_execution": False,
              "kernel_verified": False, "images_verified": False,
              "authorization_is_runtime": True}
    return json.dumps(review, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
