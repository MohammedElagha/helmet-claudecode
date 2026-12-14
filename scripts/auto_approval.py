"""Human-in-the-loop automation: modes, approval requests, review checkpoints, decision log.

AUTONOMOUS (default): humans are asked only for gated (EXTREME) actions.
HUMAN_GUIDED: one task at a time; every task ends with a checkpoint that LOCKS code edits until
the human approves / rejects / modifies.

Safety invariant: silence (timeout) NEVER authorizes anything. After the deadline an action is
HOLD (default) or REJECTED. Only a *reversible, non-production* action with a prior explicit human
approval of the same key may be inferred as PROCEED. Irreversible and production actions never are.

State: <state>/automation/approvals.jsonl (append-only), <state>/automation/mode.
Decisions are also appended to approval.memoryFile for reuse across sessions.
Exit codes: 0 approved/ok, 1 rejected, 2 usage/unknown, 4 timeout/hold, 5 pending.
"""
import argparse
import datetime
import json
import os
import re
import sys

from auto_common import DEFAULT_GATES, acfg, auto_state, emit, now, repo_root

CLASSES = ("reversible", "irreversible", "production")


class Store:
    def __init__(self, cfg=None, root=None):
        self.cfg = cfg or acfg()
        self.root = root or repo_root()
        self.dir = auto_state()
        self.log = os.path.join(self.dir, "approvals.jsonl")
        self.mode_file = os.path.join(self.dir, "mode")
        self.ttl = int(os.environ.get("HELMET_APPROVAL_TTL") or self.cfg["approval"]["timeoutSeconds"])

    # ---- low level
    def events(self):
        out = []
        try:
            with open(self.log, encoding="utf-8") as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            pass
        return out

    def add(self, **ev):
        ev.setdefault("ts", now())
        with open(self.log, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(ev, sort_keys=True) + "\n")

    def mode(self, new=None):
        if new:
            new = new.upper()
            if new not in ("AUTONOMOUS", "HUMAN_GUIDED"):
                raise ValueError("mode must be autonomous or human_guided")
            with open(self.mode_file, "w", encoding="utf-8") as f:
                f.write(new)
        try:
            with open(self.mode_file, encoding="utf-8") as f:
                m = f.read().strip().upper()
                if m in ("AUTONOMOUS", "HUMAN_GUIDED"):
                    return m
        except OSError:
            pass
        return str(self.cfg.get("mode", "AUTONOMOUS")).upper()

    def request_ev(self, rid):
        for e in self.events():
            if e["id"] == rid and e["event"] in ("request", "checkpoint"):
                return e
        return None

    def state(self, rid):
        req, dec, timed = None, None, False
        for e in self.events():
            if e["id"] != rid:
                continue
            if e["event"] in ("request", "checkpoint"):
                req = e
            elif e["event"] == "decision":
                dec = e
            elif e["event"] == "timeout":
                timed = True
        if not req:
            return "UNKNOWN", None
        if dec:
            return dec["decision"].upper(), dec
        if timed or (req.get("deadline", 0) > 0 and now() >= req["deadline"]):
            return "TIMEOUT", None
        return "PENDING", None

    # ---- operations
    def request(self, key, text, cls="irreversible"):
        if cls not in CLASSES:
            raise ValueError("class must be one of %s" % ", ".join(CLASSES))
        deadline = 0 if self.mode() == "HUMAN_GUIDED" else now() + self.ttl
        rid = "A%d-%d" % (now(), os.getpid())
        self.add(id=rid, event="request", key=clean(key), text=clean(text), **{"class": cls}, deadline=deadline)
        return rid, deadline

    def checkpoint(self, n, title):
        rid = "C%d-%d" % (now(), os.getpid())
        self.add(id=rid, event="checkpoint", key="task-%s" % n, text=clean(title), deadline=0, **{"class": "reversible"})
        return rid

    def decide(self, rid, decision, note="", inferred=False):
        st, _ = self.state(rid)
        if st == "UNKNOWN":
            raise KeyError(rid)
        kind = "inferred" if inferred else "explicit"
        self.add(id=rid, event="decision", decision=decision, kind=kind, note=clean(note))
        req = self.request_ev(rid)
        mem = os.path.join(self.root, self.cfg["approval"]["memoryFile"])
        os.makedirs(os.path.dirname(mem), exist_ok=True)
        with open(mem, "a", encoding="utf-8", newline="\n") as f:
            f.write("- %s | %s | %s | %s: %s%s\n" % (datetime.date.today().isoformat(), kind, decision, req["key"], req["text"], (" - " + clean(note)) if note else ""))

    def precedent(self, key):
        mem = os.path.join(self.root, self.cfg["approval"]["memoryFile"])
        last = None
        try:
            with open(mem, encoding="utf-8") as f:
                for line in f:
                    parts = [p.strip() for p in line.lstrip("- ").split("|")]
                    if len(parts) >= 4 and parts[1] == "explicit" and parts[3].startswith(key + ":"):
                        last = parts[2]
        except OSError:
            pass
        return last

    def resolve(self, rid):
        st, dec = self.state(rid)
        if st == "UNKNOWN":
            return "UNKNOWN", 2
        if st == "PENDING":
            return "PENDING (still inside the window)", 5
        if st != "TIMEOUT":
            return st, 0 if st in ("APPROVED", "MODIFIED") else 1
        if not any(e["id"] == rid and e["event"] == "timeout" for e in self.events()):
            self.add(id=rid, event="timeout", note="no response")
        req = self.request_ev(rid)
        prior = self.precedent(req["key"])
        if prior == "rejected":
            self.decide(rid, "rejected", "inferred from prior explicit rejection", inferred=True)
            return "REJECTED (inferred from prior explicit rejection)", 1
        if prior == "approved" and req["class"] == "reversible" and self.cfg["approval"]["inferFromMemory"]:
            self.decide(rid, "approved", "inferred from prior explicit approval (reversible)", inferred=True)
            return "PROCEED (inferred: reversible action with prior explicit approval)", 0
        if self.cfg["approval"]["onTimeout"] == "reject":
            self.decide(rid, "rejected", "timeout policy: reject", inferred=True)
            return "REJECTED (timeout policy)", 1
        return ("HOLD: no human decision and no safe precedent (class=%s). Do NOT perform the action; take the safest authorized alternative and report it." % req["class"]), 4

    def approved(self, key=None):
        """True if the latest request (for ``key`` when given) has a fresh approved/modified decision."""
        evs = self.events()
        reqs = [e for e in evs if e["event"] == "request" and (key is None or e["key"] == key)]
        if not reqs:
            return False
        rid = reqs[-1]["id"]
        for e in reversed(evs):
            if e["id"] == rid and e["event"] == "decision":
                return e["decision"] in ("approved", "modified") and now() - e["ts"] < self.ttl
        return False

    def pending(self):
        ids = []
        for e in self.events():
            if e["event"] in ("request", "checkpoint") and e["id"] not in ids:
                ids.append(e["id"])
        out = []
        for rid in ids:
            if self.state(rid)[0] == "PENDING":
                r = self.request_ev(rid)
                out.append(r)
        return out

    def locked(self):
        """Task lock: an open HUMAN_GUIDED checkpoint blocks code edits."""
        return self.mode() == "HUMAN_GUIDED" and any(p["event"] == "checkpoint" for p in self.pending())

    def memory(self, kw):
        mem = os.path.join(self.root, self.cfg["approval"]["memoryFile"])
        rows = []
        try:
            with open(mem, encoding="utf-8") as f:
                rows = [l.rstrip("\n") for l in f if kw.lower() in l.lower() and re.search(r"\| (explicit|inferred) \|", l)]
        except OSError:
            pass
        rows.sort(key=lambda l: (0 if "| explicit |" in l else 1), reverse=False)
        return list(reversed([r for r in rows if "| explicit |" in r])) + list(reversed([r for r in rows if "| inferred |" in r]))


