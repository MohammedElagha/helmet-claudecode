#!/usr/bin/env python3
"""Pre-commit/CI scanner: secrets, private-project references and personal data.
Usage: scan.py [path]   Exit 1 on any finding. Standard library only.
Patterns are assembled from fragments so this file does not match itself."""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
J = "".join
SECRETS = {
    "private key block": re.compile(J(["-----BEGIN ", r"[A-Z ]*PRIVATE KEY-----"])),
    "AWS access key": re.compile(J([r"\bAK", r"IA[0-9A-Z]{16}\b"])),
    "GitHub token": re.compile(J([r"\bgh[pousr]", r"_[A-Za-z0-9]{30,}\b"])),
    "GitHub fine-grained token": re.compile(J([r"\bgithub", r"_pat_[A-Za-z0-9_]{30,}"])),
    "Slack token": re.compile(J([r"\bxox[baprs]", r"-[A-Za-z0-9-]{10,}"])),
    "Anthropic/OpenAI style key": re.compile(J([r"\bsk", r"-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}"])),
    "Google API key": re.compile(J([r"\bAI", r"za[0-9A-Za-z_-]{35}\b"])),
    "bearer literal": re.compile(r"(?i)authorization:\s*bearer\s+[A-Za-z0-9._-]{20,}"),
    "hardcoded password": re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key)\b\s*[:=]\s*['\"][^'\"\s$<{]{8,}['\"]"),
}
PRIVATE = {  # original-project and personal references that must not ship
    "original project name": re.compile(J(["inventory", r"[-_ ]system"]), re.I),
    "original repo owner": re.compile(J(["rodel", "dichoso"]), re.I),
    "personal email": re.compile(J(["dev\\.", "magha@"]), re.I),
    "local path": re.compile(J([r"/var/www/", "html/inventory"])),
    "home path": re.compile(J([r"/home/", r"(?!runner\b|user\b|you\b|me\b|\$)[a-z][a-z0-9_-]+/"])),
    "original domain class": re.compile(J([r"\bShipment", "Service\\b"])),
}
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", ".claude", "scratch"}
SKIP_EXT = {".zip", ".png", ".jpg", ".gif", ".pyc", ".ico"}
ALLOW = {  # (rule, file suffix) pairs that are legitimate
    ("home path", "docs/security.md"),
}


def files():
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            if os.path.splitext(fn)[1].lower() not in SKIP_EXT:
                yield os.path.join(dp, fn)


def main():
    bad = []
    for p in files():
        rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        try:
            text = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        for table in (SECRETS, PRIVATE):
            for name, rx in table.items():
                if (name, rel) in ALLOW:
                    continue
                for m in rx.finditer(text):
                    line = text.count("\n", 0, m.start()) + 1
                    bad.append("%s:%d: %s" % (rel, line, name))
    for b in bad:
        print(b)
    print("scan: %d finding(s)" % len(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
