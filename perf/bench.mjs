// Real-browser lab metrics via Playwright + CDP. Usage: node bench.mjs [runs=5] [/page ...]
// Lab (synthetic) metrics only, not real-user data. JS heap (V8) is reported separately from browser-process RSS.
// Auth (perf.config.json -> auth): none | login-form {loginPath,userSelector,passSelector,submitSelector,successUrl}; credentials from env PERF_USER/PERF_PASS.
let pw; try { pw = await import('playwright'); } catch { try { pw = await import('playwright-core'); } catch { console.error('NOT RUN: playwright is not installed (npm i in this folder; set PERF_BROWSER_CHANNEL=chrome to reuse system Chrome)'); process.exit(4); } }
const chromium = pw.chromium;
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const cfg = JSON.parse(readFileSync(process.env.PERF_CONFIG || join(here, 'perf.config.json')));
const outDir = join(process.env.CLAUDE_PROJECT_DIR || join(here, '..', '..', '..'), '.claude', 'helmet', 'perf-out');
const [runsArg, ...pagesArg] = process.argv.slice(2);
const runs = Number(runsArg) || 5, pages = pagesArg.length ? pagesArg : cfg.pages;
if (!/^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])/.test(cfg.baseUrl) && !cfg.authorizedRemote) { console.error('REFUSED: remote baseUrl not authorized'); process.exit(3); }
const med = a => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
const browser = await chromium.launch({ headless: true, ...(process.env.PERF_BROWSER_CHANNEL ? { channel: process.env.PERF_BROWSER_CHANNEL } : {}), ...(process.env.PERF_BROWSER_PATH ? { executablePath: process.env.PERF_BROWSER_PATH } : {}) });
const ctx = await browser.newContext(); const page = await ctx.newPage(); const cdp = await ctx.newCDPSession(page);
const a = cfg.auth || { type: 'none' };
if (a.type === 'login-form') {
  await page.goto(cfg.baseUrl + a.loginPath);
  await page.fill(a.userSelector, process.env.PERF_USER ?? ''); await page.fill(a.passSelector, process.env.PERF_PASS ?? '');
  await Promise.all([page.waitForURL(a.successUrl || '**/*'), page.click(a.submitSelector)]);
}
await cdp.send('Performance.enable'); await cdp.send('HeapProfiler.enable');
const rssMb = () => { try { const p = browser.process()?.pid; return +execSync(`ps -o rss= -p ${p} --ppid ${p}`).toString().split('\n').reduce((s, v) => s + (+v || 0), 0) / 1024 } catch { return null } };
await page.addInitScript(() => { window.__p = { lcp: 0, cls: 0, long: 0, longN: 0 };
  new PerformanceObserver(l => { for (const e of l.getEntries()) window.__p.lcp = e.startTime }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__p.cls += e.value }).observe({ type: 'layout-shift', buffered: true });
  new PerformanceObserver(l => { for (const e of l.getEntries()) { window.__p.long += e.duration; window.__p.longN++ } }).observe({ type: 'longtask', buffered: true }); });
const metrics = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m => [m.name, m.value]));
// CSS entries: {text, ranges}; JS entries (V8 block coverage): {source, functions:[{ranges:[{startOffset,endOffset,count}]}]} - outer ranges first, inner ones override.
const unused = cov => { let tot = 0, used = 0; for (const c of cov) {
  if (c.ranges) { tot += c.text?.length ?? 0; used += c.ranges.reduce((s, r) => s + r.end - r.start, 0); continue; }
  const len = c.source?.length ?? 0; if (!len || !c.functions) continue; const map = new Uint8Array(len);
  for (const f of c.functions) for (const r of f.ranges) map.fill(r.count > 0 ? 1 : 0, r.startOffset, Math.min(r.endOffset, len));
  tot += len; used += map.reduce((a, b) => a + b, 0); }
  return tot ? +(100 * (1 - used / tot)).toFixed(1) : 0 };
const out = [];
for (const path of pages) {
  const samples = [];
  for (let i = 0; i < runs; i++) {
    await page.coverage.startJSCoverage(); await page.coverage.startCSSCoverage();
    await cdp.send('HeapProfiler.collectGarbage'); const m0 = await metrics();
    await page.goto(cfg.baseUrl + path, { waitUntil: 'load' }); await page.waitForTimeout(800);
    const nav = await page.evaluate(() => { const n = performance.getEntriesByType('navigation')[0]; const f = performance.getEntriesByName('first-contentful-paint')[0];
      return { ttfb: n.responseStart, load: n.loadEventEnd, fcp: f?.startTime ?? null, ...window.__p,
        res: performance.getEntriesByType('resource').map(r => ({ n: r.name, t: r.initiatorType, size: r.transferSize, enc: r.encodedBodySize, dec: r.decodedBodySize, block: r.renderBlockingStatus })) }; });
    const js = await page.coverage.stopJSCoverage(), css = await page.coverage.stopCSSCoverage(); const m1 = await metrics();
    const urls = nav.res.map(r => r.n);
    samples.push({ ttfbMs: nav.ttfb, fcpMs: nav.fcp, lcpMs: nav.lcp, cls: +nav.cls.toFixed(4), loadMs: nav.load, longTasksMs: nav.long, longTaskCount: nav.longN,
      requests: nav.res.length + 1, transferKb: +(nav.res.reduce((s, r) => s + r.size, 0) / 1024).toFixed(1),
      jsKb: +(nav.res.filter(r => r.t === 'script').reduce((s, r) => s + r.dec, 0) / 1024).toFixed(1),
      cssKb: +(nav.res.filter(r => r.n.includes('.css')).reduce((s, r) => s + r.dec, 0) / 1024).toFixed(1),
      unusedJsPct: unused(js), unusedCssPct: unused(css), duplicateRequests: urls.length - new Set(urls).size,
      renderBlocking: nav.res.filter(r => r.block === 'blocking').length, uncompressed: nav.res.filter(r => r.dec > 10240 && r.enc >= r.dec).length,
      mainThreadMs: +((m1.TaskDuration - m0.TaskDuration) * 1000).toFixed(1), scriptMs: +((m1.ScriptDuration - m0.ScriptDuration) * 1000).toFixed(1),
      jsHeapMb: +(m1.JSHeapUsedSize / 1048576).toFixed(2), browserRssMb: rssMb() && +rssMb().toFixed(1) });
  }
  const agg = Object.fromEntries(Object.keys(samples[0]).map(k => [k, samples.every(s => s[k] != null) ? +med(samples.map(s => s[k])).toFixed(2) : null]));
  const heap = []; for (let i = 0; i < 10; i++) { await page.reload(); await cdp.send('HeapProfiler.collectGarbage'); heap.push((await metrics()).JSHeapUsedSize / 1048576) }
  agg.heapGrowthMbOver10Reloads = +(heap[9] - heap[0]).toFixed(2);
  out.push({ page: path, runs, median: agg, samples });
}
await browser.close();
mkdirSync(outDir, { recursive: true }); const f = join(outDir, `browser-${Date.now()}.json`); writeFileSync(f, JSON.stringify(out, null, 2));
for (const o of out) console.log(o.page, JSON.stringify(o.median));
console.log('saved', f);
