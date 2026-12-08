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