def clean(s):
    return re.sub(r"\s+", " ", str(s))[:300]


def all_gates(cfg):
    gates = list(DEFAULT_GATES) if cfg["approval"].get("useDefaultGates", True) else []
    gates += cfg["approval"].get("gates", [])
    return gates


def match_gate(cfg, command):
    for g in all_gates(cfg):
        try:
            if re.search(g["pattern"], command):
                return g
        except (re.error, KeyError):
            continue
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="approval")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mode")
    m.add_argument("action", nargs="?", choices=["set"])
    m.add_argument("value", nargs="?")
    r = sub.add_parser("request")
    r.add_argument("key")
    r.add_argument("text")
    r.add_argument("--class", dest="cls", default="irreversible", choices=CLASSES)
    c = sub.add_parser("checkpoint")
    c.add_argument("n")
    c.add_argument("title")
    d = sub.add_parser("decide")
    d.add_argument("id")
    d.add_argument("decision", choices=["approved", "rejected", "modified"])
    d.add_argument("note", nargs="?", default="")
    d.add_argument("--inferred", action="store_true")
    for n in ("status", "resolve"):
        sub.add_parser(n).add_argument("id")
    w = sub.add_parser("wait")
    w.add_argument("id")
    w.add_argument("max_seconds", nargs="?", type=int, default=0)
    ap_ = sub.add_parser("approved")
    ap_.add_argument("--key")
    sub.add_parser("pending")
    sub.add_parser("locked")
    mem = sub.add_parser("memory")
    mem.add_argument("keyword")
    g = sub.add_parser("gates")
    g.add_argument("--json", action="store_true")
    n = ap.parse_args(argv)
    s = Store()
    try:
        if n.cmd == "mode":
            if n.action == "set":
                s.mode(n.value or "")
            print(s.mode())
        elif n.cmd == "request":
            rid, dl = s.request(n.key, n.text, n.cls)
            print(rid)
            print("deadline: %s (%ds); on silence run: resolve %s (never authorizes)" % (datetime.datetime.fromtimestamp(dl).strftime("%F %T"), s.ttl, rid) if dl else "no deadline (HUMAN_GUIDED)")
        elif n.cmd == "checkpoint":
            print(s.checkpoint(n.n, n.title))
            print("code edits are locked until: decide <id> approved|rejected|modified")
        elif n.cmd == "decide":
            s.decide(n.id, n.decision, n.note, n.inferred)
            print("%s %s (%s)" % (n.id, n.decision, "inferred" if n.inferred else "explicit"))
        elif n.cmd == "status":
            st, _ = s.state(n.id)
            print(st)
            return {"APPROVED": 0, "MODIFIED": 0, "REJECTED": 1, "TIMEOUT": 4, "PENDING": 5}.get(st, 2)
        elif n.cmd == "wait":
            import time
            start = now()
            while True:
                st, _ = s.state(n.id)
                if st != "PENDING":
                    print(st)
                    return {"APPROVED": 0, "MODIFIED": 0, "REJECTED": 1, "TIMEOUT": 4}.get(st, 2)
                if n.max_seconds and now() - start >= n.max_seconds:
                    print("PENDING")
                    return 5
                time.sleep(2)
        elif n.cmd == "resolve":
            msg, code = s.resolve(n.id)
            print(msg)
            return code
        elif n.cmd == "approved":
            return 0 if s.approved(n.key) else 1
        elif n.cmd == "pending":
            for p in s.pending():
                print("%s %s %s" % (p["id"], p["key"], p["text"]))
        elif n.cmd == "locked":
            return 0 if s.locked() else 1
        elif n.cmd == "memory":
            rows = s.memory(n.keyword)
            print("\n".join(rows) if rows else "(no precedent for '%s')" % n.keyword)
        elif n.cmd == "gates":
            emit([{"id": g["id"], "class": g.get("class", "irreversible"), "pattern": g["pattern"]} for g in all_gates(s.cfg)], True)
    except (ValueError, KeyError) as exc:
        print("error: %s" % exc)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
