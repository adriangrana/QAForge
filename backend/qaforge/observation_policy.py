"""Output minimization for the fixed fixture. Not a generic PII detector.

Never persist unknown DOM text, URL parameters, JavaScript messages or exception
details. Evidence is allowed only for a fixed, independently specified document.
"""
from urllib.parse import urljoin

ORIGIN = "http://qaforge-demo.invalid"
TRAP = "http://qaforge-trap.invalid/forbidden"
HEADINGS = {ORIGIN + p: h for p, h in (
    ("/", "Home"), ("/catalog", "Catalog"), ("/status", "Status"), ("/broken", "Resource")
)}
STATUS_ERROR = "Fixture status initialization failed"
VERSION = "fixture-observation-v1"


class UnsafeObservation(RuntimeError):
    """Unapproved observation; never include target content in exception text."""


def page_error(error):
    # The only known fixture oracle is an exact static string.
    return STATUS_ERROR if str(error) == STATUS_ERROR else None


def require_known_errors(errors):
    if any(error is None for error in errors):
        raise UnsafeObservation("Unapproved page error")


def heading_for(url, raw):
    if url not in HEADINGS or raw != HEADINGS[url]:
        raise UnsafeObservation("Unapproved heading")
    return HEADINGS[url]


def scoped_links(url, hrefs):
    links = set()
    denied = False
    for href in hrefs:
        try:
            dest = urljoin(url, href)
        except (ValueError, TypeError):
            denied = True
            continue
        if dest in HEADINGS or dest == TRAP:
            links.add(dest)
        else:
            denied = True
    return sorted(links), denied


def error_summary(error):
    # Do not propagate exception messages or arbitrary class names from a target.
    if isinstance(error, UnsafeObservation):
        return "UnsafeObservation", "Unapproved fixture observation omitted"
    if isinstance(error, RuntimeError):
        return "RuntimeError", "Fixture observation failed"
    if isinstance(error, ValueError):
        return "ValueError", "Fixture validation failed"
    if isinstance(error, OSError):
        return "OSError", "Fixture I/O failed"
    return "Exception", "Fixture operation failed"


def approved_evidence_document(page, status):
    """Allow only exact static evidence documents; refuse any unexpected DOM.

    Intentionally independent of the served fixture HTML, including the script.
    This is not a guarantee of screenshot redaction for arbitrary active pages.
    """
    if page.url == ORIGIN + "/broken" and status == 404:
        expected = '<h1>Resource</h1><a href="/">Home</a>'
    elif page.url == ORIGIN + "/status" and status == 200:
        expected = ('<h1>Status</h1><a href="/">Home</a>'
                    '<script>throw new Error("Fixture status initialization failed")</script>')
    elif page.url == ORIGIN + "/form-submit" and status in (200, 400, 409, 500):
        expected = f"<h1>Fixture validation result</h1><p>HTTP {status}</p>"
    else:
        return False
    return page.evaluate("""() => ({
        head:document.head.innerHTML, body:document.body.innerHTML,
        attrs:[document.documentElement.attributes.length,document.head.attributes.length,
               document.body.attributes.length], frames:window.frames.length,
        forms:document.forms.length
    })""") == {"head": '<meta charset="utf-8">', "body": expected,
               "attrs":[0,0,0], "frames":0, "forms":0}
