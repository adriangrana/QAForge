"""Versioned semantic action and state for the explicitly approved fixture dialog.

The modal is a bounded local DOM interaction, not an arbitrary button crawler.
"""
import hashlib
import json

DIALOG_URL = "http://qaforge-demo.invalid/catalog"
DIALOG_ID = "fixture-details"
OPEN_ID = "fixture-open-details"
ACTION = {"kind": "open_dialog", "control_id": OPEN_ID, "dialog_id": DIALOG_ID}
SEMANTIC = {"kind": "dialog", "id": DIALOG_ID, "open": True}
SEMANTIC_VERSION = "fixture-dialog-v1"
DIALOG_HTML = (
    '<button id="fixture-open-details" type="button" aria-controls="fixture-details" '
    'aria-haspopup="dialog">Product details</button>'
    '<dialog id="fixture-details" aria-label="Product details">'
    '<p>Product details</p></dialog>'
    '<script>document.getElementById("fixture-open-details").addEventListener("click",'
    '()=>document.getElementById("fixture-details").showModal());</script>'
)


def state_id(base_id):
    canonical = json.dumps([SEMANTIC_VERSION, base_id, SEMANTIC], sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def inspect_dialog(page, base, responses, errors, step, check, emit):
    """Verify an exact approved semantic control, then observe its DOM state."""
    if page.url != DIALOG_URL or base["status"] != 200 or errors:
        raise RuntimeError("Unexpected dialog source")
    control = page.locator("#" + OPEN_ID)
    dialog = page.locator("#" + DIALOG_ID)
    if (control.count() != 1 or dialog.count() != 1
            or not control.is_visible() or not control.is_enabled()
            or control.evaluate("""b => ({
                attrs:b.getAttributeNames().sort(),
                tag:b.tagName, type:b.type, controls:b.getAttribute('aria-controls'),
                popup:b.getAttribute('aria-haspopup'), inForm:b.form!==null
            })""") != {"attrs":["aria-controls","aria-haspopup","id","type"],
                         "tag":"BUTTON","type":"button","controls":DIALOG_ID,
                         "popup":"dialog","inForm":False}
            or dialog.evaluate("d => [d.tagName,d.open,d.getAttribute('aria-label')]")
            != ["DIALOG",False,"Product details"]):
        raise RuntimeError("Unknown or ambiguous semantic control")
    prior = list(responses)
    timeout = step()
    emit("semantic_action_started", url=DIALOG_URL)
    control.click(timeout=timeout)
    check()
    if (page.url != DIALOG_URL or responses != prior or errors
            or dialog.evaluate("d => [d.tagName,d.open,d.getAttribute('aria-label')]")
            != ["DIALOG",True,"Product details"] or not dialog.is_visible()):
        raise RuntimeError("Semantic action did not produce the approved state")
    emit("semantic_action_verified", url=DIALOG_URL)
    return {
        **base, "id": state_id(base["id"]), "heading": "Product details",
        "links": [], "semantic": SEMANTIC.copy(),
    }


def transition(base, modal):
    return {"from": base["id"], "to": modal["id"], "kind": "verified_semantic_click",
            "path": list(base["path"]), "action": ACTION.copy()}


def validate_graph(worker):
    """Preserve historical 4/7 reports; strictly validate the added typed edge."""
    states, edges = worker["states"], worker["transitions"]
    ordinary = [s for s in states if isinstance(s, dict) and "semantic" not in s]
    semantic = [s for s in states if isinstance(s, dict) and "semantic" in s]
    nav = [e for e in edges if isinstance(e, dict) and e.get("kind") == "verified_click"]
    extra = [e for e in edges if isinstance(e, dict) and e.get("kind") == "verified_semantic_click"]
    if len(ordinary)+len(semantic) != len(states) or len(nav)+len(extra) != len(edges):
        raise ValueError("Invalid graph types")
    if len(ordinary) != 4 or len(nav) != 7:
        raise ValueError("Unexpected navigation fixture graph")
    version = worker.get("semantic_version")
    if version is None:
        if semantic or extra:
            raise ValueError("Missing semantic version")
    else:
        if version != SEMANTIC_VERSION or len(semantic) != 1 or len(extra) != 1:
            raise ValueError("Unexpected semantic fixture graph")
        bases = [s for s in ordinary if s.get("url") == DIALOG_URL]
        if len(bases) != 1:
            raise ValueError("Missing dialog source")
        base = bases[0]
        if (not isinstance(base.get("id"), str) or not isinstance(base.get("path"), list)
                or base.get("status") != 200 or base.get("signals") != []):
            raise ValueError("Invalid dialog source")
        expected = {**base, "id": state_id(base["id"]), "heading":"Product details",
                    "links": [], "semantic":SEMANTIC}
        if semantic[0] != expected or extra[0] != transition(base, expected):
            raise ValueError("Invalid semantic state or typed transition")
        if expected["id"] in {s.get("id") for s in ordinary}:
            raise ValueError("Semantic identity collision")
    return ordinary, nav
