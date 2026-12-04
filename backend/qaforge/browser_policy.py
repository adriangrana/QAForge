"""One-shot intended main-frame navigation policy for the fixed fixture.

Browser routing is not the network boundary: redirects and some browser
internals may bypass route callbacks. The non-forwarding fixture and the
isolated worker namespace remain independent enforcement layers.
"""
from playwright.sync_api import Error as PlaywrightError


class NavigationGate:
    def __init__(self, page, report, max_requests):
        self.page = page
        self.report = report
        self.max_requests = max_requests
        self.expected = None
        self.consumed = False
        self.violated = False
        self.closed = False
        page.context.on("page", lambda other: self.reject() if other != page and not self.closed else None)
        page.on("frameattached", lambda _: self.reject() if not self.closed else None)
        page.on("download", lambda _: self.reject() if not self.closed else None)
        page.on("response", self.observe_response)

    def reject(self, reason="scope or method"):
        if not self.violated:
            self.report["denials"].append({"source": "request", "reason": reason})
        self.violated = True

    def observe_response(self, response):
        if not self.closed and (
                300 <= response.status < 400 or response.request.redirected_from is not None):
            self.reject()

    def check(self):
        if (self.violated or len(self.page.context.pages) != 1
                or len(self.page.frames) != 1):
            raise RuntimeError("Unexpected browser navigation or surface")

    def arm(self, url, method="GET"):
        self.check()
        if self.expected is not None:
            raise RuntimeError("Prior navigation not verified")
        self.expected = (url, method)
        self.consumed = False

    def route(self, route, *, allowed_request, reason="scope or method"):
        if self.report["requests"] >= self.max_requests:
            self.reject(reason)
            route.abort()
            return
        self.report["requests"] += 1
        request = route.request
        try:
            permitted = (not self.violated and not self.consumed
                         and self.expected == (request.url, request.method)
                         and request.is_navigation_request()
                         and request.redirected_from is None
                         and request.frame == self.page.main_frame
                         and allowed_request(request))
        except PlaywrightError:
            # Frame identity may be unavailable for a popup's first request.
            permitted = False
        if permitted:
            self.consumed = True
            route.continue_()
        else:
            self.reject(reason)
            route.abort()

    def verify(self, url):
        self.check()
        if (self.expected is None or self.expected[0] != url
                or not self.consumed or self.page.url != url):
            raise RuntimeError("Unverified intended navigation")
        self.expected = None
        self.consumed = False

    def websocket(self, ws):
        self.reject()
        ws.close()

    def finish(self):
        self.check()
        if self.expected is not None:
            raise RuntimeError("Unverified pending navigation")
        self.closed = True


def safe_anchor(locator):
    # The approved fixture links have a single href attribute. In particular
    # target/download/ping/inline handlers and alternate attributes are not
    # authorized actions, even if href itself resolves to a permitted route.
    return locator.evaluate("a => a.tagName === 'A' && a.attributes.length === 1 && a.hasAttribute('href')")
