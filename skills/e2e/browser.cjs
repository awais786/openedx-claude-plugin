// Opens a built MFE in Chrome, signed in, against the throwaway LMS and Studio, and runs a ticket's checks on it.
//
//   E2E_DIST=<built bundle> E2E_MFE=authoring E2E_USER=e2e-author E2E_PASSWORD=... node browser.cjs <checks.cjs>
//
// Optional: E2E_SHOW=1 (a window you can watch, slowed down), E2E_OUT (folder for screenshots, default: next to the
// checks), LMS_HOST, CMS_HOST, MFE_HOST, E2E_PLAYWRIGHT (path of the playwright package).
//
// The running site is never called: requests to its hosts go to :8100 and :8101, every other host gets an empty answer.
// <checks.cjs> exports an async function; SKILL.md shows one. Exit code: 0 all passed, 1 a check failed or none ran,
// 2 it could not start.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

function settings(env) {
  for (const name of ['E2E_DIST', 'E2E_MFE', 'E2E_USER', 'E2E_PASSWORD']) {
    if (!env[name]) throw new Error(`${name} is not set`);
  }
  if (!env.E2E_USER.startsWith('e2e-')) throw new Error('E2E_USER must start with e2e-');
  const lms = env.LMS_HOST || 'local.openedx.io';
  const cms = env.CMS_HOST || `studio.${lms}`;
  return {
    dist: path.resolve(env.E2E_DIST),
    mfe: env.E2E_MFE,
    user: env.E2E_USER,
    password: env.E2E_PASSWORD,
    show: env.E2E_SHOW === '1',
    out: env.E2E_OUT,
    lmsHost: lms,
    cmsHost: cms,
    lms: `http://${lms}:8100`,
    cms: `http://${cms}:8101`,
    app: `https://${env.MFE_HOST || `apps.${lms}`}`,
  };
}

function destination(url, s) {
  // Tutor's web server passes this one address of the MFE host on to the LMS.
  if (url.origin === s.app && url.pathname.startsWith('/api/mfe_config/')) return s.lms + url.pathname + url.search;
  const base = { [s.lmsHost]: s.lms, [s.cmsHost]: s.cms }[url.hostname];
  return base ? base + url.pathname + url.search : null;
}

function bundleFile(pathname, s) {
  const root = `/${s.mfe}`;
  if (pathname !== root && !pathname.startsWith(`${root}/`)) return null;
  const file = path.join(s.dist, pathname.slice(root.length));
  const inside = file.startsWith(s.dist + path.sep);
  return inside && fs.existsSync(file) && fs.statSync(file).isFile() ? file : path.join(s.dist, 'index.html');
}

function playwright(env) {
  const npx = path.join(os.homedir(), '.npm/_npx');
  const cached = fs.existsSync(npx) ? fs.readdirSync(npx).map((d) => path.join(npx, d, 'node_modules/playwright')) : [];
  for (const place of [env.E2E_PLAYWRIGHT, 'playwright', ...cached].filter(Boolean)) {
    try { return require(place); } catch { /* try the next place */ }
  }
  throw new Error('playwright was not found: ask the developer to install it, or set E2E_PLAYWRIGHT');
}

