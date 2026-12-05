"""Read-only UI anomaly probe for controlled synthetic documents.

No click, navigation, screenshot, selector, text, URL or input value is emitted.
An observation is a candidate, not a confirmed defect or a reusable locator.
The caller must enforce trusted document scope and browser deadlines independently.
"""
from __future__ import annotations

from typing import Any

VERSION = "ui-probe-v1"
MAX_ELEMENTS = 1000
MAX_CANDIDATES = 100
CODES = {"UI_BROKEN_IMAGE", "UI_HORIZONTAL_OVERFLOW", "UI_TEXT_CLIPPED", "UI_CONTROL_OBSTRUCTED"}

# Fixed code, not target-provided JavaScript. Only used on our own fixture.
_SCRIPT = r"""() => {
    const width = document.documentElement.clientWidth;
    const height = document.documentElement.clientHeight;
    const candidates = [];
    let candidateLimit = false;
    let scanned = 0;
    const add = (code, index, pixels = null) => {
        if (candidates.length === 100) { candidateLimit = true; return; }
        candidates.push({code, index, pixels});
    };
    const bounded = n => Math.min(1000000, Math.max(0, Math.ceil(n)));
    const overflow = document.documentElement.scrollWidth - width;
    if (overflow > 2) add('UI_HORIZONTAL_OVERFLOW', null, bounded(overflow));
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
    // Avoid claiming background controls are broken when a modal intentionally
    // intercepts input. Other deliberate overlays remain possible false positives.
    const modal = document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]');
    const visible = (el, style, rect) => {
        if (rect.width <= 0 || rect.height <= 0 || style.visibility !== 'visible') return false;
        return el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true,
            contentVisibilityAuto: true});
    };
    let el;
    while ((el = walker.nextNode()) && scanned < 1000) {
        const index = scanned++;
        const style = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        if (!visible(el, style, r)) continue;
        if (el.tagName === 'IMG' && el.complete && el.naturalWidth === 0 && el.currentSrc)
            add('UI_BROKEN_IMAGE', index);
        // A narrow heuristic, not general typography analysis. Intentional
        // ellipsis, child layouts, scrollable fields and offscreen content excluded.
        const inViewport = r.left >= 0 && r.top >= 0 && r.right <= width && r.bottom <= height;
        if (!inViewport || (modal && !modal.contains(el))) continue;
        if (['SPAN','P','DIV','LABEL','BUTTON','A'].includes(el.tagName) &&
            el.childElementCount === 0 && el.childNodes.length === 1 &&
            el.firstChild.nodeType === Node.TEXT_NODE && el.clientWidth > 0 &&
            ['hidden','clip'].includes(style.overflowX) && style.textOverflow === 'clip' &&
            style.whiteSpace === 'nowrap' && el.scrollWidth - el.clientWidth > 2)
            add('UI_TEXT_CLIPPED', index, bounded(el.scrollWidth - el.clientWidth));
        if (!el.matches('button, a[href], input:not([type="hidden"]), select, textarea') ||
            el.matches(':disabled, [aria-disabled="true"]') || el.closest('[inert]') ||
            style.pointerEvents === 'none' || r.width < 8 || r.height < 8) continue;
        const points = [[.5,.5],[.25,.25],[.75,.25],[.25,.75],[.75,.75]];
        if (points.every(([x,y]) => {
            const hit = document.elementFromPoint(r.left+r.width*x, r.top+r.height*y);
            return hit && hit !== el && !el.contains(hit) && !hit.contains(el);
        })) add('UI_CONTROL_OBSTRUCTED', index);
    }
    return {version:'ui-probe-v1', viewport:{width,height}, scanned,
        truncated:el !== null || candidateLimit, candidates};
}"""


def validate_snapshot(snapshot: Any) -> dict:
    def require(condition: bool) -> None:
        if not condition:
            raise ValueError("Invalid UI probe observation")

    require(isinstance(snapshot, dict) and set(snapshot) == {
        "version", "viewport", "scanned", "truncated", "candidates"})
    require(snapshot["version"] == VERSION)
    viewport = snapshot["viewport"]
    require(isinstance(viewport, dict) and set(viewport) == {"width", "height"})
    require(all(type(v) is int and 1 <= v <= 10000 for v in viewport.values()))
    scanned = snapshot["scanned"]
    require(type(scanned) is int and 0 <= scanned <= MAX_ELEMENTS)
    require(type(snapshot["truncated"]) is bool)
    candidates = snapshot["candidates"]
    require(isinstance(candidates, list) and len(candidates) <= MAX_CANDIDATES)
    seen = set()
    for candidate in candidates:
        require(isinstance(candidate, dict) and set(candidate) == {"code", "index", "pixels"})
        code, index, pixels = candidate["code"], candidate["index"], candidate["pixels"]
        require(isinstance(code, str) and code in CODES)
        require(index is None if code == "UI_HORIZONTAL_OVERFLOW" else type(index) is int and 0 <= index < scanned)
        require(type(pixels) is int and 3 <= pixels <= 1000000 if code in {
            "UI_HORIZONTAL_OVERFLOW", "UI_TEXT_CLIPPED"} else pixels is None)
        require((code, index) not in seen)
        seen.add((code, index))
    return snapshot


def inspect_page(page: Any) -> dict:
    """Return a bounded typed snapshot; use only with approved fixture content."""
    return validate_snapshot(page.evaluate(_SCRIPT))
