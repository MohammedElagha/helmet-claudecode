#!/usr/bin/env python3
"""Collect MEASURED results from perf-out into one flat metrics.json for score.py. Nothing is estimated:
a metric with no measurement is simply absent (and lowers coverage). Worst case across pages/URIs wins.
Usage: collect.py [--out metrics.json]   then: score.py <perf-out>/metrics.json
Reads the newest of: browser-*.json (bench.mjs), profile-*.json (profile-request.php), http-latency-*.json."""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import out_dir  # noqa: E402

d = out_dir()


def newest(pattern):
    fs = sorted(glob.glob(os.path.join(d, pattern)), key=os.path.getmtime)
    return (json.load(open(fs[-1])), os.path.basename(fs[-1])) if fs else (None, None)


m, src = {}, {}


def worst(key, vals, src_name):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if vals:
        m[key], src[key] = round(max(vals), 3), src_name


br, name = newest("browser-*.json")
for k, mk in (("ttfbMs", "ttfbMs"), ("fcpMs", "fcpMs"), ("lcpMs", "lcpMs"), ("cls", "cls"), ("longTasksMs", "longTasksMs"),
              ("transferKb", "transferKb"), ("requests", "requests")):
    worst("browser." + k, [p["median"].get(mk) for p in br or []], name)
pr, name = newest("profile-*.json")
warm = [r for r in pr or [] if r.get("phase") == "warm" and r.get("status", 500) < 400]
for k, rk in (("requestMs", "requestMs"), ("peakMemMb", "peakMemMb")):  # warm = steady state
    worst("backend." + k, [r.get(rk) for r in warm], name)
for k, rk in (("queries", "queries"), ("totalMs", "dbTotalMs"), ("duplicates", "duplicates"), ("nPlusOne", "nPlusOne")):
    worst("database." + k, [r.get(rk) for r in warm], name)
out = {"metrics": m, "sources": src}
path = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(d, "metrics.json")
json.dump(m, open(path, "w"), indent=2)
print(json.dumps({"written": path, "measured": sorted(m), "sources": src}, indent=2))
if not m:
    sys.stderr.write("NOTHING MEASURED: run bench.mjs and/or profile-request.php first.\n")
    sys.exit(4)
