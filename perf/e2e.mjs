// Real-browser end-to-end flows (Playwright). Usage: node e2e.mjs [flows.json]   (default: perf.config.json -> e2e.flows)
// A flow = {name, steps:[{goto|fill|click|select|press|waitFor|expectText|expectUrl|expectNoText|expectStatus: ...}]}.
// Steps: {"goto":"/x"} {"fill":["#sel","text"]} {"click":"#sel"} {"select":["#sel","value"]} {"press":"Enter"}
//        {"waitFor":"#sel"} {"expectText":"..."} {"expectNoText":"..."} {"expectUrl":"/regex/"} {"expectStatus":200}
// Credentials come from env PERF_USER/PERF_PASS ("$USER"/"$PASS" in fill values). Local targets only unless authorizedRemote.
// Browser: PERF_BROWSER_CHANNEL (e.g. chrome), PERF_BROWSER_PATH, or the Playwright-installed chromium. Exit 1 on any failed step.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
let pw; try { pw = await import('playwright'); } catch { try { pw = await import('playwright-core'); } catch { console.error('NOT RUN: playwright is not installed. In this folder: npm i && (npx playwright install chromium | or set PERF_BROWSER_CHANNEL=chrome)'); process.exit(4); } }
const cfg = JSON.parse(readFileSync(process.env.PERF_CONFIG || join(here, 'perf.config.json')));
const flows = process.argv[2] ? JSON.parse(readFileSync(process.argv[2])) : (cfg.e2e?.flows || []);
if (!/^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])/.test(cfg.baseUrl) && !cfg.authorizedRemote) { console.error('REFUSED: remote baseUrl not authorized'); process.exit(3); }
if (!flows.length) { console.error('NOT RUN: no flows (perf.config.json -> e2e.flows or a flows file)'); process.exit(4); }
const outDir = join(process.env.CLAUDE_PROJECT_DIR || join(here, '..', '..', '..'), '.claude', 'helmet', 'perf-out');
const sub = s => typeof s === 'string' ? s.replace('$USER', process.env.PERF_USER ?? '').replace('$PASS', process.env.PERF_PASS ?? '') : s;
const launch = { headless: true, ...(process.env.PERF_BROWSER_CHANNEL ? { channel: process.env.PERF_BROWSER_CHANNEL } : {}), ...(process.env.PERF_BROWSER_PATH ? { executablePath: process.env.PERF_BROWSER_PATH } : {}) };
const browser = await pw.chromium.launch(launch);
const report = [];
for (const flow of flows) {
  const ctx = await browser.newContext(); const page = await ctx.newPage();
  const consoleErrors = [], failedRequests = []; let status = null;
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)); });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + String(e).slice(0, 200)));
  page.on('response', r => { if (r.status() >= 400 && r.request().resourceType() !== 'image') failedRequests.push(r.status() + ' ' + r.url().replace(cfg.baseUrl, '')); if (r.request().isNavigationRequest() && r.frame() === page.mainFrame()) status = r.status(); });
  const steps = []; let ok = true;
  for (const st of flow.steps) {
    const [kind] = Object.keys(st), arg = st[kind], t0 = Date.now(); let err = null;
    try {
      if (kind === 'goto') await page.goto(cfg.baseUrl + arg, { waitUntil: 'load' });
      else if (kind === 'fill') await page.fill(arg[0], sub(arg[1]));
      else if (kind === 'click') await Promise.all([page.waitForLoadState('load').catch(() => {}), page.click(arg)]);
      else if (kind === 'select') await page.selectOption(arg[0], arg[1]);
      else if (kind === 'press') await page.keyboard.press(arg);
      else if (kind === 'waitFor') await page.waitForSelector(arg, { timeout: 10000 });
      else if (kind === 'expectText') await page.waitForFunction(t => document.body.innerText.includes(t), arg, { timeout: 10000 });
      else if (kind === 'expectNoText') { if ((await page.innerText('body')).includes(arg)) throw new Error('unexpected text: ' + arg); }
      else if (kind === 'expectUrl') { const re = new RegExp(arg.replace(/^\/|\/$/g, '')); await page.waitForURL(u => re.test(u.toString()), { timeout: 10000 }); }
      else if (kind === 'expectStatus') { if (status !== arg) throw new Error('status ' + status + ' != ' + arg); }
      else throw new Error('unknown step ' + kind);
    } catch (e) { err = String(e.message || e).split('\n')[0].slice(0, 200); ok = false; }
    steps.push({ step: kind, arg: kind === 'fill' ? arg[0] : arg, ms: Date.now() - t0, ok: !err, ...(err ? { error: err } : {}) });
    if (err) break;
  }
  report.push({ flow: flow.name, ok, steps, consoleErrors, failedRequests, totalMs: steps.reduce((s, x) => s + x.ms, 0) });
  await ctx.close();
}
await browser.close();
mkdirSync(outDir, { recursive: true }); const f = join(outDir, `e2e-${Date.now()}.json`); writeFileSync(f, JSON.stringify(report, null, 2));
for (const r of report) console.log((r.ok ? 'PASS' : 'FAIL') + ' ' + r.flow + ' ' + r.totalMs + 'ms' + (r.consoleErrors.length ? ' consoleErrors=' + r.consoleErrors.length : '') + (r.failedRequests.length ? ' failedRequests=' + r.failedRequests.length : '') + (r.ok ? '' : ' :: ' + r.steps.at(-1).error));
console.log('saved', f);
process.exit(report.every(r => r.ok) ? 0 : 1);
