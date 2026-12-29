// Run: node --test skills/e2e/test_browser.cjs   (no browser or servers needed)
const { test } = require('node:test');
const assert = require('node:assert');
const { spawnSync } = require('node:child_process');
const { destination, bundleFile, settings } = require('./browser.cjs');
const { hosts, rules } = require('./site.cjs');

const env = { E2E_DIST: __dirname, E2E_MFE: 'authoring', E2E_USER: 'e2e-a', E2E_PASSWORD: 'x' };
const s = settings(env);
const to = (url) => destination(new URL(url), s);

test('calls to the running site go to the throwaway servers, whatever the port', () => {
  for (const port of ['', ':8000', ':8001', ':443']) {
    assert.equal(to(`http://local.openedx.io${port}/api/x?a=1`), 'http://local.openedx.io:8100/api/x?a=1');
    assert.equal(to(`https://studio.local.openedx.io${port}/api/x`), 'http://studio.local.openedx.io:8101/api/x');
  }
});

test('the MFE host passes only the settings address on, as Tutor does', () => {
  assert.equal(to('https://apps.local.openedx.io/api/mfe_config/v1?mfe=authoring'), 'http://local.openedx.io:8100/api/mfe_config/v1?mfe=authoring');
  assert.equal(to('https://apps.local.openedx.io/api/other'), null);
});

test('no other host is ever called', () => {
  assert.equal(to('https://example.com/api'), null);
  assert.equal(to('https://notlocal.openedx.io/api'), null);
});

test('the bundle answers its own files, and index.html for page addresses', () => {
  assert.match(bundleFile('/authoring/browser.cjs', s), /browser\.cjs$/);
  assert.match(bundleFile('/authoring/course/x/settings', s), /index\.html$/);
  assert.match(bundleFile('/authoring/../../../etc/hosts', s), /index\.html$/);
  assert.equal(bundleFile('/learning/browser.cjs', s), null);
  assert.equal(bundleFile('/authoring-other/browser.cjs', s), null);
});

test('only e2e- users may be used, and missing settings are named', () => {
  assert.throws(() => settings({ ...env, E2E_USER: 'admin' }), /e2e-/);
  assert.throws(() => settings({ ...env, E2E_PASSWORD: '' }), /E2E_PASSWORD/);
});

test('without its settings it stops with an error, never a pass', () => {
  const run = spawnSync(process.execPath, [`${__dirname}/browser.cjs`, 'checks.cjs'], { env: { PATH: process.env.PATH }, encoding: 'utf8' });
  assert.equal(run.status, 2);
  assert.doesNotMatch(run.stdout, /PASS/);
});

test('Chrome is sent to the throwaway servers, and refused every host that is not named', () => {
  assert.equal(rules(hosts({ E2E_PASSWORD: 'x' })), 'MAP local.openedx.io:8000 127.0.0.1:8100,'
    + 'MAP studio.local.openedx.io:8001 127.0.0.1:8101,MAP apps.local.openedx.io 127.0.0.1,MAP * ~NOTFOUND');
  assert.throws(() => hosts({}), /E2E_PASSWORD/);
});
