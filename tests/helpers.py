import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELMET = os.path.join(ROOT, "bin", "helmet.py")


def run(args, cwd=None, stdin=None, env=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run([sys.executable] + args, cwd=cwd, input=stdin, capture_output=True, text=True, env=e)


def helmet(*args, cwd=None):
    return run([HELMET] + list(args), cwd=cwd)


def make_project(files):
    d = tempfile.mkdtemp(prefix="helmet-test-")
    for rel, content in files.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
    return d


def tree(d):
    out = {}
    for dp, _, fns in os.walk(d):
        for fn in fns:
            p = os.path.join(dp, fn)
            out[os.path.relpath(p, d)] = open(p, "rb").read()
    return out
