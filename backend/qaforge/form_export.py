"""Deterministic regression source for confirmed synthetic form contract defects."""
import json

from .export_policy import NAVIGATION_POLICY

from .form_contract import FIELDS, FORM_PAGE, FORM_ROUTE, generate_cases, validate_suite
from .http_fixture import ORIGIN


def form_replay_plan(worker: dict, case_id: str) -> dict:
    if worker.get("fixture") != "http-demo-v1" or worker.get("status") != "completed":
        raise ValueError("Unsupported fixture report")
    suite = worker.get("form_suite")
    validate_suite(suite, worker.get("transport_audit"))
    observation = next((c for c in suite["cases"] if c["id"] == case_id), None)
    if observation is None or observation["classification"] != "confirmed":
        raise ValueError("Confirmed form finding not found")
    plan = next(c for c in generate_cases(FIELDS) if c["id"] == case_id)
    return {**plan, "observed": observation["observed"]}


def export_form_regression(worker: dict, case_id: str) -> str:
    plan = form_replay_plan(worker, case_id)
    constants = (
        "const pageUrl = " + json.dumps(ORIGIN + FORM_PAGE) + ";\n"
        "const submitUrl = " + json.dumps(ORIGIN + FORM_ROUTE) + ";\n"
        "const values = " + json.dumps({k: plan[k] for k in ("name", "email")}) + ";\n"
        "const expected = " + str(plan["expected"]) + ";\n"
    )
    template = r"""// QAForge generated regression — explicitly authorized stateless fixture only.
// Execute inside the repository's isolated, non-forwarding fixture harness.
import { test, expect, type Request } from '@playwright/test';

__CONSTANTS__
const proxy = process.env.QAFORGE_FIXTURE_PROXY ?? '';
if (!/^http:\/\/127\.0\.0\.1:[0-9]{1,5}$/.test(proxy)) {
  throw new Error('An isolated local fixture proxy is required');
}
test.use({
  browserName: 'chromium',
  launchOptions: { chromiumSandbox: true, proxy: { server: proxy, bypass: '<-loopback>' } },
  serviceWorkers: 'block',
  acceptDownloads: false,
});
test('QAForge regression: form-__CASE__', async ({ page, context }) => {
  test.setTimeout(15000);
  page.setDefaultTimeout(5000);
  const requestLimit = 10;
  let posts = 0;
  const allowedRequest = (request: Request) => {
    if (request.method() === 'GET') return request.url() === pageUrl;
    if (posts !== 0 || request.method() !== 'POST' || request.url() !== submitUrl
        || request.headers()['content-type'] !== 'application/x-www-form-urlencoded') return false;
    const body = request.postDataBuffer();
    if (!body || body.length > 256 || !body.every(byte => byte < 128)) return false;
    const entries = Array.from(new URLSearchParams(body.toString('ascii')).entries());
    if (entries.length !== 2
        || entries.filter(([k,v]) => k === 'name' && v === values.name).length !== 1
        || entries.filter(([k,v]) => k === 'email' && v === values.email).length !== 1) return false;
    posts++;
    return true;
  };
__NAVIGATION_POLICY__
  arm(pageUrl);
  const root = await page.goto(pageUrl, { waitUntil: 'load' });
  verify(pageUrl);
  expect(root?.status(), 'QAForge fixture form page').toBe(200);
  if (errors.length) throw new Error('QAForge policy: unexpected form page error');
  const form = page.locator('form');
  await expect(form).toHaveCount(1);
  const schema = await form.evaluate(f => {
    const x = f as HTMLFormElement;
    return {
      id: x.id, action: x.action, method: x.method, enctype: x.enctype,
      attrs: x.getAttributeNames().sort(),
      controlAttrs: Array.from(x.elements).map(el => el.getAttributeNames().sort()),
      controls: Array.from(x.elements).map(el => {
        const e = el as HTMLInputElement;
        return [e.tagName,e.name,e.id,e.type,e.formNoValidate || false];
      }),
      fields: Array.from(x.querySelectorAll('input')).map(e =>
        [e.name,e.type,e.required,e.minLength,e.maxLength])
    };
  });
  const approvedSchema = {
    id: 'fixture-form', action: submitUrl, method: 'post',
    enctype: 'application/x-www-form-urlencoded',
    attrs: ['action','id','method'],
    controlAttrs: [['maxlength','minlength','name','required','type'],['name','required','type'],['formnovalidate','id','type']],
    controls: [['INPUT','name','','text',false],['INPUT','email','','email',false],
               ['BUTTON','','fixture-submit','submit',true]],
    fields: [['name','text',true,2,8],['email','email',true,-1,-1]],
  };
  if (JSON.stringify(schema) !== JSON.stringify(approvedSchema))
    throw new Error('QAForge policy: unapproved form schema');
  const name = form.locator('input[name="name"]');
  const email = form.locator('input[name="email"]');
  verifySurface();
  await name.fill(values.name);
  verifySurface();
  await email.fill(values.email);
  await expect(name).toHaveValue(values.name);
  await expect(email).toHaveValue(values.email);
  arm(submitUrl, 'POST');
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === submitUrl && r.request().method() === 'POST'
      && r.request().isNavigationRequest()),
    form.locator('#fixture-submit').click(),
  ]);
  await page.waitForLoadState('load');
  verify(submitUrl);
  verifySurface();
  expect(posts, 'QAForge exact authorized POST count').toBe(1);
  expect(errors, 'QAForge no uncaught form errors').toEqual([]);
  expect(response.status(), 'QAForge healthy oracle: form contract HTTP status').toBe(expected);
});
"""
    return template.replace("__CONSTANTS__", constants).replace("__CASE__", plan["id"]).replace("__NAVIGATION_POLICY__", NAVIGATION_POLICY)
