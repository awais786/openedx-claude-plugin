// Run: node --test skills/e2e/test_site_chrome.cjs
// Real Chrome against small fake servers. Needs Chrome, playwright and free ports 8100 and 8101; skipped without them.
const { test, before, after } = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { playwright } = require('./browser.cjs');

const servers = [];
const mfeCalls = []; // what reaches the dev site's MFE server: files only, never the settings
let mfe;
let folder;
let skip = false;

const listen = (port, handler) => new Promise((resolve, reject) => {
  const server = http.createServer(handler);
  server.on('error', reject).listen(port, '127.0.0.1', () => { servers.push(server); resolve(server.address().port); });
});

before(async () => {
  folder = fs.mkdtempSync(path.join(os.tmpdir(), 'e2e-site-'));
  try {
    playwright(process.env);
    mfe = await listen(0, (q, r) => { mfeCalls.push(q.url); r.end('mfe file'); });
    await listen(8100, (q, r) => {
      if (q.url === '/login') r.setHeader('set-cookie', 'csrftoken=t; Path=/');
      if (q.url.includes('login_session')) r.setHeader('set-cookie', 'session=yes; Path=/');
      if (q.url.startsWith('/oauth2/')) { r.writeHead(302, { location: `http://127.0.0.1:8001/complete?host=${q.headers.host}` }); return r.end(); }
      return r.end(`lms ${q.url} ${q.headers.host} ${q.headers.cookie || ''}`);
    });
    await listen(8101, (q, r) => {
      if (q.url.startsWith('/login/edx-oauth2/')) { r.writeHead(302, { location: 'http://localhost:8000/oauth2/authorize' }); return r.end(); }
      r.statusCode = q.url === '/refused' ? 400 : 200;
      return r.end(`studio ${q.url} ${q.headers.host}`);
    });
  } catch (error) { skip = `cannot run here: ${error.message}`; }
});
after(() => { servers.forEach((s) => s.close()); fs.rmSync(folder, { recursive: true, force: true }); });

async function run(body) {
  const checks = path.join(folder, `checks-${Math.random()}.cjs`);
  fs.writeFileSync(checks, `const assert = require('node:assert'); module.exports = async ({ as, lms, studio, check, allow }) => {
    const text = (page) => page.locator('body').innerText(); ${body} };`);
  const child = spawn(process.execPath, [path.join(__dirname, 'site.cjs'), checks], {
    env: { ...process.env, E2E_PASSWORD: 'x', E2E_OUT: folder, LMS_HOST: 'localhost', CMS_HOST: '127.0.0.1', MFE_HOST: 'apps.test' },
  });
  let out = '';
  child.stdout.on('data', (d) => { out += d; });
  child.stderr.on('data', (d) => { out += d; });
  const code = await new Promise((resolve) => { child.on('close', resolve); });
  return { code, out };
}
const chrome = (name, fn) => test(name, async (t) => (skip ? t.skip(skip) : fn()));

chrome('the pages keep the site\'s addresses, are signed in, and reach the throwaway servers', async () => {
  const { code, out } = await run(`const page = await as('e2e-a');
    await check('lms', page, async () => { await page.goto(lms + '/x'); assert.match(await text(page), /^lms \\/x localhost:8000 .*session=yes/); });
    await check('studio', page, async () => { await page.goto(studio + '/x'); assert.equal(await text(page), 'studio /x 127.0.0.1:8001'); });`);
  assert.equal(code, 0, out);
});

chrome('Studio\'s sign-in goes through the throwaway LMS and comes back', async () => {
  const { code, out } = await run(`const page = await as('e2e-a', { inStudio: true });
    await check('signed in', page, async () => { assert.equal(await text(page), 'studio /complete?host=localhost:8000 127.0.0.1:8001'); });`);
  assert.equal(code, 0, out);
});

chrome('an MFE gets its files from the dev site and its settings from the throwaway LMS', async () => {
  const { code, out } = await run(`const page = await as('e2e-a');
    await check('mfe', page, async () => { await page.goto('http://apps.test:${mfe}/page'); assert.equal(await text(page), 'mfe file');
      assert.match(await page.evaluate(() => fetch('/api/mfe_config/v1?mfe=a').then((r) => r.text())), /^lms \\/api\\/mfe_config\\/v1\\?mfe=a/); });`);
  assert.equal(code, 0, out);
  assert.deepEqual(mfeCalls.filter((u) => u.startsWith('/api/')), []);
});

chrome('another host, or another port of the LMS, is never reached', async () => {
  const { code, out } = await run(`const page = await as('e2e-a');
    for (const url of ['http://other.test:8100/', 'http://localhost:${mfe}/']) await check(url, page, async () => { await assert.rejects(page.goto(url), /ERR_NAME_NOT_RESOLVED/); });`);
  assert.equal(code, 0, out);
});

chrome('a refused call fails the run unless expected, and a failed check always does', async () => {
  const refused = "const page = await as('e2e-a'); await check('a', page, async () => { await page.goto(studio + '/refused'); });";
  assert.match((await run(refused)).out, /UNEXPECTED.*400 GET \/refused/);
  assert.equal((await run(refused)).code, 1);
  assert.equal((await run(`allow(/^400 GET \\/refused$/, 'must refuse'); ${refused}`)).code, 0);
  assert.equal((await run("const page = await as('e2e-a'); await check('a', page, async () => { throw new Error('no'); });")).code, 1);
  assert.equal((await run('')).code, 1);
  assert.equal((await run("await as('admin');")).code, 2);
});
