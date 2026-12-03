#!/usr/bin/env python3
"""Score measured metrics against budgets.json.
Usage: score.py metrics.json [budgets.json]
metrics.json: flat map {"browser.lcpMs": 1200, ...}. Omit anything NOT measured:
unmeasured metrics reduce Coverage and are never invented."""
import json
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(sys.argv[1]))
b = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "budgets.json")))


def score(v, spec):
    bud, fail = spec["budget"], spec["fail"]
    if spec.get("higher_is_better"):
        return 100.0 if v >= bud else 0.0 if v <= fail else 100 * (v - fail) / (bud - fail)
    return 100.0 if v <= bud else 0.0 if v >= fail else 100 * (fail - v) / (fail - bud)


cats, missing, failed_critical = {}, [], []
for k, spec in b["metrics"].items():
    c = k.split(".")[0]
    cat = cats.setdefault(c, {"s": 0.0, "n": 0, "tot": 0})
    cat["tot"] += 1
    if m.get(k) is None:
        missing.append(k)
        continue
    cat["s"] += score(m[k], spec)
    cat["n"] += 1
    breach = m[k] <= spec["fail"] if spec.get("higher_is_better") else m[k] >= spec["fail"]
    if k in b.get("critical", []) and breach:
        failed_critical.append(k)
overall = wm = cov = 0.0
per = {}
for c, w in b["weights"].items():
    x = cats.get(c)
    per[c] = round(x["s"] / x["n"], 1) if x and x["n"] else None
    cov += w * x["n"] / x["tot"] if x and x["tot"] else 0
    if per[c] is not None:
        overall += per[c] * w
        wm += w
overall = round(overall / wm, 1) if wm else None
cov = round(cov * 100 / sum(b["weights"].values()), 1)
if cov < 60: verdict = "INCONCLUSIVE"
elif failed_critical or (overall is not None and overall < 50): verdict = "FAIL"
elif (overall is not None and overall < 80) or missing: verdict = "WARNING"
else: verdict = "PASS"
print(json.dumps({"overall": overall, "categories": per, "coveragePct": cov,
                  "confidence": "High" if cov >= 90 else "Medium" if cov >= 60 else "Low",
                  "failedCritical": failed_critical, "missing": missing, "verdict": verdict}, indent=2))
