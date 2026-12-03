#!/usr/bin/env python3
"""Progressive k6 load test with safety stops. Usage: load.py [rps ...]
Default stages come from perf.config.json (10,100,250,500,1000 — 1000 is optional/configurable).
Requires k6. Local targets by default; remote needs authorizedRemote=true. Never run on production
without explicit user approval, a test window, monitoring and stop conditions."""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, load_cfg, out_dir, require_authorized  # noqa: E402

cfg = load_cfg()
require_authorized(cfg)
if not shutil.which("k6"):
    sys.stderr.write("k6 NOT INSTALLED - load metrics NOT MEASURED. Install: https://grafana.com/docs/k6/latest/set-up/install-k6/\n")
    sys.exit(4)
stages = [int(a) for a in sys.argv[1:]] or cfg["stages"]
run = os.path.join(out_dir(), time.strftime("load-%Y%m%d-%H%M%S"))
os.makedirs(run)
total = cfg["warmupSec"] + cfg["measureSec"] + 5
print("run dir: %s; load generator cores: %s" % (run, os.cpu_count()))
cfg_path = os.environ.get("PERF_CONFIG") or os.path.join(HERE, "perf.config.json")
for rps in stages:
    res = subprocess.Popen([sys.executable, os.path.join(HERE, "resources.py"), os.path.join(run, "resources-%d.csv" % rps), str(total)]) if os.name != "nt" else None
    env = dict(os.environ, TARGET_RPS=str(rps), SUMMARY_OUT=os.path.join(run, "k6-%d.json" % rps), PERF_CONFIG=cfg_path)
    with open(os.path.join(run, "k6-%d.log" % rps), "w") as log:
        rc = subprocess.run(["k6", "run", "--quiet", os.path.join(HERE, "k6-stage.js")], env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    if res:
        res.wait()
    try:
        m = json.load(open(env["SUMMARY_OUT"]))["metrics"]
    except (OSError, ValueError, KeyError):
        print("stage %d: k6 produced no summary (rc=%s)" % (rps, rc)); break
    v = lambda k, s: (m.get(k) or {}).get("values", {}).get(s, 0) or 0
    err, p95 = v("http_req_failed", "rate"), v("http_req_duration", "p(95)")
    print("stage %d rps: achieved=%.1f err=%.4f p95=%.0fms dropped_iters=%d vus_max=%d rc=%s" %
          (rps, v("http_reqs", "rate"), err, p95, v("dropped_iterations", "count"), v("vus_max", "value"), rc))
    if err > cfg["abort"]["errorRate"] or p95 > cfg["abort"]["p95Ms"]:
        print("SAFETY STOP at %d rps (error/latency threshold exceeded); not increasing load." % rps); break
    time.sleep(10)
print("done: %s (a stage is invalid if the load generator saturated: dropped_iters>0 with vus_max at cap, or generator CPU ~100%%)" % run)
