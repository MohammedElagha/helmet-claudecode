#!/usr/bin/env python3
"""Build a reproducible release ZIP of tracked files. Usage: build_zip.py [out.zip]
Uses `git ls-files` so ignored/untracked files never ship. Standard library only."""
import os
import subprocess
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
version = open(os.path.join(ROOT, "VERSION")).read().strip()
out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "helmet-claudecode-%s.zip" % version)
os.makedirs(os.path.dirname(out), exist_ok=True)
files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
prefix = "helmet-claudecode-%s/" % version
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(x for x in files if x):
        full = os.path.join(ROOT, f)
        if not os.path.isfile(full):
            continue
        zi = zipfile.ZipInfo(prefix + f, date_time=(2026, 1, 1, 0, 0, 0))
        zi.external_attr = (0o755 if os.access(full, os.X_OK) else 0o644) << 16
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, open(full, "rb").read())
print(out)
