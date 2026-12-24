// Run: node --test skills/e2e/test_browser_chrome.cjs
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
const runningSite = []; // every request that reaches the fake running site: must stay empty
const uploads = [];
let folder;
let skip = false;

const listen = (port, handler) => new Promise((resolve, reject) => {
  const server = http.createServer((request, response) => {
    let body = '';
    request.on('data', (d) => { body += d; }).on('end', () => handler(request, response, body));
  });
  server.on('error', reject).listen(port, '127.0.0.1', () => { servers.push(server); resolve(server.address().port); });
});

before(async () => {
  try {
    playwright(process.env);
    const site = await listen(0, (q, r) => { runningSite.push(q.url); r.end('the running site'); });
    await listen(8100, (q, r) => {
      if (q.url === '/login') { r.writeHead(302, { 'set-cookie': 'csrftoken=t', location: `http://127.0.0.1:${site}/authn` }); return r.end(); }
      if (q.url === '/logout') { r.writeHead(302, { location: `http://localhost:${site}/after-logout` }); return r.end(); }
      if (q.url === '/away') { r.writeHead(302, { location: `http://other.test:${site}/away` }); return r.end(); }
      if (q.url === '/moved') { r.writeHead(302, { location: `http://localhost:${site}/landed` }); return r.end(); }
      return r.end(q.url);
    });
    await listen(8101, (q, r, body) => {
      if (q.url === '/upload') uploads.push(body);
      r.statusCode = q.url === '/refused' ? 400 : 200;
      r.end(body);
    });
  } catch (error) { skip = `cannot run here: ${error.message}`; }
  folder = fs.mkdtempSync(path.join(os.tmpdir(), 'e2e-browser-'));
  fs.writeFileSync(path.join(folder, 'index.html'), '<body><input type="file"><p id="where"></p><script>where.textContent = location.pathname</script></body>');
  fs.writeFileSync(path.join(folder, 'photo.txt'), 'the photo');
});
after(() => { servers.forEach((s) => s.close()); fs.rmSync(folder, { recursive: true, force: true }); });

const STUDIO = 'http://127.0.0.1:8001';
async function run(body, env = {}) {
  const checks = path.join(folder, `checks-${Math.random()}.cjs`);
  fs.writeFileSync(checks, `const assert = require('node:assert'); module.exports = async ({ page, open, save, alter, allow, check }) => {
    const send = (url, method, body) => page.evaluate(([u, m, b]) => fetch(u, { method: m, body: b, credentials: 'include', headers: { 'content-type': 'application/json' } }).then((r) => r.text()), [url, method, body]);
    ${body} };`);
  const child = spawn(process.execPath, [path.join(__dirname, 'browser.cjs'), checks], {
    env: { ...process.env, E2E_DIST: folder, E2E_MFE: 'app', E2E_USER: 'e2e-a', E2E_PASSWORD: 'x', E2E_OUT: folder, LMS_HOST: 'localhost', CMS_HOST: '127.0.0.1', MFE_HOST: 'apps.test', ...env },
  });
  let out = '';
  child.stdout.on('data', (d) => { out += d; });
  child.stderr.on('data', (d) => { out += d; });
  const code = await new Promise((resolve) => { child.on('close', resolve); });
  return { code, out };
}
const chrome = (name, fn) => test(name, async (t) => (skip ? t.skip(skip) : fn()));

chrome('redirects never reach the running site, in pages or in calls', async () => {
  const { code, out } = await run(`await check('r', async () => {
    await open('/'); assert.equal(await send('http://localhost:8000/moved', 'GET'), '/landed');
    await page.goto('http://localhost:8000/logout'); await page.waitForURL('**/after-logout');
    assert.equal(await page.locator('body').innerText(), '/after-logout');
    await page.goto('http://localhost:8000/away'); await page.waitForTimeout(500); });`);
  assert.equal(code, 0, out);
  assert.match(out, /hosts not called:.*other\.test/);
  assert.deepEqual(runningSite, []);
});

