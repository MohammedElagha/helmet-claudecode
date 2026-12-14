"""Risk automation: assess the ACTUAL git diff and map a level to required checks.

Levels: LOW < MEDIUM < HIGH < CRITICAL < EXTREME. The final level is the stricter of the
pre-implementation estimate and the diff-based floor computed here.
CLI: auto_risk.py assess [--base REF] [--estimate LEVEL] [--files a b ...] [--json]
     auto_risk.py policy LEVEL [--json]      auto_risk.py approval-required LEVEL (exit 0 = yes)
"""
import argparse
import sys

from auto_common import LEVELS, acfg, changed_files, changed_lines, emit, level_index, match_any, max_level

# (globs, level, reason). Stack-neutral; profiles and projects add their own via automation.risk.signals.
DEFAULT_SIGNALS = [
    (["package.json", "composer.json", "pyproject.toml", "requirements*.txt", "go.mod", "pom.xml", "build.gradle*", "**/*.csproj", "Gemfile", "Cargo.toml"],
     "MEDIUM", "dependency or build manifest"),
    (["**/migrations/**", "**/*.sql", "prisma/schema.prisma", "**/schema.rb"], "HIGH", "schema or migration change"),
    (["**/auth/**", "**/*auth*.*", "**/*permission*", "**/*policy*", "**/*policies*", "**/middleware/**", "**/*role*.*"], "HIGH", "authentication or authorization"),
    (["**/*payment*", "**/*billing*", "**/*checkout*", "**/*refund*", "**/*invoice*"], "HIGH", "money or payment flow"),
    ([".github/workflows/**", "**/Dockerfile*", "**/docker-compose*", "**/deploy*/**", "**/*terraform*/**", "**/*.tf"], "HIGH", "CI, deployment or infrastructure"),
]
TEST_GLOBS = ["tests/**", "test/**", "**/__tests__/**", "**/*.test.*", "**/*.spec.*", "**/*_test.*", "**/test_*.*"]


def project_signals(cfg):
    sig = []
    if cfg["risk"].get("useDefaultSignals", True):
        sig += [{"match": g, "level": lv, "reason": why} for g, lv, why in DEFAULT_SIGNALS]
    high = (cfg["_project"].get("risk") or {}).get("highPatterns") or []  # existing Helmet setting, still honored
    if high:
        sig.append({"match": high, "level": "HIGH", "reason": "matches risk.highPatterns"})
    sig += cfg["risk"].get("signals", [])
    return sig


def assess(cfg, files=None, base=None, estimate=None, cwd=None):
    base = base or cfg["risk"].get("base", "main")
    excl = cfg["risk"].get("exclude", [])
    if files is None:
        files = changed_files(base, cwd, excl)
    else:
        files = [f for f in files if not match_any(f, excl)]
    lvl, why = "LOW", []
    if not files:
        res = {"level": "LOW", "floor": "LOW", "estimate": estimate, "reasons": ["no code changes"], "files": 0, "lines": 0, "escalated": False}
        return finish(res, estimate)
    non_test = [f for f in files if not match_any(f, TEST_GLOBS)]
    if non_test:
        lvl, why = "MEDIUM", ["source change"]
    else:
        why = ["tests only"]
    for s in project_signals(cfg):
        pats = [s["match"]] if isinstance(s.get("match"), str) else list(s.get("match") or [])
        hit = [f for f in files if match_any(f, pats)]
        needs_all = s.get("all")
        if needs_all and not all(any(match_any(f, [g]) for f in files) for g in needs_all):
            continue
        if (hit or needs_all) and level_index(s.get("level")) >= 0:
            lvl = max_level(lvl, str(s["level"]).upper())
            why.append("%s (%s)" % (s.get("reason", "signal"), hit[0] if hit else "combination"))
    lines = changed_lines(base, files, cwd)
    size = cfg["risk"]["size"]
    if len(files) > size["files"] or lines > size["lines"]:
        bumped = LEVELS[min(level_index(lvl) + 1, level_index("CRITICAL"))]
        if level_index(lvl) >= level_index("MEDIUM"):
            lvl = max_level(lvl, bumped)
            why.append("large change (%d files, %d lines)" % (len(files), lines))
    res = {"level": lvl, "floor": lvl, "estimate": estimate, "reasons": why, "files": len(files), "lines": lines, "escalated": False}
    return finish(res, estimate)


def finish(res, estimate):
    if estimate and level_index(estimate) >= 0:
        final = max_level(res["floor"], estimate.upper())
        res["escalated"] = level_index(res["floor"]) > level_index(estimate)
        res["level"] = final
    return res


def policy(cfg, level):
    pol = cfg["risk"]["policy"].get(level.upper()) or {"required": [], "optional": []}
    need_ok = level_index(level) >= level_index(cfg["risk"]["approvalAtOrAbove"])
    return {"level": level.upper(), "required": pol.get("required", []), "optional": pol.get("optional", []), "humanApproval": need_ok}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="risk")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("assess")
    a.add_argument("--base")
    a.add_argument("--estimate")
    a.add_argument("--files", nargs="*")
    a.add_argument("--json", action="store_true")
    p = sub.add_parser("policy")
    p.add_argument("level")
    p.add_argument("--json", action="store_true")
    r = sub.add_parser("approval-required")
    r.add_argument("level")
    n = ap.parse_args(argv)
    cfg = acfg()
    if n.cmd == "assess":
        if n.estimate and level_index(n.estimate) < 0:
            print("unknown level '%s' (valid: %s)" % (n.estimate, ", ".join(LEVELS)))
            return 2
        res = assess(cfg, n.files, n.base, n.estimate)
        res["policy"] = policy(cfg, res["level"])
        if n.json:
            emit(res, True)
        else:
            print("RISK=" + res["level"])
            for w in res["reasons"]:
                print("- " + w)
            print("- files=%d lines=%d" % (res["files"], res["lines"]))
            if res["escalated"]:
                print("- ESCALATED: diff floor %s is above the estimate %s; run the extra checks" % (res["floor"], res["estimate"]))
            pol = res["policy"]
            print("required checks: %s | optional (na allowed with a reason): %s | human approval: %s" % (
                ", ".join(pol["required"]) or "none", ", ".join(pol["optional"]) or "none", "yes" if pol["humanApproval"] else "no"))
        return 0
    if level_index(n.level) < 0:
        print("unknown level '%s'" % n.level)
        return 2
    pol = policy(cfg, n.level)
    if n.cmd == "approval-required":
        return 0 if pol["humanApproval"] else 1
    emit(pol, n.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
