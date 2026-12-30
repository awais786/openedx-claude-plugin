// Opens the throwaway LMS and Studio in Chrome, signed in, and runs a ticket's checks on their pages.
//
//   E2E_PASSWORD=... node site.cjs <checks.cjs>
//
// Chrome keeps the site's own addresses (:8000, :8001), which Studio's sign-in insists on, and is told to connect to the
// throwaway servers (:8100, :8101) behind them. The MFEs' files come from the dev site's MFE server; their settings and
// calls go to the throwaway servers. No other host can be reached. For a changed MFE, use browser.cjs.
// Optional: E2E_SHOW=1 (a window you can watch), E2E_OUT (folder for screenshots), LMS_HOST, CMS_HOST, MFE_HOST,
// E2E_PLAYWRIGHT. Exit code: 0 all passed, 1 a check failed or none ran, 2 it could not start.
const fs = require('node:fs');
const path = require('node:path');
const { SETTINGS, openChrome } = require('./browser.cjs');

function hosts(env) {
  if (!env.E2E_PASSWORD) throw new Error('E2E_PASSWORD is not set');
  const lms = env.LMS_HOST || 'local.openedx.io';
  return { lms, cms: env.CMS_HOST || `studio.${lms}`, mfe: env.MFE_HOST || `apps.${lms}` };
}

// Chrome takes the first rule that matches, so the last one refuses whatever the others do not name.
function rules({ lms, cms, mfe }) {
  return [`MAP ${lms}:8000 127.0.0.1:8100`, `MAP ${cms}:8001 127.0.0.1:8101`, `MAP ${mfe} 127.0.0.1`, 'MAP * ~NOTFOUND'].join(',');
}

