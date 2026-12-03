#!/usr/bin/env python3
"""Sample CPU%/RSS per process group + load average once per second into a CSV.
Usage: resources.py <out.csv> <seconds>. Linux/macOS (uses `ps`); NOT supported on Windows.
Application-process metrics, not whole-server metrics."""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_cfg  # noqa: E402

out, secs = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 60
names = load_cfg().get("processes", [])
cores = os.cpu_count() or 1
with open(out, "w") as f:
    f.write("ts,proc,cpu_pct,rss_mb,loadavg1,cores\n")
    for _ in range(secs):
        ts = int(time.time())
        la = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0
        agg = {}
        for line in subprocess.run(["ps", "-eo", "comm,pcpu,rss"], capture_output=True, text=True).stdout.splitlines()[1:]:
            parts = line.rsplit(None, 2)
            if len(parts) != 3:
                continue
            comm, cpu, rss = os.path.basename(parts[0]), parts[1], parts[2]
            g = re.sub(r"[0-9.]+$", "", comm)
            if g in names:
                a = agg.setdefault(g, [0.0, 0.0])
                a[0] += float(cpu); a[1] += float(rss) / 1024
        for g, (c, r) in agg.items():
            f.write("%d,%s,%.1f,%.1f,%.2f,%d\n" % (ts, g, c, r, la, cores))
        f.flush()
        time.sleep(1)
