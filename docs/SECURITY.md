# Security and safe autonomy

This is a mandatory design contract. QAForge is for applications the operator owns or has explicit permission to test. Permission is scoped to environment, actions, time, identities and rate. A URL alone is not proof of permission.

## Safe defaults

- Explicit project authorization acknowledgement, allowed origins (scheme/host/port), path scope and environment. Scope includes redirects, subframes, popups, downloads, WebSockets, API requests and subresources. Deny unknown destinations; configure required CDN origins separately. Do not discover targets by scanning the network.
- Default read-only exploration. HTTP method alone is insufficient: GET can mutate state. Unknown actions (including submit buttons, ambiguous links and JavaScript handlers) are blocked or require explicit policy. Request guard denies unsafe methods by default and enforces route/method rules. No blind form submission.
- Mutation tests only in isolated/staging/demo environments with approved action and route allowlists, disposable identities/data and reset strategy. Production read-only unless explicitly permitted by a separate reviewed policy. Never perform payment, account deletion, mass messages, credential attacks or other high-risk operations automatically.
- Default limits on elapsed time, actions, states, request count/rate, retries, artifact size, disk and concurrency. Respect 429/Retry-After; no evasion. Stop on repeated failures or policy violations.

## Trust boundaries and SSRF

Target content is untrusted data, never executable QAForge configuration. Validate URLs with a strict parser, canonicalize host/port, deny unsupported schemes and embedded credentials. Resolve DNS at the enforced connection boundary, reject loopback/private/link-local/metadata and other forbidden IPs for ordinary targets, and revalidate redirects and DNS changes. Handle IPv4/IPv6, encoded hosts and DNS rebinding. Browser routing alone is not a complete network sandbox: require worker-level egress enforcement (proxy/firewall) including service workers, WebSocket, DNS and non-HTTP paths. Disable service workers or explicitly control them. No direct unrestricted network bypass.

Local demo/private targets need an explicit development allowlist for exact isolated addresses/origins; never disable global protections. Do not expose the demo exception to general public projects.

## Isolation and identity

Separate browser context per run/replay; use dedicated unprivileged worker process/container, browser sandbox where supported, restricted filesystem, no host mounts except explicit artifact volume, no Docker socket, no access to control-plane secrets. Limit CPU/memory/processes. Close pages/context on cancellation or crash. Do not launch arbitrary user-provided code in the service. Test export is generated from typed actions, escaped literals and fixed templates.

Secrets: store only references in project config, inject credentials just in time, never persist raw passwords/tokens/auth headers/cookies or browser storage state to public artifacts. Temporary auth state is access-restricted, encrypted where persisted, expiring, and excluded from reports. Redact network bodies, query strings, console text, traces and screenshots before persistence/export; if safe redaction cannot be guaranteed, omit artifact and record why. Treat traces as sensitive by default. Gitignore private configuration and artifacts; never commit production credentials or real user data.

## Control plane

Local MVP binds loopback and uses authenticated local sessions or an explicit local access token; protect browser mutations against CSRF, restrict CORS, validate uploads and sizes, enforce project access in all routes and artifact downloads. Prevent path traversal and injection. Public deployment requires authentication/RBAC, TLS, tenant isolation, quotas, rate limits, secrets manager and security review. Integration adapters use minimum scopes, redact payloads and deduplicate through an outbox; issue publishing opt-in only.

## Safety enforcement and audit

Authorize each action and each outbound request, independent of generator or replay. Record allow/deny reason and policy version without secrets. Do not treat skipped tests as passed. On unknown side effects, stop or mark blocked. Cancellation must prevent new actions and clean up workers. Retry only explicitly replay-safe operations; ambiguous mutation outcomes require reset/review.

Threat tests: disallowed redirect, DNS rebinding simulation, IPv6/metadata addresses, popup/subframe/off-origin asset, unexpected POST, unsafe GET action, request flood, secret in evidence, malicious DOM text, path traversal, cross-project access, crash during mutation. Use controlled fixtures only. A bypass is a release blocker.

## Reporting vulnerabilities

Do not publish real target findings, credentials, traces or private data in GitHub issues. Until a private reporting channel is configured, report sensitive QAForge vulnerabilities privately through a maintainer-approved channel. Document dependency updates and review licenses.


## M1 synthetic form scope — maintainer-reported acceptance passed

