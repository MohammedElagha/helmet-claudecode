// Open-model (constant-arrival-rate) k6 stage: warm-up then measured window. One run per RPS stage (see load.py).
// TARGET_RPS = HTTP requests/s (iterations/s = RPS / requestsPerIteration). Config: PERF_CONFIG (perf.config.json).
// Auth: none | header (PERF_AUTH_HEADER='Name: value' from env) | login-form (POST fields, optional CSRF input).
import http from 'k6/http';
import { check } from 'k6';
const cfg = JSON.parse(open(__ENV.PERF_CONFIG));
const RPS = Number(__ENV.TARGET_RPS), PER = cfg.workload.requestsPerIteration, ITER = Math.max(1, Math.round(RPS / PER));
const eps = cfg.loadEndpoints, WARM = cfg.warmupSec, RUN = cfg.measureSec;
export const options = {
  discardResponseBodies: true,
  scenarios: {
    warmup: { executor: 'constant-arrival-rate', rate: Math.max(1, Math.round(ITER / 4)), timeUnit: '1s', duration: `${WARM}s`, preAllocatedVUs: 20, maxVUs: 400, tags: { phase: 'warmup' } },
    measure: { executor: 'constant-arrival-rate', rate: ITER, timeUnit: '1s', duration: `${RUN}s`, startTime: `${WARM}s`, preAllocatedVUs: 50, maxVUs: 2000, tags: { phase: 'measure' } },
  },
  thresholds: { 'http_req_failed{phase:measure}': [`rate<${cfg.abort.errorRate}`], 'http_req_duration{phase:measure}': [`p(95)<${cfg.abort.p95Ms}`] },
  summaryTrendStats: ['avg', 'p(50)', 'p(95)', 'p(99)', 'max'],
};
export function setup() {
  const a = cfg.auth || { type: 'none' };
  if (a.type === 'header' && __ENV.PERF_AUTH_HEADER) {
    const i = __ENV.PERF_AUTH_HEADER.indexOf(':');
    return { headers: { [__ENV.PERF_AUTH_HEADER.slice(0, i).trim()]: __ENV.PERF_AUTH_HEADER.slice(i + 1).trim() } };
  }
  if (a.type === 'login-form') { // credentials come from env, never from files
    const jar = http.cookieJar(); const body = { [a.userField || 'email']: __ENV.PERF_USER, [a.passField || 'password']: __ENV.PERF_PASS };
    if (a.csrfSelector) body[a.csrfField || '_token'] = http.get(cfg.baseUrl + (a.pagePath || a.loginPath)).html().find(a.csrfSelector).attr('value');
    http.post(cfg.baseUrl + a.loginPath, body, { redirects: 0 });
    const c = jar.cookiesForURL(cfg.baseUrl);
    return { headers: { Cookie: Object.entries(c).map(([k, v]) => `${k}=${v[0]}`).join('; ') } };
  }
  return { headers: {} };
}
export default function (d) {
  for (let i = 0; i < PER; i++) {
    const res = http.get(cfg.baseUrl + eps[(__ITER + i) % eps.length], { headers: d.headers });
    check(res, { 'status 2xx': r => r.status >= 200 && r.status < 300 });
  }
}
export function handleSummary(data) { return { [__ENV.SUMMARY_OUT]: JSON.stringify(data) }; }
