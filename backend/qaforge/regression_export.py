"""Deterministic TypeScript regression export for the controlled HTTP fixture."""
import json

from .export_policy import NAVIGATION_POLICY
import re

from .http_fixture import ORIGIN, PAGES, allowed

ORACLES = {
    ORIGIN + "/broken": ("HTTP 404", 404, "http-status"),
    ORIGIN + "/status": ("Fixture status initialization failed", 200, "page-error"),
}


def replay_plan(worker: dict, state_id: str) -> dict:
    if worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed":
        raise ValueError("Unsupported fixture report")
    if not re.fullmatch(r"[a-f0-9]{64}", state_id):
        raise ValueError("Invalid state ID")
    matches = [f for f in worker["findings"] if f.get("state_id") == state_id]
    if len(matches) != 1:
        raise ValueError("Finding not found")
    f = matches[0]
    target = f.get("url")
    oracle = ORACLES.get(target)
    path = f.get("path")
    if (oracle is None or f.get("oracle") != "fixture-navigation-v1"
            or f.get("classification") != "confirmed" or f.get("expected") != []
            or f.get("actual") != [oracle[0]] or f.get("http_status") != oracle[1]
            or not isinstance(path, list) or not 1 <= len(path) <= 7
            or not all(isinstance(p, str) and allowed(p) for p in path)
            or path[-1] != target):
        raise ValueError("Unsupported finding")
    expected_replay = {"state_id": state_id, "url": target, "path": path,
                       "http_status": oracle[1], "signals": [oracle[0]], "matches": True}
    if f.get("replay_details") != [expected_replay, expected_replay]:
        raise ValueError("Finding not reproducibly confirmed")
    states = [s for s in worker["states"] if s.get("id") == state_id]
    if len(states) != 1 or states[0].get("path") != path or states[0].get("url") != target:
        raise ValueError("Finding does not match observed state")
    # Only observed verified transitions can authorize a generated click.
    prefix = []
    for destination in path:
        prefix.append(destination)
        if not any(t.get("kind") == "verified_click" and t.get("path") == prefix
                   for t in worker["transitions"]):
            raise ValueError("Unverified click")
    return {"path": path, "url": target, "signals": [oracle[0]], "http_status": oracle[1]}


def export_regression(worker: dict, state_id: str) -> str:
    plan = replay_plan(worker, state_id)
    path = plan["path"]
    oracle = ORACLES[plan["url"]]
    constants = (
        "const origin = " + json.dumps(ORIGIN) + ";\n"
        "const allowed = new Set(" + json.dumps(sorted(ORIGIN + p for p in PAGES)) + ");\n"
        "const path = " + json.dumps(path) + ";\n"
    )
    template = """// QAForge generated regression — fixed synthetic fixture only.
// Run with the repository's isolated export harness; no arbitrary target URLs.
import { test, expect, type Request } from '@playwright/test';

__CONSTANTS__
const proxy = process.env.QAFORGE_FIXTURE_PROXY ?? '';
if (!/^http:\\/\\/127\\.0\\.0\\.1:[0-9]{1,5}$/.test(proxy)) {
  throw new Error('An isolated local fixture proxy is required');
}
test.use({
  browserName: 'chromium',
  launchOptions: { chromiumSandbox: true, proxy: { server: proxy, bypass: '<-loopback>' } },
  serviceWorkers: 'block',
  acceptDownloads: false,
});
test('QAForge regression: __ORACLE__', async ({ page, context }) => {
  test.setTimeout(15000);
  page.setDefaultTimeout(5000);
  const requestLimit = 30;
  const allowedRequest = (r: Request) => r.method() === 'GET' && allowed.has(r.url());
__NAVIGATION_POLICY__
  arm(origin + '/');
  const root = await page.goto(origin + '/', { waitUntil: 'load' });
  verify(origin + '/');
  expect(root?.status(), 'QAForge fixture root').toBe(200);
  let status = root!.status();
  for (const target of path) {
    const href = new URL(target).pathname;
    const link = page.locator('a[href="' + href + '"]');
    await expect(link).toHaveCount(1);
    if (!await link.evaluate(a => a.tagName === 'A' && a.attributes.length === 1 && a.hasAttribute('href')))
      throw new Error('QAForge policy: unapproved navigation control');
    if (errors.length) throw new Error('QAForge policy: unexpected intermediate page error');
    arm(target);
    errors.length = 0;
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === target && r.request().isNavigationRequest()),
      link.click(),
    ]);
    await page.waitForLoadState('load');
    verify(target);
    status = response.status();
  }
  verifySurface();
  expect(status, 'QAForge healthy oracle: HTTP status').toBe(200);
  expect(errors, 'QAForge healthy oracle: no uncaught page errors').toEqual([]);
});
"""
    return template.replace("__CONSTANTS__", constants).replace("__ORACLE__", oracle[2]).replace("__NAVIGATION_POLICY__", NAVIGATION_POLICY)
