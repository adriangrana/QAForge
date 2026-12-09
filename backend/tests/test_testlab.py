from http.client import HTTPConnection
import json
from threading import Thread

import pytest
from testlab.app import LabServer, PATHS, response


@pytest.mark.parametrize("variant,expected", [("clean", [200, 200, 200, 200]),
                                               ("defective", [200, 404, 500, 200])])
def test_real_lab_http(variant, expected):
    with LabServer(("127.0.0.1", 0), variant) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def request(method, path, body=None):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                conn.request(method, path, body=body)
                res = conn.getresponse()
                raw = res.read()
                assert int(res.getheader("Content-Length")) == len(raw)
                return res.status, res.getheader("Content-Type"), raw
            finally:
                conn.close()
        try:
            for path, code in zip(PATHS, expected):
                status, content_type, raw = request("GET", path)
                assert status == code
                assert content_type == "text/html; charset=utf-8"
                assert all(f'href="{p}"'.encode() in raw for p in PATHS)
            before = request("GET", "/api/products")
            assert before[:2] == (200, "application/json")
            assert json.loads(before[2])["products"][0]["stock"] == (12 if variant == "clean" else -1)
            for verb in ("POST", "PUT", "PATCH", "DELETE"):
                assert request(verb, "/api/products", b"fake")[0] == 405
            assert request("GET", "/api/products") == before
            assert request("GET", "/unknown")[0] == 404
        finally:
            server.shutdown()
            thread.join(3)
            assert not thread.is_alive()


def test_variants_are_strict_and_payloads_deterministic():
    with pytest.raises(ValueError):
        response("unknown", "/")
    for variant in ("clean", "defective"):
        assert response(variant, "/api/summary") == response(variant, "/api/summary")
        assert response(variant, "/catalog?extra=1")[0] == 404


def test_split_topology_fixture_import_and_exact_lab_scope():
    # The actual native fixture is imported before any Docker topology starts.
    # Catch missing imports or invalid module-level scope declarations here.
    from target_split_topology import LAB_SCOPE, LOGICAL_IP, SCOPE
    from qaforge.target_scope import ProposedReadScope

    assert type(LAB_SCOPE) is ProposedReadScope
    assert LAB_SCOPE.origin == SCOPE.origin == "https://example.com"
    assert LAB_SCOPE.paths == PATHS
    assert LOGICAL_IP == "1.1.1.1"
    assert SCOPE.paths == ("/", "/catalog")
    for path in PATHS:
        assert LAB_SCOPE.matches(LAB_SCOPE.origin + path, "GET")
        assert not LAB_SCOPE.matches(LAB_SCOPE.origin + path, "POST")
    assert not LAB_SCOPE.matches(LAB_SCOPE.origin + "/api/products", "GET")



def test_operator_lab_reserved_identities_match_actual_server():
    from qaforge.lab_profile import ORIGINS, PATHS as APPROVED, lab_scope, profile_for, require_lab_policy
    from testlab.app import PILOT_HOSTS
    from uuid import uuid4

    assert APPROVED == PATHS
    for variant, origin in ORIGINS.items():
        assert origin == "https://" + PILOT_HOSTS[variant]
        assert lab_scope(variant).paths == PATHS
        assert profile_for(origin) == variant
        assert require_lab_policy({"origin": origin, "paths": list(PATHS),
                                   "max_requests": 4, "validity_hours": 1}) == variant
        with LabServer(("127.0.0.1", 0), variant, pilot=True, pilot_host=PILOT_HOSTS[variant]) as server:
            assert server.pilot_host == PILOT_HOSTS[variant]
    assert profile_for("https://example.com") is None
    with pytest.raises(ValueError):
        lab_scope("https://example.com")
    with pytest.raises(ValueError):
        LabServer(("127.0.0.1", 0), "clean", pilot=True, pilot_host=PILOT_HOSTS["defective"])
    with pytest.raises(ValueError):
        require_lab_policy({"origin": ORIGINS["clean"], "paths": ["/"], "max_requests": 4, "validity_hours": 1})
