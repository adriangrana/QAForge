import pytest
from qaforge.target_scope import ProposedReadScope, validate_ipv4_answers

ORIGIN = "https://example.com"


def test_exact_get_only():
    scope = ProposedReadScope(ORIGIN, ("/", "/catalog", "/catalog/"))
    for path in scope.paths:
        assert scope.matches(ORIGIN + path, "GET")
    for method in ("POST", "PUT", "DELETE", "HEAD", "get"):
        assert not scope.matches(ORIGIN + "/catalog", method)
    for suffix in ("/catalogue", "/catalog/item", "/admin", "", "/catalog?", "/catalog#"):
        assert not scope.matches(ORIGIN + suffix, "GET")


@pytest.mark.parametrize("url", [
    "http://example.com/catalog", "https://example.com.evil.com/catalog",
    "https://example.com@evil.com/catalog", "https://evil.com@example.com/catalog",
    "https://example.com:443/catalog", "https://EXAMPLE.com/catalog",
    "https://example.com./catalog", "https://example.com//catalog",
    "https://example.com/a/../catalog", "https://example.com/%63atalog",
    "https://example.com/catalog?token=x", "https://example.com/catalog#x",
    "https://example.com\\catalog", " https://example.com/catalog",
    "https://exam\nple.com/catalog", "https://127.0.0.1/catalog",
])
def test_ambiguous_or_out_of_scope_url_denied(url):
    assert not ProposedReadScope(ORIGIN, ("/catalog",)).matches(url, "GET")


@pytest.mark.parametrize("origin", [
    "https://127.0.0.1", "https://2130706433", "https://0x7f.0.0.1", "https://[::1]",
    "https://localhost", "https://app.internal", "https://app.test", "https://a.onion",
    "https://xn--example.com", "https://example.com/", "https://example.com:443",
])
def test_origin_rejects_unsupported_host_forms(origin):
    with pytest.raises(ValueError):
        ProposedReadScope(origin, ("/",))


@pytest.mark.parametrize("paths", [(), ("/", "/"), ("/a/../b",), ("/%2f",), ("//",), ("/a?x",), ["/"]])
def test_invalid_allowlists(paths):
    with pytest.raises(ValueError):
        ProposedReadScope(ORIGIN, paths)


def test_public_ipv4_answers_are_deduplicated_and_sorted():
    assert validate_ipv4_answers(("8.8.8.8", "1.1.1.1", "8.8.8.8")) == ("1.1.1.1", "8.8.8.8")


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "100.64.0.1", "192.0.2.1", "0.0.0.0", "224.0.0.1", "240.0.0.1", "255.255.255.255",
    "::1", "::ffff:8.8.8.8", "2001:4860:4860::8888", "008.8.8.8",
])
def test_mixed_answers_fail_closed(address):
    with pytest.raises(ValueError):
        validate_ipv4_answers(("8.8.8.8", address))