async function main(env, checksFile) {
  const host = hosts(env);
  if (!checksFile) throw new Error('usage: node site.cjs <checks.cjs>');
  const checks = require(path.resolve(checksFile));
  const out = path.resolve(env.E2E_OUT || path.join(path.dirname(checksFile), 'e2e-screenshots'));
  fs.mkdirSync(out, { recursive: true });
  const lms = `http://${host.lms}:8000`;
  const studio = `http://${host.cms}:8001`;
  const direct = `http://${host.lms}:8100`; // for calls that this script makes itself, outside Chrome

  const show = env.E2E_SHOW === '1';
  const { browser, close } = await openChrome(env, show, [`--host-resolver-rules=${rules(host)}`]);
  const problems = new Set();
  const allowed = [];
  const results = [];
  const started = [];
  // Such as a waitForResponse that a failed check never came to await: it fails the run, but must not end this script.
  const stray = (error) => problems.add(`not awaited: ${String(error && error.message).slice(0, 200)}`);
  process.on('unhandledRejection', stray);

  // In a window that is watched: names the check on every page it opens, and stays for a moment.
  const labels = new Map();
  const paint = (page) => page.evaluate(([text, color]) => {
    const div = document.getElementById('e2e-banner') || document.body.appendChild(document.createElement('div'));
    div.id = 'e2e-banner';
    div.style.cssText = `position:fixed;bottom:0;left:0;right:0;z-index:99999;padding:12px;font:bold 18px sans-serif;color:#fff;text-align:center;pointer-events:none;background:${color}`;
    div.textContent = text;
  }, labels.get(page)).catch(() => {});
  const banner = async (page, text, color) => {
    if (!show) return;
    labels.set(page, [text, color]);
    await page.bringToFront();
    await paint(page);
    await page.waitForTimeout(1500);
  };

  // A page signed in as this user. With { inStudio: true } it is signed in to Studio too, and shows Studio's home.
  const as = async (user, { inStudio = false } = {}) => {
    if (!user.startsWith('e2e-')) throw new Error('users must start with e2e-');
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, serviceWorkers: 'block' });
    context.setDefaultTimeout(20000);
    await context.request.get(`${direct}/login`, { maxRedirects: 0 });
    const csrf = (await context.cookies(direct)).find((c) => c.name === 'csrftoken');
    const login = await context.request.post(`${direct}/api/user/v2/account/login_session/`, {
      form: { email_or_username: user, password: env.E2E_PASSWORD },
      headers: { 'X-CSRFToken': csrf ? csrf.value : '', Referer: `${direct}/login` },
    });
    if (login.status() !== 200) throw new Error(`sign-in on the throwaway LMS answered ${login.status()}`);

    // The MFE server would ask the running LMS for these.
    await context.route((url) => url.hostname === host.mfe && SETTINGS.some((p) => url.pathname.startsWith(p)), async (route) => {
      const url = new URL(route.request().url());
      const answer = await context.request.get(direct + url.pathname + url.search);
      await route.fulfill({ status: answer.status(), contentType: 'application/json', body: await answer.body() });
    });
    context.on('response', (r) => { if (r.status() >= 400) problems.add(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
    context.on('weberror', (e) => problems.add(String(e.error().message).slice(0, 200)));
    const page = await context.newPage();
    page.on('domcontentloaded', () => { if (labels.has(page)) paint(page); });
    if (inStudio) {
      const answer = await page.goto(`${studio}/login/edx-oauth2/?auth_entry=login`);
      if (answer.status() >= 400 || new URL(page.url()).pathname.startsWith('/oauth2/')) {
        throw new Error(`Studio's sign-in ended on ${page.url().split('?')[0]} with ${answer.status()}: ${(await page.locator('body').innerText()).slice(0, 200)}`);
      }
    }
    return page;
  };

  const runCheck = async (name, page, run) => {
    await banner(page, name, '#0b3d91');
    let error = null;
    let evidence;
    try { evidence = await run(); } catch (e) { error = e; }
    results.push(!error);
    console.log('E2E', error ? 'FAIL' : 'PASS', name, JSON.stringify((error ? String(error.message).slice(0, 400) : evidence) ?? ''));
    await banner(page, `${error ? 'FAIL' : 'PASS'} ${name}`, error ? '#b00020' : '#1b7f3b');
    const file = `${String(results.length).padStart(2, '0')}-${name.replace(/[^a-z0-9]+/gi, '-').slice(0, 60)}.png`;
    await page.screenshot({ path: path.join(out, file) }).catch(() => console.log('E2E no screenshot of', name));
  };

  try {
    await checks({
      as, lms, studio, run: env.E2E_RUN, org: env.E2E_ORG,
      // One check on a page: it passes when run() does not throw; what run() returns is the evidence.
      check: (name, page, run) => { const one = runCheck(name, page, run); started.push(one); return one; },
      // Expects a refused call ('403 POST /api/x') or a page error that matches, and says why it is right.
      allow: (pattern, reason) => {
        if (!(pattern instanceof RegExp) || !reason) throw new Error('allow needs a regular expression and a reason');
        allowed.push({ pattern: new RegExp(pattern.source, pattern.flags.replace(/[gy]/g, '')), reason });
      },
    });
    await Promise.all(started); // also the checks a ticket forgot to await
    if (show) await new Promise((resolve) => { setTimeout(resolve, 5000); });
  } finally {
    await close();
  }
  const unexpected = [];
  for (const problem of problems) {
    const rule = allowed.find((a) => a.pattern.test(problem));
    if (rule) console.log(`E2E allowed: ${problem} (${rule.reason})`);
    else unexpected.push(problem);
  }
  if (unexpected.length) console.log('E2E UNEXPECTED, so the run fails:', unexpected.join(' | '));
  const failed = results.filter((ok) => !ok).length;
  console.log(`E2E RESULT ${results.length - failed} passed, ${failed} failed, ${unexpected.length} unexpected errors; screenshots in ${out}`);
  return results.length > 0 && failed === 0 && unexpected.length === 0 ? 0 : 1;
}

module.exports = { hosts, rules };

if (require.main === module) {
  main(process.env, process.argv[2]).then(
    (code) => { process.exitCode = code; },
    (error) => { console.error('E2E could not run:', error.message); process.exitCode = 2; },
  );
}
