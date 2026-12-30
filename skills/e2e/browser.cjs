// Opens a built MFE in Chrome, signed in, against the throwaway LMS and Studio, and runs a ticket's checks on it.
//
//   E2E_DIST=<built bundle> E2E_MFE=authoring E2E_USER=e2e-author E2E_PASSWORD=... node browser.cjs <checks.cjs>
//
// E2E_MFE is the MFE's first path part, or / for a bundle served from the root of the host.
// Optional: E2E_SHOW=1 (a window you can watch, slowed down), E2E_OUT (folder for screenshots, default: next to the
// checks), LMS_HOST, CMS_HOST, MFE_HOST, E2E_PLAYWRIGHT (path of the playwright package).
//
// The running site is never called: requests to its hosts go to :8100 and :8101, every other host gets an empty answer.
// <checks.cjs> exports an async function; SKILL.md shows one. Exit code: 0 all passed, 1 a check failed or none ran,
// 2 it could not start.
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// The addresses of the MFE host that Tutor's web server passes on to the LMS: where an MFE reads its settings.
const SETTINGS = ['/api/mfe_config/', '/api/frontend_site_config/'];
const NOT_SAVES = /^\/(event|segmentio\/event|login_refresh)\/?$/;

function settings(env) {
  for (const name of ['E2E_DIST', 'E2E_MFE', 'E2E_USER', 'E2E_PASSWORD']) {
    if (!env[name]) throw new Error(`${name} is not set`);
  }
  if (!env.E2E_USER.startsWith('e2e-')) throw new Error('E2E_USER must start with e2e-');
  const lms = env.LMS_HOST || 'local.openedx.io';
  const cms = env.CMS_HOST || `studio.${lms}`;
  return {
    dist: path.resolve(env.E2E_DIST),
    root: env.E2E_MFE === '/' ? '' : `/${env.E2E_MFE}`,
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
  if (url.origin === s.app && SETTINGS.some((p) => url.pathname.startsWith(p))) return s.lms + url.pathname + url.search;
  const base = { [s.lmsHost]: s.lms, [s.cmsHost]: s.cms }[url.hostname];
  return base ? base + url.pathname + url.search : null;
}

function bundleFile(pathname, s) {
  if (pathname !== s.root && !pathname.startsWith(`${s.root}/`)) return null;
  const file = path.join(s.dist, pathname.slice(s.root.length));
  const inside = file.startsWith(s.dist + path.sep);
  return inside && fs.existsSync(file) && fs.statSync(file).isFile() ? file : path.join(s.dist, 'index.html');
}

// Chrome leaves the bytes of a file from disk out of the request it shows, so the server would get an empty file.
function emptyUpload(contentType, data) {
  const boundary = /^multipart\/form-data;.*boundary=([^;]+)/i.exec(contentType || '');
  if (!boundary) return false;
  return data.toString('latin1').split(`--${boundary[1]}`).some((part) => /filename="[^"]+"/.test(part) && part.endsWith('\r\n\r\n\r\n'));
}

function playwright(env) {
  const npx = path.join(os.homedir(), '.npm/_npx');
  const cached = fs.existsSync(npx) ? fs.readdirSync(npx).map((d) => path.join(npx, d, 'node_modules/playwright')) : [];
  for (const place of [env.E2E_PLAYWRIGHT, 'playwright', ...cached].filter(Boolean)) {
    try { return require(place); } catch { /* try the next place */ }
  }
  throw new Error('playwright was not found: ask the developer to install it, or set E2E_PLAYWRIGHT');
}

// Starts the Chrome to watch with macOS's own `open`, and a profile of its own: one that a script starts itself stays behind
// the terminal. macOS may still keep it behind while the developer uses another app, so wait until they click it.
async function openInFront(chromium, args) {
  const pause = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'e2e-chrome-'));
  execFileSync('open', ['-na', 'Google Chrome', '--args', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--use-mock-keychain', '--disable-sync', '--disable-background-networking',
    // As Playwright starts Chrome itself: a page goes on while another window covers it.
    '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling',
    '--disable-features=HttpsUpgrades,Translate,CalculateNativeWinOcclusion', ...args, 'about:blank']);
  const portFile = path.join(profile, 'DevToolsActivePort');
  const port = () => (fs.existsSync(portFile) ? fs.readFileSync(portFile, 'utf8').split('\n')[0] : '');
  for (let i = 0; i < 100 && !port(); i += 1) await pause(200);
  if (!port()) throw new Error('Chrome did not start within 20 seconds');
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port()}`, { slowMo: 350 });
  const session = await browser.newBrowserCDPSession();
  const { processInfo } = await session.send('SystemInfo.getProcessInfo');
  const { id } = processInfo.find((p) => p.type === 'browser');
  const ask = (...command) => execFileSync('lsappinfo', command, { encoding: 'utf8' }).trim();
  let inFront = false;
  for (let i = 0; i < 100 && !inFront; i += 1) {
    await pause(300);
    try { inFront = ask('info', '-only', 'pid', ask('front')).endsWith(`=${id}`); } catch { /* ask again */ }
    if (i === 10 && !inFront) {
      console.log('E2E window: behind others, waiting up to 30 seconds: click the new Chrome in the Dock');
      const note = 'display notification "Click the new Chrome in the Dock to watch the checks" with title "End-to-end run"';
      try { execFileSync('osascript', ['-e', note], { stdio: 'ignore' }); } catch { /* the line above says it too */ }
    }
  }
  console.log(inFront ? 'E2E window: in front' : 'E2E window: still behind others, the run goes on');
  const close = async () => {
    await session.send('Browser.close').catch(() => {});
    await pause(1000);
    fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
  };
  return { browser, close };
}

async function openChrome(env, show, args) {
  const { chromium } = playwright(env);
  if (show && process.platform === 'darwin') return openInFront(chromium, args);
  const browser = await chromium.launch({ channel: 'chrome', headless: !show, slowMo: show ? 350 : 0, args });
  return { browser, close: () => browser.close() };
}

async function main(env, checksFile) {
  const s = settings(env);
  if (!checksFile) throw new Error('usage: node browser.cjs <checks.cjs>');
  if (!fs.existsSync(path.join(s.dist, 'index.html'))) throw new Error(`no index.html in ${s.dist}`);
  const checks = require(path.resolve(checksFile));
  const out = path.resolve(s.out || path.join(path.dirname(checksFile), 'e2e-screenshots'));
  fs.mkdirSync(out, { recursive: true });

  // Chrome itself can reach no address at all: every answer comes from the handler below.
  const { browser, close } = await openChrome(env, s.show, ['--host-resolver-rules=MAP * ~NOTFOUND']);
  const failedCalls = new Set();
  const notCalled = new Set();
  const pageErrors = new Set();
  const allowed = [];
  const runnerErrors = [];
  const started = [];
  const results = [];
  let change = null;
  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, serviceWorkers: 'block' });
    context.setDefaultTimeout(15000);

    // It redirects to the running site's sign-in page: only its cookie is needed.
    await context.request.get(`${s.lms}/login`, { maxRedirects: 0 });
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
      try {
        const options = { method: request.method(), headers: { referer: `${new URL(target).origin}/` }, maxRedirects: 0 };
        for (const name of ['accept', 'content-type', 'use-jwt-cookie', 'x-csrftoken', 'x-requested-with']) {
          if (sent[name]) options.headers[name] = sent[name];
        }
        let data = request.postDataBuffer();
        if (data && emptyUpload(sent['content-type'], data)) {
          throw new Error('Chrome does not hand over files from disk: use setInputFiles({ name, mimeType, buffer })');
        }
        if (data && change && (sent['content-type'] || '').includes('json')) {
          const body = JSON.parse(data.toString());
          const edited = change(body, url.pathname);
          data = Buffer.from(JSON.stringify(edited === undefined ? body : edited));
        }
        if (data) options.data = data;

        // Chrome would follow a redirect itself, past this handler and to the running site, so it never gets one.
        let at = url;
        let answer = await context.request.fetch(target, options);
        for (let hop = 0; answer.status() >= 300 && answer.status() < 400 && answer.headers().location; hop += 1) {
          at = new URL(answer.headers().location, at);
          if (request.isNavigationRequest()) {
            const next = JSON.stringify(at.href).replaceAll('<', '\\u003c');
            return await route.fulfill({ contentType: 'text/html', body: `<script>location.replace(${next})</script>` });
          }
          const nextTarget = destination(at, s);
          if (!nextTarget || hop === 10) {
            notCalled.add(at.host);
            return await route.abort();
          }
          answer = await context.request.fetch(nextTarget, { headers: options.headers, maxRedirects: 0 });
        }

        if (answer.status() >= 400) failedCalls.add(`${answer.status()} ${request.method()} ${url.pathname}`);
        let body = await answer.body();
        // Chrome raises the page's http calls to https, so the settings must name https too.
        if (SETTINGS.some((p) => url.pathname.startsWith(p))) body = body.toString().replaceAll('http://', 'https://');
        const headers = { ...cors, 'content-type': answer.headers()['content-type'] || 'text/plain' };
        return await route.fulfill({ status: answer.status(), headers, body });
      } catch (error) {
        // A page that is left while it waits for an answer is no mistake; anything else fails the check.
        if (!/closed|disposed/i.test(error.message)) {
          runnerErrors.push(`${request.method()} ${url.pathname}: ${error.message}`);
          failedCalls.add(`no answer ${request.method()} ${url.pathname}`);
        }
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

    const runCheck = async (name, run) => {
      await banner(name, '#0b3d91');
      let error = null;
      let evidence;
      try { evidence = await run(); } catch (e) { error = e; }
      if (runnerErrors.length) error = new Error(runnerErrors.splice(0).join(' | '));
      results.push(!error);
      const detail = error ? String(error.message).slice(0, 400) : evidence;
      console.log('E2E', error ? 'FAIL' : 'PASS', name, JSON.stringify(detail ?? ''));
      await banner(`${error ? 'FAIL' : 'PASS'} ${name}`, error ? '#b00020' : '#1b7f3b');
      const file = `${String(results.length).padStart(2, '0')}-${name.replace(/[^a-z0-9]+/gi, '-').slice(0, 60)}.png`;
      await page.screenshot({ path: path.join(out, file) }).catch(() => console.log('E2E no screenshot of', name));
    };

    await checks({
      page, run: env.E2E_RUN, org: env.E2E_ORG,
      // Opens a page of the MFE, such as '/course/<id>/settings/details'. Call it again to reload.
      open: async (where) => {
        await page.goto(`${s.app}${s.root}${where}`, { waitUntil: 'commit' });
        change = null;
        await page.waitForLoadState();
      },
      // Does something that saves, and returns the worst status of its saves. Some pages send a refused save again: only
      // the last answer to the same method and address counts. Tracking and sign-in calls are not saves.
      save: async (action) => {
        const isSave = (r) => !['GET', 'HEAD', 'OPTIONS'].includes(r.method())
          && destination(new URL(r.url()), s) !== null && !NOT_SAVES.test(new URL(r.url()).pathname);
        const waiting = new Set();
        const statuses = new Map();
        let quietSince = Date.now();
        const sent = (r) => { if (isSave(r)) waiting.add(r); };
        const ended = async (r) => {
          if (!waiting.has(r)) return;
          const answer = await r.response();
          statuses.set(`${r.method()} ${r.url()}`, answer ? answer.status() : 'no answer');
          waiting.delete(r);
          quietSince = Date.now();
        };
        page.on('request', sent).on('requestfinished', ended).on('requestfailed', ended);
        try {
          await action();
          const deadline = Date.now() + 15000;
          while (statuses.size === 0 || waiting.size > 0 || Date.now() - quietSince < 700) {
            if (Date.now() > deadline) throw new Error(waiting.size ? 'a save got no answer' : 'the page sent no save');
            await page.waitForTimeout(100);
          }
          const all = [...statuses.values()];
          return all.includes('no answer') ? 'no answer' : Math.max(...all);
        } finally {
          page.off('request', sent).off('requestfinished', ended).off('requestfailed', ended);
        }
      },
      // Until the next open(), passes every JSON body the page sends through edit(body, path), to send what it would not.
      alter: (edit) => { change = edit; },
      // Expects a refused call ('403 POST /api/x') or a page error that matches the pattern, and says why it is right.
      // One that nothing expects fails the run, whatever the checks say.
      allow: (pattern, reason) => {
        if (!(pattern instanceof RegExp) || !reason) throw new Error('allow needs a regular expression and a reason');
        allowed.push({ pattern: new RegExp(pattern.source, pattern.flags.replace(/[gy]/g, '')), reason });
      },
      // One check: it passes when run() does not throw; what run() returns is the evidence.
      check: (name, run) => { const one = runCheck(name, run); started.push(one); return one; },
    });
    await Promise.all(started); // also the checks a ticket forgot to await
    if (s.show) await page.waitForTimeout(4000);
  } finally {
    await close();
    console.log('E2E calls refused or failed:', [...failedCalls].join(', ') || 'none');
    console.log('E2E errors in the page:', [...pageErrors].join(' | ') || 'none');
    console.log('E2E hosts not called:', [...notCalled].join(', ') || 'none');
  }
  if (runnerErrors.length) console.log('E2E errors outside a check:', runnerErrors.join(' | '));
  const unexpected = [];
  for (const problem of [...failedCalls, ...pageErrors]) {
    const rule = allowed.find((a) => a.pattern.test(problem));
    if (rule) console.log(`E2E allowed: ${problem} (${rule.reason})`);
    else unexpected.push(problem);
  }
  if (unexpected.length) console.log('E2E UNEXPECTED, so the run fails:', unexpected.join(' | '));
  const failed = results.filter((ok) => !ok).length;
  console.log(`E2E RESULT ${results.length - failed} passed, ${failed} failed, ${unexpected.length} unexpected errors; screenshots in ${out}`);
  return results.length > 0 && failed === 0 && runnerErrors.length === 0 && unexpected.length === 0 ? 0 : 1;
}

module.exports = { SETTINGS, openChrome, settings, destination, bundleFile, emptyUpload, playwright };

if (require.main === module) {
  main(process.env, process.argv[2]).then(
    (code) => { process.exitCode = code; },
    (error) => { console.error('E2E could not run:', error.message); process.exitCode = 2; },
  );
}
