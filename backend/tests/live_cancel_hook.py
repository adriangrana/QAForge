"""Test-only sitecustomize: hold a live browser after an observed synthetic POST.

Copied as sitecustomize.py only into the live-cancel-tests image. The default
worker does not load this file. Keep the normal supervisor deadline and
dispatcher unchanged; never introduce a production pause flag.
"""
import time

from qaforge import activity

_original = activity.stdout_event
_held = False


def hold_after_form_response(event):
    global _held
    _original(event)
    if event["kind"] == "form_submitted" and not _held:
        _held = True
        # The worker is synchronously inside its live browser context.
        # The verified response is already emitted and can be persisted by
        # the real dispatcher. The host must cancel before this pause ends.
        time.sleep(20)


activity.stdout_event = hold_after_form_response