async function main(env, checksFile) {
  const s = settings(env);
  if (!checksFile) throw new Error('usage: node browser.cjs <checks.cjs>');
  if (!fs.existsSync(path.join(s.dist, 'index.html'))) throw new Error(`no index.html in ${s.dist}`);
  const checks = require(path.resolve(checksFile));
  const out = path.resolve(s.out || path.join(path.dirname(checksFile), 'e2e-screenshots'));
  fs.mkdirSync(out, { recursive: true });

  const browser = await playwright(env).chromium.launch({ channel: 'chrome', headless: !s.show, slowMo: s.show ? 350 : 0 });
  const failedCalls = new Set();
  const notCalled = new Set();
  const pageErrors = new Set();
  const results = [];
  let change = null;
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    context.setDefaultTimeout(15000);

    await context.request.get(`${s.lms}/login`);
    const csrf = (await context.cookies(s.lms)).find((c) => c.name === 'csrftoken');
    const login = await context.request.post(`${s.lms}/api/user/v2/account/login_session/`, {
      form: { email_or_username: s.user, password: s.password },
      headers: { 'X-CSRFToken': csrf ? csrf.value : '', Referer: `${s.lms}/login` },
    });
    if (login.status() !== 200) throw new Error(`sign-in on the throwaway LMS answered ${login.status()}`);

    await context.route('**/*', async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      const sent = request.headers();
      const target = destination(url, s);
      if (url.origin === s.app && !target) {
        const file = bundleFile(url.pathname, s);
        if (file) return route.fulfill({ path: file });
        failedCalls.add(`404 ${request.method()} ${url.pathname} on the MFE host`);
        return route.fulfill({ status: 404, body: '' });
      }
      const cors = {
        'access-control-allow-origin': s.app,
        'access-control-allow-credentials': 'true',
        'access-control-allow-headers': sent['access-control-request-headers'] || '*',
        'access-control-allow-methods': 'GET,HEAD,POST,PUT,PATCH,DELETE,OPTIONS',
      };
      if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
      if (!target) {
        notCalled.add(url.host);
        return route.fulfill({ status: 200, headers: cors, body: '' });
      }
      const options = { method: request.method(), headers: { referer: `${new URL(target).origin}/` }, maxRedirects: 0 };
      for (const name of ['accept', 'content-type', 'use-jwt-cookie', 'x-csrftoken', 'x-requested-with']) {
        if (sent[name]) options.headers[name] = sent[name];
      }
      let data = request.postDataBuffer();
      if (data && change && (sent['content-type'] || '').includes('json')) {
        data = Buffer.from(JSON.stringify(change(JSON.parse(data.toString()), url.pathname)));
      }
      if (data) options.data = data;
      try {
        const answer = await context.request.fetch(target, options);
        if (answer.status() >= 400) failedCalls.add(`${answer.status()} ${request.method()} ${url.pathname}`);
        let body = await answer.body();
        // Chrome raises the page's http calls to https, so the settings must name https too.
        if (url.pathname.includes('/mfe_config/')) body = body.toString().replaceAll('http://', 'https://');
        const headers = { ...cors, 'content-type': answer.headers()['content-type'] || 'text/plain' };
        if (answer.headers().location) headers.location = answer.headers().location;
        return await route.fulfill({ status: answer.status(), headers, body });
      } catch (error) {
        failedCalls.add(`no answer ${request.method()} ${url.pathname}`);
        return route.abort().catch(() => {});
      }
    });

    const page = await context.newPage();
    page.on('pageerror', (error) => pageErrors.add(String(error.message).slice(0, 200)));
    const banner = async (text, color) => {
      if (!s.show) return;
      await page.evaluate(([t, c]) => {
        const div = document.getElementById('e2e-banner') || document.body.appendChild(document.createElement('div'));
        div.id = 'e2e-banner';
        div.style.cssText = `position:fixed;top:0;left:0;right:0;z-index:99999;padding:14px;font:bold 20px sans-serif;color:#fff;text-align:center;pointer-events:none;background:${c}`;
        div.textContent = t;
      }, [text, color]).catch(() => {});
      await page.waitForTimeout(1200);
    };

    await checks({
      page,
      // Opens a page of the MFE, such as '/course/<id>/settings/details'. Call it again to reload.
      open: async (where) => {
        await page.goto(`${s.app}/${s.mfe}${where}`, { waitUntil: 'commit' });
        change = null;
        await page.waitForLoadState();
      },
      // Does something that saves, and returns the status of the last answer: some pages send a refused save again.
      save: async (action) => {
        const isSave = (r) => !['GET', 'HEAD', 'OPTIONS'].includes(r.method()) && destination(new URL(r.url()), s) !== null;
        let waiting = 0;
        let status = null;
        let quietSince = Date.now();
        const sent = (r) => { if (isSave(r)) waiting += 1; };
        const ended = async (r) => {
          if (!isSave(r)) return;
          const answer = await r.response();
          status = answer ? answer.status() : 'no answer';
          waiting -= 1;
          quietSince = Date.now();
        };
        page.on('request', sent).on('requestfinished', ended).on('requestfailed', ended);
        try {
          await action();
          const deadline = Date.now() + 15000;
          while (status === null || waiting > 0 || Date.now() - quietSince < 700) {
            if (Date.now() > deadline) throw new Error(status === null ? 'the page sent no save' : 'a save got no answer');
            await page.waitForTimeout(100);
          }
          return status;
        } finally {
          page.off('request', sent).off('requestfinished', ended).off('requestfailed', ended);
        }
      },
      // Until the next open(), passes every JSON body the page sends through edit(body, path), to send what it would not.
      alter: (edit) => { change = edit; },
      // One check: it passes when run() does not throw; what run() returns is the evidence.
      check: async (name, run) => {
        await banner(name, '#0b3d91');
        let error = null;
        let evidence;
        try { evidence = await run(); } catch (e) { error = e; }
        results.push(!error);
        const detail = error ? String(error.message).slice(0, 400) : evidence;
        console.log('E2E', error ? 'FAIL' : 'PASS', name, JSON.stringify(detail ?? ''));
        await banner(`${error ? 'FAIL' : 'PASS'} ${name}`, error ? '#b00020' : '#1b7f3b');
        const file = `${String(results.length).padStart(2, '0')}-${name.replace(/[^a-z0-9]+/gi, '-').slice(0, 60)}.png`;
        await page.screenshot({ path: path.join(out, file) }).catch(() => console.log('E2E no screenshot of', name));
      },
    });
    if (s.show) await page.waitForTimeout(4000);
  } finally {
    await browser.close();
    console.log('E2E calls refused or failed:', [...failedCalls].join(', ') || 'none');
    console.log('E2E errors in the page:', [...pageErrors].join(' | ') || 'none');
    console.log('E2E hosts not called:', [...notCalled].join(', ') || 'none');
  }
  const failed = results.filter((ok) => !ok).length;
  console.log(`E2E RESULT ${results.length - failed} passed, ${failed} failed; screenshots in ${out}`);
  return results.length > 0 && failed === 0 ? 0 : 1;
}

module.exports = { settings, destination, bundleFile };

if (require.main === module) {
  main(process.env, process.argv[2]).then(
    (code) => { process.exitCode = code; },
    (error) => { console.error('E2E could not run:', error.message); process.exitCode = 2; },
  );
}