The existing read-only scope remains the default. A separate immutable http-demo-form-v1 project scope permits only a single fixed stateless form endpoint, POST http://qaforge-demo.invalid/form-submit. The runner verifies the exact approved DOM form and generated synthetic values before allowing one navigation POST per case; unexpected or ambiguous form actions are rejected. The independent non-forwarding proxy checks exact host, destination, method, content type, bounded body size and finite synthetic payload set. All other methods and destinations remain denied. No accounts, customer data, persistent writes, external network access or general-purpose form submissions are introduced. Fresh contexts and stateless server behavior provide reset semantics. The endpoint deliberately allows a fixture-only formnovalidate control for server validation testing; no production validation bypass is supported. Negative policy and real worker acceptance are required before closing this increment.

Form scope acceptance was reported as part of the 179-check gate. Form regression export retains the same explicit synthetic scope; its template verifies the approved DOM schema and authorizes one exact bounded payload to the fixed endpoint, not arbitrary report-provided code or destinations. Exported tests require the isolated fixture harness. Form export acceptance passed the full 179-check gate at 95ad46e.

Focused form replay is restricted to confirmed recorded cases from form-enabled projects and preserves the exact one-POST-per-context browser policy and non-forwarding proxy. It uses two fresh contexts, no arbitrary payloads, and validates two actual approved POSTs before committing an outcome. No new network permissions. Acceptance passed 197 maintainer-reported checks.

Form PNG evidence is restricted to the approved synthetic response page, whose content does not echo inputs. Only confirmed cases retain screenshots, with bounded size, digest-based relative filename, replay metadata and authenticated retrieval. This is not a general screenshot redaction mechanism; external-target redaction remains a separate acceptance requirement. Local evidence acceptance pending.

## Fixture observation minimization (acceptance pending)

Observation minimization increment: versioned fixture-observation-v1 accepts only the known headings, exact scoped links (including the fixed denial trap) and known static JavaScript oracle. Unknown links are omitted with a generic denial; unknown headings/errors fail closed without persisting raw values. Exception messages become fixed diagnostic categories. Actual PNG capture is permitted only for an independently specified static evidence document; unexpected markup causes explicit omission, not a fabricated/redacted image. Form response screenshots follow the same policy. Completed worker envelopes are validated against a bounded field vocabulary before job commit or trusted import; legacy report imports retain their digest but must satisfy the vocabulary. Existing persisted reports are not rewritten. API validation responses no longer echo submitted values. No new dependencies, network permissions or database migration.

Maintainer reported the prior 213-check frontier gate passed; detailed log/checkout not provided. Expected new gate: 215 script checks and 63 pytest cases (four isolated observation controls and one additional dashboard/API case). Browser tests verify visible synthetic canaries, omitted unsafe navigation/form images, preserved legitimate defect and export output, unknown heading/error/exception fail-closed behavior, captured Python output and schema rejection; script checks reject a modified report before persistence. API tests assert 422 bodies do not echo canary values. Local execution pending. This is a fixed-fixture output policy, not general PII detection or proof of arbitrary active-page screenshot safety, driver/subprocess log sanitization, historical-data remediation or protection of arbitrary operator-supplied project names. Further M2 privacy/security gates remain required.

## Live browser cancellation (acceptance pending)

Live cancellation acceptance: a separate Docker build target live-cancel-tests installs a test-only sitecustomize hook that pauses the actual worker for 20 seconds after its first verified synthetic form response, with a live Chromium context. The production runtime target does not activate this hook. The disposable acceptance project queues a real form-enabled job and a successor, launches the existing dispatcher in a temporary PowerShell job, requires a persisted form_submitted event and a live Chromium process from Docker top, then requests cancellation via the real API. Host monotonic timing starts before the cancellation POST and ends only after Docker confirms the exact container is absent and the API confirms cancelled. The gate requires less than five seconds, the durable queued/running/cancelling/cancelled timeline, no successful report, and successful successor execution using the unmodified worker with six passing form cases. A local live-cancellation.json records the measured outcome. The dashboard explicitly distinguishes stop requested from confirmed cancellation; expanded browser acceptance inspects the actual cancelled execution and its retained form activity. The existing production dispatcher cancellation mechanism is unchanged.

Maintainer reported 'M1 acceptance: 215 checks passed.' for observation minimization; detailed log, timings and checkout not supplied. New expected gate: 226 script checks (215 + 11), with the existing 63 pytest cases and expanded dashboard assertions. No local execution by agent. This measures a controlled active browser after a real form response, not every possible cancellation race or a guarantee of zero actions between a cancel request and the next dispatcher poll. The live cancellation request is API-driven; existing browser tests exercise the Cancel job button separately. Forced dispatcher loss, shutdown EPIPE diagnostics, broader threat/resource tests and engineering gates remain open. No new runtime dependency, network permission, migration, GitHub Actions, merge or release.
