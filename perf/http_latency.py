#!/usr/bin/env python3
"""Sequential HTTP latency probe (stdlib only): p50/p95/p99 per endpoint.
Usage: http_latency.py [samples=50] [/path ...]   Low rate by design - NOT a load test.
Auth: set PERF_AUTH_HEADER='Authorization: Bearer ...' (never stored in files)."""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_cfg, out_dir, require_authorized  # noqa: E402

cfg = load_cfg()
require_authorized(cfg)
n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
paths = sys.argv[2:] or cfg["pages"]
hdr = {}
if os.environ.get("PERF_AUTH_HEADER") and ":" in os.environ["PERF_AUTH_HEADER"]:
    k, v = os.environ["PERF_AUTH_HEADER"].split(":", 1)
    hdr[k.strip()] = v.strip()
res = []
for p in paths:
    lat, errs = [], 0
    for _ in range(n):
        t = time.perf_counter()
        try:
            with urllib.request.urlopen(urllib.request.Request(cfg["baseUrl"] + p, headers=hdr), timeout=30) as r:
                r.read()
                errs += r.status >= 400
        except Exception:
            errs += 1
        lat.append((time.perf_counter() - t) * 1000)
    lat.sort()
    q = lambda f: round(lat[min(len(lat) - 1, int(f * len(lat)))], 2)
    res.append({"path": p, "samples": n, "errors": errs, "p50": q(.5), "p95": q(.95), "p99": q(.99), "maxMs": round(lat[-1], 2)})
open(os.path.join(out_dir(), "http-latency-%d.json" % time.time()), "w").write(json.dumps(res, indent=2))
print(json.dumps(res, indent=2))