chrome('save reports the refused save, not a later call, and ignores tracking', async () => {
  const { code, out } = await run(`await check('s', async () => { await open('/');
    assert.equal(await save(async () => { await send('${STUDIO}/refused', 'PUT', '{}'); await send('${STUDIO}/other', 'POST', '{}'); await send('http://localhost:8000/event', 'POST', '{}'); }), 400); });
    await check('tracking only', async () => { await save(() => send('http://localhost:8000/event', 'POST', '{}')); });`);
  assert.equal(code, 1, out);
  assert.match(out, /PASS s /);
  assert.match(out, /FAIL tracking only "the page sent no save"/);
});

chrome('an upload from disk fails loudly, one from memory arrives', async () => {
  const send = `page.evaluate(() => { const d = new FormData(); d.append('f', document.querySelector('input').files[0]); return fetch('${STUDIO}/upload', { method: 'POST', body: d }).then(() => 1, () => 0); })`;
  const { code, out } = await run(`
    await check('memory', async () => { await open('/'); await page.setInputFiles('input', { name: 'a.txt', mimeType: 'text/plain', buffer: Buffer.from('in memory') }); await ${send}; });
    await check('disk', async () => { await open('/'); await page.setInputFiles('input', '${path.join(folder, 'photo.txt')}'); await ${send}; });`);
  assert.equal(code, 1, out);
  assert.match(out, /PASS memory/);
  assert.match(out, /FAIL disk .*buffer/);
  assert.equal(uploads.length, 1);
  assert.match(uploads[0], /in memory/);
});

chrome('alter may edit in place, and a mistake in it fails only its check', async () => {
  const { code, out } = await run(`
    await check('in place', async () => { await open('/'); alter((b) => { b.a = 2; }); assert.equal(await send('${STUDIO}/x', 'PUT', '{"a":1}'), '{"a":2}'); });
    await check('mistake', async () => { await open('/'); alter((b) => b.no.no); await send('${STUDIO}/x', 'PUT', '{"a":1}').catch(() => {}); });
    await check('next', async () => { await open('/'); });`);
  assert.equal(code, 1, out);
  assert.match(out, /PASS in place/);
  assert.match(out, /FAIL mistake/);
  assert.match(out, /PASS next/);
  assert.match(out, /RESULT 2 passed, 1 failed/);
});

chrome('a refused call or a page error fails the run, unless the ticket expects it', async () => {
  const both = `await check('looks fine', async () => { await open('/'); await send('${STUDIO}/refused', 'PUT', '{}');
    await page.evaluate(() => { setTimeout(() => { throw new Error('broken page'); }, 0); }); await page.waitForTimeout(200); });`;
  const refused = "allow(/^400 PUT \\/refused$/, 'the server must refuse it');";
  const error = "allow(/broken page/, 'known, ticket 5');";
  for (const [body, code, left] of [[both, 1, /UNEXPECTED.*400 PUT \/refused \| broken page/], [refused + both, 1, /UNEXPECTED[^\n|]*broken page/], [refused + error + both, 0, /0 unexpected/]]) {
    const result = await run(body);
    assert.equal(result.code, code, result.out);
    assert.match(result.out, /RESULT 1 passed, 0 failed/);
    assert.match(result.out, left);
  }
  assert.equal((await run(`allow(/x/); ${both}`)).code, 2);
});

chrome('a check without await still counts', async () => {
  const { code, out } = await run(`await check('one', async () => { await open('/'); });
    check('forgotten', async () => { await page.waitForTimeout(3000); throw new Error('late'); });`);
  assert.equal(code, 1, out);
  assert.match(out, /RESULT 1 passed, 1 failed/);
});

chrome('a bundle served from the root of the host', async () => {
  const { code, out } = await run(`await check('root', async () => { await open('/learning/home'); assert.equal(await page.locator('#where').innerText(), '/learning/home');
    assert.equal(await page.evaluate(() => fetch('/api/frontend_site_config/v1/').then((r) => r.text())), '/api/frontend_site_config/v1/'); });`, { E2E_MFE: '/' });
  assert.equal(code, 0, out);
});
