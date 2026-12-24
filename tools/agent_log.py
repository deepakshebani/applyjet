"""Agent run/event log. Every agent reports its runs here so the dashboard's Agents tab can show progress,
faults, errors and bugs.

  python tools/agent_log.py start  <agent> "<trigger>"                 -> prints run_id
  python tools/agent_log.py step   <agent> <run_id> <progress 0-100> "<step text>"
  python tools/agent_log.py event  <agent> <level> "<message>" [--run <run_id>] [--status open|fixed|resolved] [--fix "<text>"]
  python tools/agent_log.py end    <agent> <run_id> <done|warn|failed> "<summary>" [--processed N]
  python tools/agent_log.py show   [<agent>]                            -> recent runs and open issues

Levels: info | ok | warn (fault) | error | bug. Writes data/agent_log.jsonl (one JSON object per line).
--client <id> (or APPLYJET_CLIENT) writes to that client's own log, clients/<id>/data/agent_log.jsonl, and adds the field
"client"; in the dashboard database these objects are in the same two collections as the owner's.
Claude agents ALSO mirror the same objects into the dashboard database (address: CLAUDE.md):
collection `agent_runs` (doc id = run_id) and `agent_events` (doc id = event id), same fields as below.
"""
import argparse, datetime as dt, json, os, sys, uuid

import ws

PATH = ws.path("data", "agent_log.jsonl")
AGENTS = ["coordinator", "scout", "screener", "resume-writer", "resume-qa", "ats-hound", "tracker", "inbox-monitor", "outreach-drafter", "apply-assistant", "cover-letter-writer", "interview-coach", "salary-scout", "brain", "client-worker"]


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(obj):
    if ws.client() != ws.ME:
        obj["client"] = ws.client()
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    print(json.dumps(obj, ensure_ascii=False))


def read():
    # skip half-written lines (a crash mid-write leaves a truncated JSON line)
    if not os.path.exists(PATH):
        return []
    out = []
    for l in open(PATH, encoding="utf-8"):
        if not l.strip():
            continue
        try:
            out.append(json.loads(l))
        except json.JSONDecodeError:
            continue
    return out


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("agent", choices=AGENTS); s.add_argument("trigger")
    p = sub.add_parser("step"); p.add_argument("agent", choices=AGENTS); p.add_argument("run_id"); p.add_argument("progress", type=int); p.add_argument("step")
    e = sub.add_parser("event"); e.add_argument("agent", choices=AGENTS); e.add_argument("level", choices=["info", "ok", "warn", "error", "bug"]); e.add_argument("msg")
    e.add_argument("--run"); e.add_argument("--status", choices=["open", "fixed", "resolved"]); e.add_argument("--fix")
    n = sub.add_parser("end"); n.add_argument("agent", choices=AGENTS); n.add_argument("run_id"); n.add_argument("status", choices=["done", "warn", "failed"]); n.add_argument("summary"); n.add_argument("--processed", type=int)
    w = sub.add_parser("show"); w.add_argument("agent", nargs="?")
    a = ap.parse_args(ws.args())  # --client may stand anywhere (tools/ws.py reads it)
    if a.cmd == "start":
        rid = f"r-{a.agent}-{uuid.uuid4().hex[:8]}"
        write({"kind": "run", "id": rid, "agent": a.agent, "trigger": a.trigger, "started": now(), "status": "running", "progress": 0})
    elif a.cmd == "step":
        write({"kind": "run_update", "id": a.run_id, "agent": a.agent, "progress": max(0, min(100, a.progress)), "step": a.step, "ts": now()})
    elif a.cmd == "event":
        ev = {"kind": "event", "id": f"e-{a.agent}-{uuid.uuid4().hex[:8]}", "agent": a.agent, "ts": now(), "level": a.level, "msg": a.msg}
        if a.run: ev["run_id"] = a.run
        if a.level in ("bug", "error"): ev["status"] = a.status or "open"
        elif a.status: ev["status"] = a.status
        if a.fix: ev["fix"] = a.fix
        write(ev)
    elif a.cmd == "end":
        upd = {"kind": "run_update", "id": a.run_id, "agent": a.agent, "status": a.status, "summary": a.summary, "ended": now(), "progress": 100}
        if a.processed is not None: upd["processed"] = a.processed
        write(upd)
    else:
        runs, events = {}, []
        for o in read():
            if o["kind"] == "run": runs[o["id"]] = dict(o)
            elif o["kind"] == "run_update" and o["id"] in runs: runs[o["id"]].update({k: v for k, v in o.items() if k not in ("kind", "ts")})
            elif o["kind"] == "event": events.append(o)
        for r in sorted(runs.values(), key=lambda r: r["started"], reverse=True)[:15]:
            if not a.agent or r["agent"] == a.agent:
                print(f"{r['started']}  {r['agent']:16} {r['status']:8} {r.get('summary', r.get('step', ''))}")
        for e in events:
            if (not a.agent or e["agent"] == a.agent) and e["level"] in ("bug", "error") and e.get("status") == "open":
                print(f"OPEN {e['level']:5} {e['agent']:16} {e['msg']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
