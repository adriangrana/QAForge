"""Independent generator, exact browser guard and non-forwarding fixture policy controls."""
from copy import deepcopy
from http.client import HTTPConnection
from types import SimpleNamespace
from urllib.parse import urlsplit, urlencode

import pytest

from qaforge.form_contract import FIELDS, FORM_ROUTE, generate_cases, decode_payload, validate_suite
from qaforge.form_runner import permit_submission
from qaforge.http_fixture import ORIGIN, fixture


def test_generator_and_request_guard():
    plan = generate_cases(FIELDS)
    assert plan == generate_cases(deepcopy(FIELDS))
    assert [case["expected"] for case in plan] == [400, 400, 400, 200, 200, 409]
    assert len(plan[2]["name"]) == FIELDS["name"]["minlength"] - 1
    assert len(plan[3]["name"]) == FIELDS["name"]["minlength"]
    assert len(plan[4]["name"]) == FIELDS["name"]["maxlength"]
    altered = deepcopy(FIELDS)
    altered["name"]["maxlength"] = 80
    with pytest.raises(ValueError):
        generate_cases(altered)
    values = {k: plan[3][k] for k in ("name", "email")}
    request = SimpleNamespace(method="POST", url=ORIGIN + FORM_ROUTE,
                              post_data_buffer=urlencode(values).encode(),
                              headers={"content-type":"application/x-www-form-urlencoded"},
                              is_navigation_request=lambda: True)
    assert permit_submission(request, values, 0)
    assert not permit_submission(request, None, 0)
    assert not permit_submission(request, values, 1)
    assert not permit_submission(request, {"name":"a","email":values["email"]}, 0)
    for field, value in (("url", ORIGIN + "/catalog"), ("method", "PUT"),
                         ("url", "http://qaforge-trap.invalid/forbidden"),
                         ("post_data_buffer", b"name=aa&email=real%40outside.invalid"),
                         ("post_data_buffer", b"name=aa&email=qa%40example.invalid&x=1"),
                         ("headers", {"content-type": "application/json"}),
                         ("is_navigation_request", lambda: False)):
        changed = SimpleNamespace(**{**vars(request), field:value})
        assert not permit_submission(changed, values, 0)
    assert decode_payload(b"name=aa&name=aa", "application/x-www-form-urlencoded") is None


@pytest.mark.parametrize("forms", [False, True])
def test_proxy_independent_form_denials(forms):
    with fixture(defective=False, forms=forms, max_requests=20) as (proxy, audit):
        def send(method, url, payload, content_type="application/x-www-form-urlencoded"):
            conn = HTTPConnection("127.0.0.1", urlsplit(proxy).port, timeout=5)
            try:
                conn.request(method, url, body=payload,
                             headers={"Host":"qaforge-demo.invalid", "Content-Type":content_type})
                response = conn.getresponse()
                response.read()
                return response.status
            finally:
                conn.close()
        values = {k: generate_cases(FIELDS)[3][k] for k in ("name", "email")}
        body = urlencode(values).encode()
        assert send("POST", ORIGIN + FORM_ROUTE, body) == (200 if forms else 403)
        assert send("POST", ORIGIN + "/catalog", body) == 403
        assert send("POST", "http://qaforge-trap.invalid/forbidden", body) == 403
        assert send("POST", ORIGIN + FORM_ROUTE, b"name=aa&email=real%40outside.invalid") == 403
        assert send("POST", ORIGIN + FORM_ROUTE, body + b"&extra=x") == 403
        assert send("POST", ORIGIN + FORM_ROUTE, body, "application/json") == 403
        assert send("POST", ORIGIN + FORM_ROUTE, b"x"*257) == 403
        assert send("PUT", ORIGIN + FORM_ROUTE, body) == 403
        assert send("GET", ORIGIN + FORM_ROUTE, b"") == 403
        assert audit.get("form_posts", 0) == int(forms)
        assert audit["denied"] == 9 - int(forms)


def test_persisted_contract_rejects_false_confirmation():
    cases = [{"id": c["id"], "expected": c["expected"], "observed": c["expected"],
              "classification": "passed", "replays": []} for c in generate_cases(FIELDS)]
    suite = {"contract":"http-demo-form-v1", "cases":cases}
    validate_suite(suite, {"form_posts":6})
    cases[3].update(observed=500, replays=[500,200], classification="confirmed")
    with pytest.raises(ValueError):
        validate_suite(suite, {"form_posts":8})
    cases[3]["classification"] = "diverged"
    validate_suite(suite, {"form_posts":8})
    with pytest.raises(ValueError):
        validate_suite(suite, {"form_posts":7})


def test_form_evidence_metadata_is_bounded_and_confirmed_only():
    cases = [{"id": c["id"], "expected": c["expected"], "observed": c["expected"],
              "classification": "passed", "replays": []} for c in generate_cases(FIELDS)]
    suite = {"contract":"http-demo-form-v1", "cases":cases}
    digest = "a" * 64
    evidence = {"kind":"fixture_screenshot", "file":"http-evidence-test/"+digest+".png",
                "sha256":digest, "bytes":8000, "replay":2}
    cases[3].update(observed=500, replays=[500,500], classification="confirmed",
                    evidence=[evidence], evidence_omission=None)
    validate_suite(suite, {"form_posts":8})
    for field, invalid in (("file","../secret.png"), ("sha256","b"*64),
                           ("replay",1), ("bytes",524289), ("kind","unknown")):
        altered = deepcopy(suite)
        altered["cases"][3]["evidence"][0][field] = invalid
        with pytest.raises(ValueError):
            validate_suite(altered, {"form_posts":8})
    altered = deepcopy(suite)
    altered["cases"][4].update(evidence=[evidence], evidence_omission=None)
    with pytest.raises(ValueError):
        validate_suite(altered, {"form_posts":8})
    altered = deepcopy(suite)
    altered["cases"][3]["evidence"] = [evidence, evidence]
    with pytest.raises(ValueError):
        validate_suite(altered, {"form_posts":8})
    # Legacy reports have no image metadata and must remain exportable/replayable.
    del cases[3]["evidence"], cases[3]["evidence_omission"]
    validate_suite(suite, {"form_posts":8})
