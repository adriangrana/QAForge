from types import SimpleNamespace

import pytest
from qaforge import target_static_explorer as explorer
from qaforge.target_scope import ProposedReadScope

SCOPE = ProposedReadScope("https://example.com", ("/", "/a", "/b", "/unused"))


class Page:
    def __init__(self, docs):
        self.docs = docs
        self.visited = []
        self.url = ""

    def goto(self, url, *, wait_until, timeout):
        assert wait_until == "domcontentloaded" and 1 <= timeout <= 5000
        self.url = url
        self.visited.append(url)
        status, _ = self.docs[url[len(SCOPE.origin):]]
        if isinstance(status, Exception):
            raise status
        return SimpleNamespace(status=status)

    def evaluate(self, script, args):
        assert args == {"origin": SCOPE.origin, "paths": sorted(SCOPE.paths), "limit": 1000}
        return self.docs[self.url[len(SCOPE.origin):]][1]


def links(*paths, truncated=False):
    return {"paths": list(paths), "truncated": truncated}


def run(page, **kw):
    return explorer.explore_static(page, SCOPE, **{"start_path": "/", "max_pages": 4, "seconds": 10, **kw})


def test_deterministic_discovery_cycle_and_unvisited_allowlist():
    page = Page({"/": (200, links("/a", "/b")), "/a": (404, links("/")), "/b": (500, links("/a"))})
    report = run(page)
    assert report.states == (explorer.StaticState("/", 200, "observed"), explorer.StaticState("/a", 404, "observed"), explorer.StaticState("/b", 500, "observed"))
    assert report.observed_links == (("/", "/a"), ("/", "/b"), ("/a", "/"), ("/b", "/a"))
    assert page.visited == [SCOPE.origin+p for p in ("/", "/a", "/b")]
    assert report.stop_reason == "frontier_exhausted"


def test_page_limit_and_truncated_links():
    report = run(Page({"/": (200, links("/a", truncated=True))}), max_pages=1)
    assert report.states == (explorer.StaticState("/", 200, "observed", True),)
    assert report.stop_reason == "page_limit"


@pytest.mark.parametrize("bad", [links("/outside"), links("/b", "/a"), links("/a", "/a"),
                                {"paths": ["/a"], "truncated": 1}, {"paths": ["/a"], "truncated": False, "raw": "private-canary"}])
def test_untrusted_link_result_is_denied(bad):
    page = Page({"/": (200, bad)})
    report = run(page)
    assert report.states == (explorer.StaticState("/", None, "unavailable"),)
    assert not report.observed_links and page.visited == [SCOPE.origin+"/"]
    assert "private-canary" not in repr(report)


def test_network_failure_does_not_leak_or_retry():
    report = run(Page({"/": (RuntimeError("private-canary"), links())}))
    assert report.states == (explorer.StaticState("/", None, "unavailable"),)
    assert "private-canary" not in repr(report)


@pytest.mark.parametrize("kwargs", [{"start_path":"/outside"}, {"max_pages":True}, {"max_pages":0}, {"seconds":46}])
def test_invalid_budget(kwargs):
    page = Page({})
    with pytest.raises(ValueError):
        run(page, **kwargs)
    assert not page.visited


def test_deadline_prevents_new_navigation(monkeypatch):
    ticks=iter([10.0,20.0])
    monkeypatch.setattr(explorer.time,"monotonic",lambda:next(ticks))
    page=Page({})
    report=run(page,seconds=1)
    assert report.stop_reason=="deadline" and not report.states and not page.visited
