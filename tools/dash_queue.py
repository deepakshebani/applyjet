"""Queue dashboard writes when ArtifactData is blocked (agents without a screen cannot approve database writes).

  python tools/dash_queue.py add <collection> <doc_id> '<json fields>' [--op update|set]
  python tools/dash_queue.py list            # pending writes (JSON lines)
  python tools/dash_queue.py done <n>        # drop the first n entries after they were written to the dashboard

--client <id>: the queue and the mirror of that client (clients/<id>/data/...); each entry then has the fields "client" and
"path", for example clients/nora/applications/acme-sdr: that is where it belongs in the dashboard database.

Pending writes live in data/dashboard_queue.jsonl. A Claude session that can write the dashboard
(the main app session or the scheduled Gmail scan) applies them with ArtifactData and then runs `done`.
Every write also mirrors applications into data/applications.json right away, so the tools stay current.
"""
import json, os, sys, time

import ws

Q = ws.path("data", "dashboard_queue.jsonl")
APPS = ws.path("data", "applications.json")


def load():
    if not os.path.exists(Q):
        return []
    return [json.loads(l) for l in open(Q, encoding="utf-8") if l.strip()]


def mirror(coll, doc_id, data, op):
    if coll != "applications":
        return
    try:
        with open(APPS, encoding="utf-8") as f:
            apps = json.load(f)
    except FileNotFoundError:
        apps = {}
    except (OSError, ValueError) as e:  # never begin a new list over one that cannot be read now
        return print(f"queued only: {APPS} cannot be read ({e})")
    if isinstance(apps, list):
        apps = {a.get("id") or f"{a.get('company')}-{a.get('role')}": a for a in apps}
    cur = apps.get(doc_id, {}) if op == "update" else {}
    cur.update(data)
    apps[doc_id] = cur
    tmp = f"{APPS}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(apps, f, indent=1, ensure_ascii=False)
    ws.replace(tmp, APPS)  # in one step: a reader or a crash never sees half a list


def main():
    a = ws.args()
    if not a or a[0] == "list":
        for e in load():
            print(json.dumps(e, ensure_ascii=False))
        return
    if a[0] == "add":
        coll, doc_id, data = a[1], a[2], json.loads(a[3])
        op = a[a.index("--op") + 1] if "--op" in a else "update"
        e = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "collection": coll, "doc_id": doc_id, "op": op, "data": data}
        if ws.client() != ws.ME:
            e.update(client=ws.client(), path=f"clients/{ws.client()}/{coll}/{doc_id}")
        os.makedirs(os.path.dirname(Q), exist_ok=True)
        with open(Q, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        mirror(coll, doc_id, data, op)
        print("queued", coll, doc_id)
        return
    if a[0] == "done":
        n = int(a[1]); rest = load()[n:]
        with open(Q, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in rest)
        print("remaining", len(rest))
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
