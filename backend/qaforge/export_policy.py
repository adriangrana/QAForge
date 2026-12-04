"""Fixed TypeScript policy embedded in every standalone fixture regression."""

NAVIGATION_POLICY = r"""
  // Only a single, explicitly intended main-frame navigation is permitted.
  // The isolated non-forwarding proxy remains the independent network boundary.
  let intent: { url: string; method: string } | null = null;
  let consumed = false, violated = false, requests = 0;
  const reject = () => { violated = true; };
  const verifySurface = () => {
    if (violated || context.pages().length !== 1 || page.frames().length !== 1)
      throw new Error('QAForge policy: unexpected browser surface or request');
  };
  const arm = (url: string, method = 'GET') => {
    verifySurface();
    if (intent !== null) throw new Error('QAForge policy: pending navigation');
    intent = { url, method };
    consumed = false;
  };
  const verify = (url: string) => {
    verifySurface();
    if (!intent || intent.url !== url || !consumed || page.url() !== url)
      throw new Error('QAForge policy: navigation not verified');
    intent = null;
    consumed = false;
  };
  context.on('page', other => { if (other !== page) reject(); });
  page.on('frameattached', reject);
  page.on('download', reject);
  page.on('response', r => {
    if ((r.status() >= 300 && r.status() < 400) || r.request().redirectedFrom())
      reject();
  });
  await context.routeWebSocket('**/*', ws => { reject(); return ws.close(); });
  await context.route('**/*', route => {
    const r = route.request();
    let permitted = false;
    try {
      permitted = ++requests <= requestLimit && !violated && !consumed
        && intent !== null && r.url() === intent.url && r.method() === intent.method
        && r.isNavigationRequest() && r.redirectedFrom() === null
        && r.frame() === page.mainFrame() && allowedRequest(r);
    } catch {
      // The first popup request may not have a frame identity.
      permitted = false;
    }
    if (!permitted) { reject(); return route.abort(); }
    consumed = true;
    return route.continue();
  });
  // Unapproved JS error messages must not become assertion output.
  const errors: string[] = [];
  page.on('pageerror', e => {
    errors.push(e.message === 'Fixture status initialization failed'
      ? e.message : 'Unapproved fixture page error');
  });
"""
