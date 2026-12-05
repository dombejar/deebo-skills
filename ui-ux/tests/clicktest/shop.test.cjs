// A stand-in for a project's own click test, in another test tool: Node's
// test runner with Playwright for JavaScript. It signs in, checks its own
// thing, then hands the page to the UI and UX probe, which saves a result
// file. It does not change how its clicks are written.
//
// Set by the caller: UIUX_PAGE (the shop's URL), UIUX_PROBE (ui-ux/probe.py),
// UIUX_OUT (the result file to write), UIUX_PYTHON (the Python to run it
// with), and UIUX_LINES (lines to probe, such as "H1 L3"; empty for all).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { chromium } = require('playwright');

test('a signed-in shopper sees the account bar, and the probe checks that page', async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 375, height: 812 } });
    const page = await context.newPage();
    await page.goto(process.env.UIUX_PAGE);
    await page.click('#sign-in');
    await page.waitForSelector('#account', { state: 'visible' });
    assert.equal(await page.textContent('#account-name'), 'Sam Sample');

    // The probe opens the page again at its address, with this test's
    // cookies and storage, so it sees the signed-in page.
    const state = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'uiux-')), 'state.json');
    await context.storageState({ path: state });
    const lines = (process.env.UIUX_LINES || '').split(/\s+/).filter(Boolean).flatMap((l) => ['--line', l]);
    const run = spawnSync(process.env.UIUX_PYTHON || 'python3',
      ['-I', process.env.UIUX_PROBE, '--app', 'phone', '--page', page.url(), '--state', state,
       '--out', process.env.UIUX_OUT, ...lines], { encoding: 'utf8' });
    assert.ok(fs.existsSync(process.env.UIUX_OUT), `no result file\n${run.stdout}\n${run.stderr}`);
    assert.notEqual(run.status, 2, run.stderr);
  } finally {
    await browser.close();
  }
});
