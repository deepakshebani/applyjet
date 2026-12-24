#!/usr/bin/env python3
"""connect.py: keep a CRM or another app up to date with your applications. It only looks until you say --send.

  python tools/connect.py                        what every app that is on would get (nothing is sent)
  python tools/connect.py --only hubspot         the same for one app, also when it is off or not set up yet
  python tools/connect.py --only hubspot --check is the key right, are the stages there? (changes nothing there)
  python tools/connect.py --only hubspot --limit 1 --send     the first test: one application
  python tools/connect.py --send                 send: new applications are made there, changed ones are updated
  python tools/connect.py --list                 the apps ApplyJet knows and what each needs
  The words list, check and send do the same as the options: python tools/connect.py check --only hubspot

  --since 2026-12-01   only applications that changed on or after this day
  --job <id>           only this application (also: --app)
  --again              also what has not changed, was deleted there, or may be there already
  --from file.json     applications from a dashboard export or backup (default: data/applications.json)
  --json               machine-readable

Where things are
  the apps          config/crm_presets.json: addresses, fields and stage names. Another app = another block there.
  what you set up   the dashboard: Customize > Connections (setting connections.list, tools/config.py)
  the key           only in the environment variable named there. It is never saved, printed or asked for.
  what was sent     data/settings/connect_state.json: the ids over there. Keep it: without it the next run makes doubles.
                    A cloud run starts with an empty folder, so save it in the dashboard too (settings/connect_state).
docs/connections.md has every place such as {company} and {stage_id}, how to add an app, and how to switch one on without the
dashboard. It sends one way: nothing is read back. For both ways use the API and its change feed (docs/database.md).
"""
import argparse, csv, datetime as dt, hashlib, io, json, os, re, sys, urllib.parse

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import config as C  # noqa: E402  first: it chooses the client's files
import netcall  # noqa: E402
from netcall import CallError, call  # noqa: E402

SENT = {"applied", "interview", "offer", "rejected"}  # the same groups as in the dashboard
OVER = {"rejected", "dropped", "closed", "skipped"}
PLACE = re.compile(r"\{([a-z_]+(?:\.[\w-]+)?(?:\|[a-z_]+(?:\.[\w-]+)?)*)(?::(\d+))?\}")
MAX_ROW = 3  # stop after this many failures one after the other


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def today():
    import run_schedule
    return run_schedule.today().isoformat()


def plain(s):
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def dig(data, path):
    """"data.0.id" -> the value there, or None."""
    for k in str(path).split("."):
        data = data.get(k) if isinstance(data, dict) else data[int(k)] if isinstance(data, list) and k.isdigit() and int(k) < len(data) else None
    return data


# ---------------------------------------------------------- applications --
RENAMED = {"job_link": "link", "applied_date": "date", "interview_at": "iv_when", "interview_format": "iv_format"}


def read_apps(raw):
    """{id: application} from data/applications.json, a dashboard export or backup, or a list of documents."""
    for k in ("data", "datasets", "applications"):
        if isinstance(raw, dict) and isinstance(raw.get(k), (dict, list)):
            raw = raw[k]
    rows = raw.items() if isinstance(raw, dict) else [(None, r) for r in raw] if isinstance(raw, list) else []
    out = {}
    for key, r in rows:
        if not isinstance(r, dict):
            continue
        body = r["data"] if isinstance(r.get("data"), dict) else r
        x = {RENAMED.get(k, k): v for k, v in body.items() if not k.startswith("custom.") and k not in ("stage_label", "status_name")}
        own = {k[7:]: v for k, v in body.items() if k.startswith("custom.") and v not in (None, "")}
        if own:
            x["custom"] = {**(x.get("custom") or {}), **own}
        if not x.get("status") and x.get("stage"):
            x["status"] = str(x["stage"]).lower()
        aid = str(key or r.get("id") or body.get("id") or "").split("/")[-1]
        if aid and x.get("company"):
            out[aid] = x
    return out


def day(v):
    m = re.match(r"\d{4}-\d{2}-\d{2}", str(v or ""))
    return m.group() if m else ""


def last_change(x):
    return max(day(x.get(k)) for k in ("updated", "date", "email_date", "followed_up_at", "created"))


def follow_up(x):
    """The day to follow up: the saved one, else the usual number of days after applying (as in the dashboard)."""
    if x.get("follow_up"):
        return day(x["follow_up"])
    if x.get("status") == "applied" and day(x.get("date")) and not x.get("followed_up") and x.get("email_tone") not in ("positive", "negative"):
        return (dt.date.fromisoformat(day(x["date"])) + dt.timedelta(days=C.follow_days())).isoformat()
    return ""


def about(x):
    """What is known, as a few lines: for the description of a deal."""
    who = ", ".join(str(x[k]) for k in ("contact_name", "contact_email") if x.get(k))
    rows = [("Job ad: ", x.get("link")), ("Applied on ", day(x.get("date"))), ("Follow up on ", follow_up(x)), ("Place: ", x.get("location")),
            ("Found on: ", x.get("source")), ("Fit: ", x.get("fit")), ("Contact: ", who), ("Last email: ", x.get("email_summary")), ("Notes: ", x.get("notes"))]
    return "\n".join(f"{l}{v}" for l, v in rows if v not in (None, ""))


# -------------------------------------------------------------------- one app --
class Problem(Exception):
    """This app cannot go on. The text says why."""


class App:
    """One connection: the preset with what the person set up on top."""

    def __init__(self, preset, saved=None):
        saved = saved or {}
        self.preset, self.saved, self.api = preset, saved, preset.get("api") or {}
        self.id, self.name = saved.get("id") or preset["id"], saved.get("l") or preset["name"]
        self.on, self.key_env = bool(saved.get("on")), saved.get("key_env", preset.get("key_env")) or ""
        opts = saved.get("opts") if isinstance(saved.get("opts"), dict) else {}
        self.opts = {**{n["k"]: n.get("d") or "" for n in preset.get("needs") or []}, **{k: v for k, v in opts.items() if v is not None}}
        self.found, self.token, self.ready = {}, {}, False

    # ---- what the person filled in
    def opt(self, k):
        v = str(self.opts.get(k) or "").strip()
        return "" if v.lower() == "none" else v

    def missing(self):
        return [n["l"] for n in self.preset.get("needs") or [] if not str(self.opts.get(n["k"]) or "").strip()]

    def variables(self):
        """Names of the environment variables it reads."""
        return [v for v in [self.key_env, *(self.opt(n["k"]) for n in self.preset.get("needs") or [] if n["k"].endswith("_env"))] if v]

    def key(self, name=None):
        return os.environ.get(name or self.key_env or "", "").strip()

    def secrets(self):
        return [s for s in [*map(self.key, self.variables()), str(self.token.get(self.api.get("token", {}).get("value")) or ""), *self.address()] if s]

    def address(self):
        """A webhook address is as good as a key, so it is never printed either: not whole, and none of its parts that nobody can guess."""
        url = self.opt("url") if self.preset.get("kind") == "webhook" else ""
        try:
            u = urllib.parse.urlsplit(url)
        except ValueError:
            return [url]
        path = u.path.strip("/")
        parts = [*path.split("/"), *(v for _, v in urllib.parse.parse_qsl(u.query))]
        return [url, url.partition("//")[2].partition("/")[2], u.query, path if "/" in path else "", *(p for p in parts if len(p) > 7), *(urllib.parse.unquote(p) for p in parts if len(p) > 7)]

    def pick(self, k, live):
        """A part of a pasted link: the board number, the id of a table."""
        need, rx = self.api["pick"][k]
        if not live and not self.opt(need):
            return "(from the link)"
        m = re.search(rx, self.opt(need))
        if not m:
            label = next((n["l"] for n in self.preset["needs"] if n["k"] == need), need)
            raise Problem(f"'{label}' is not the right link. Open it in {self.preset['name']} and copy the address from the address bar.")
        return int(m.group(1)) if re.fullmatch(r"\d{1,15}", m.group(1)) else m.group(1)

    # ---- stages
    def stage_key(self, x):
        c = C.column_of(x)
        return c["k"] if c.get("base") else x.get("status") or "shortlisted"

    def stage_names(self, k):
        """(what the person typed for this stage, the preset's name, our own name). An own stage follows its main stage."""
        cols = {c["k"]: c for c in C.columns()}
        base = (cols.get(k) or {}).get("base")
        name = lambda src, key: str((src.get("stages") or {}).get(key) or "").strip()  # noqa: E731
        return (name(self.saved, k) or (name(self.saved, base) if base and not name(self.preset, k) else ""),
                name(self.preset, k) or (name(self.preset, base) if base else ""), (cols.get(k) or {}).get("l") or k.capitalize())

    def stage_name(self, k):
        """The name over there, as the dashboard shows it."""
        return next(n for n in self.stage_names(k) if n)

    def stage_id(self, k):
        """The id of the stage over there. A stage with the same name as here is the best match, unless a name was typed."""
        rows, (typed, usual, ours) = self.found.get("stage"), self.stage_names(k)
        if rows is None:
            return self.stage_name(k)
        for name in [typed] if typed else [ours, usual]:
            hit = next((r for r in rows if str(r["id"]) == name), None) or next((r for r in rows if name and plain(r["name"]) == plain(name)), None)
            if hit:
                return hit["id"]
        raise CallError("stage", f"{self.name} has no stage '{typed or usual or ours}'. It has: {', '.join(str(r['name']) for r in rows) or 'none'}. "
                                 f"Change the name in the dashboard: Customize > Connections > {self.name} > Stage names.")

    # ---- filling in the templates
    def values(self, aid, x, live, remote_id=None):
        """A function that gives the value of a place. live=False: only looking, so nothing was fetched yet."""
        key, me = self.stage_key(x), C.client()
        title = f"{x.get('company') or ''} - {x.get('role') or ''}".strip(" -")
        v = {"company": x.get("company"), "role": x.get("role"), "title": title if me == "me" else f"{title} ({C.pretty_name(C.cfg('profile').get('name') or me)})",
             "stage": self.stage_name(key), "status": x.get("status"), "outcome": "lost" if x.get("status") in OVER else "open",
             "date": day(x.get("date")), "follow_up": follow_up(x), "today": today(), "link": x.get("link"), "location": x.get("location"),
             "source": x.get("source"), "fit": x.get("fit"), "contact_name": x.get("contact_name"), "contact_email": x.get("contact_email"),
             "notes": x.get("notes"), "about": about(x), "id": aid, "remote_id": remote_id, "client": me, "custom": x.get("custom")}

        def look(name):
            if name == "stage_id":
                return self.stage_id(key) if live else v["stage"]
            if name in ("columns", "columns_json"):
                cols = self.columns(look, live)
                return cols if name == "columns" or not live else json.dumps(cols, ensure_ascii=False) if cols else None
            part, _, k = name.partition(".")
            if part == "custom" and k:
                return (x.get("custom") or {}).get(k)
            return v[name] if name in v else self.setting(part, k, live)
        return look

    def setting(self, part, k, live):
        """The places that do not belong to an application."""
        if part == "opt":
            return self.opt(k)
        if part == "pick":
            return self.pick(k, live)
        if part == "key":
            return self.key() if live else ""
        if part == "env":
            return self.key(self.opt(k)) if live else ""
        if part == "token":
            return self.token.get(k or self.api["token"]["value"]) if live else "..."
        if part == "find":
            return self.found.get(k) if live else "(looked up when it sends)"
        raise Problem(f"config/crm_presets.json, {self.preset['id']}: there is no place '{{{part}{'.' + k if k else ''}}}'.")

    def columns(self, look, live):
        """The file's columns as fields of the app. When the app can tell its columns, in the form that each of them wants."""
        mine = [(c["h"], fill(c["v"], look)) for c in self.preset["file"]["columns"]]
        there = self.found.get("columns") if live else None
        if there is None:
            return {h: v for h, v in mine if v not in (None, "")}
        shapes, out = self.api.get("shapes") or {}, {}
        for col in there:
            v = next((v for h, v in mine if plain(h) == plain(col["name"])), None) or (mine[0][1] if col["type"] == "title" else None)
            if v in (None, "") or col["type"] not in shapes:
                continue
            number = v if isinstance(v, (int, float)) else float(v) if re.fullmatch(r"-?\d+(\.\d+)?", str(v)) else None
            got = {"value": str(v), "label": " ".join(str(v).replace(",", " ").split())[:100], "number": number}
            shaped = fill(shapes[col["type"]], got.get)
            if shaped is not None:
                out[str(col["id"])] = shaped
        return out

    def rows_file(self, apps):
        """(headers, rows) of the import file: the same as the button Save the file in the dashboard."""
        cols = self.preset["file"]["columns"]
        rows = []
        for aid, x in apps:
            look = self.values(aid, x, False)
            rows.append(["" if v is None else v for v in (fill(c["v"], look) for c in cols)])
        return [c["h"] for c in cols], rows

    # ---- calls
    def ask(self, step, look, again=True, remote=True):
        base = "" if step.get("url") else str(fill(self.api["base"], lambda n: look(n)) or "")
        url = base + fill_path(step.get("path") or "", look) if not step.get("url") else str(fill(step["url"], look))
        heads = {} if step.get("url") else {k: v for k, v in (fill(self.api.get("headers") or {}, look) or {}).items()}
        form = fill(step["form"], look) if step.get("form") else None
        data = call(step.get("method") or "POST", url, heads, fill(step["body"], look) if step.get("body") else None, form,
                    secrets=self.secrets(), again=again, wait=lambda s, why: print(f"  {why}, waiting {s:.0f} s", file=sys.stderr))
        bad = self.api.get("wrong")
        if bad and not step.get("url"):  # some services say "error" inside a good answer
            got = dig(data, bad["at"])
            if got and ("is" not in bad or got == bad["is"]):
                said = netcall.clean(netcall.reason(data) or got, self.secrets())[:400]
                raise CallError("busy" if re.search(r"complexity|rate limit|too many", said, re.I) else "refused", f"{self.name} said no: {said}")
        return data

    def prepare(self):
        """Sign in and fetch what the templates need. Every call here only reads."""
        if self.ready:
            return
        for var in self.variables():
            if not self.key(var):
                raise Problem(f"the environment variable {var} is not set. " + (f"Where the key comes from: {self.api['key_how']}" if self.api.get("key_how") else ""))
        look = lambda name: self.setting(*(name.split(".", 1) + [""])[:2], True)
        t = self.api.get("token")
        if t:
            self.token = self.ask({"url": t["url"], "form": t["form"]}, look)
            if not isinstance(self.token, dict) or not self.token.get(t["value"]):
                said = netcall.clean(netcall.reason(self.token), self.secrets())
                self.token = {}
                raise Problem(f"signing in did not work{': ' + said if said else ''}. Check the key, the other variables and the address.")
        for name, step in (self.api.get("find") or {}).items():
            data = self.ask(step, look)
            if step.get("value"):
                self.found[name] = dig(data, step["value"])
                if self.found[name] in (None, ""):
                    raise Problem(f"{self.name} did not say what we asked for ({name}). Check the link and what the key may see.")
                continue
            rows = dig(data, step["list"])
            rows = [{**v, "name": v.get("name", k)} if isinstance(v, dict) else {} for k, v in rows.items()] if isinstance(rows, dict) else rows
            if not isinstance(rows, list):
                raise Problem(f"{self.name} did not send its {name} list. Check the link and what the key may see.")
            self.found[name] = [{"id": dig(r, step["id"]), "name": dig(r, step["name"]), "type": dig(r, step["type"]) if step.get("type") else None} for r in rows]
        self.ready = True


def fill(t, look):
    """A template with its places filled in. A text that is only one place keeps the type of the value, and whatever came
    out empty is left out: an empty field here never wipes one over there."""
    if isinstance(t, dict):
        out = {k: v for k, v in ((k, fill(v, look)) for k, v in t.items()) if v is not None}
        return out if out or not t else None
    if isinstance(t, list):
        out = [v for v in (fill(v, look) for v in t) if v is not None]
        return out if out or not t else None
    if not isinstance(t, str):
        return t
    places = list(PLACE.finditer(t))
    if not places:
        return t

    def value(m):
        v = next((v for v in map(look, m.group(1).split("|")) if v not in (None, "", {}, [])), None)
        n = int(m.group(2) or 0)
        return v if not n or v is None or len(str(v)) <= n else str(v)[:max(1, n - 3)].rstrip() + "..."
    got = [value(m) for m in places]
    if all(v is None for v in got):
        return None
    if places[0].group() == t:
        return got[0]
    out = PLACE.sub(lambda m, it=iter(got): (lambda v: "" if v is None else str(v))(next(it)), t)
    return (re.sub(r"^\s*-\s+|\s+-\s*$", "", out) if "} - {" in t else out).strip()


def fill_path(t, look):
    """The same for the end of an address: a value never adds a / or a ? to it."""
    return PLACE.sub(lambda m: urllib.parse.quote(str(look(m.group(1)) if look(m.group(1)) is not None else ""), safe=""), t)


# ------------------------------------------------------------------ what was sent --
def state_path():
    """One file for each person we work for."""
    own = os.environ.get("APPLYJET_CONNECT_STATE") if C.client() == "me" else None
    return own or C.home("data", "settings", "connect_state.json")


def load_state():
    p = state_path()
    s = C.read_json(p, "list of what was sent") if os.path.exists(p) else {}
    return s if isinstance(s, dict) else {}


def merge_state(here, there):
    """Two copies become one: for every application the newer entry."""
    out = json.loads(json.dumps(here))
    for conn, apps in (there or {}).items():
        for aid, e in apps.items() if isinstance(apps, dict) else ():
            if isinstance(e, dict) and str(e.get("at") or "") > str(((out.get(conn) or {}).get(aid) or {}).get("at") or ""):
                out.setdefault(conn, {})[aid] = e
    return out


def keep_state(doc):
    """Take over the copy in the dashboard (settings/connect_state): run_schedule.save_local calls this."""
    C.write_json(state_path(), merge_state(load_state(), doc))


# ------------------------------------------------------------------ the work --
def plan(app, apps, state, again=False):
    """[(what, id, application, sum)] with what = new, changed, same, gone (deleted there) or unsure (may be there)."""
    out, mine = [], state.get(app.id) or {}
    for aid, x in apps:
        see = app.values(aid, x, False, "...")
        look = lambda name: "..." if name == "today" else see(name)  # noqa: E731  a new day alone is not a change
        shape = {k: fill((app.api.get(k) or {}).get("body"), look) for k in ("create", "update")}
        sum_ = hashlib.sha1(json.dumps(shape["update"] or shape["create"], sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
        e = mine.get(aid)
        what = "new" if not e else "gone" if e.get("gone") else "unsure" if e.get("unsure") else "changed" if e.get("sum") != sum_ else "same"
        if again and what != "new":
            what = "new" if what in ("gone", "unsure") else "changed"
        if what == "changed" and not app.api.get("update"):
            what = "same"
        out.append((what, aid, x, sum_))
    return out


def send(app, todo, state):
    """Returns one result for each application: {"app", "what", "ok", "id" or "error"}. The ids are kept after every one."""
    app.prepare()
    mine, done, bad, gone, good = state.setdefault(app.id, {}), [], [], [], 0
    for n, (what, aid, x, sum_) in enumerate(todo):
        if n and app.api.get("pause"):
            netcall.sleep(app.api["pause"])
        old, r = mine.get(aid) or {}, {"app": aid, "what": what, "ok": False}
        step = app.api["create" if what == "new" else "update"]
        try:
            data = app.ask(step, app.values(aid, x, True, old.get("id")), again=what != "new")
            rid = dig(data, step["id"]) if what == "new" and step.get("id") else old.get("id")
            if what == "new" and step.get("id") and rid in (None, ""):
                raise CallError("lost", f"{app.name} sent no id back.")
            mine[aid] = {**({"id": rid} if rid not in (None, "") else {}), "sum": sum_, "at": now()}
            r.update(ok=True, id=rid)
            good, bad = good + 1, []
        except CallError as e:
            r["error"], r["kind"] = str(e), e.kind
            if e.kind == "lost" and what == "new":
                mine[aid] = {"unsure": True, "at": now()}
                r["error"] += f" It may be in {app.name} already: look there. If it is not, run this again with --job {aid} --again."
            if e.kind == "missing" and what == "changed":
                gone.append(aid)
            bad.append(e.kind)
        done.append(r)
        C.write_json(state_path(), state)
        single = ("stage", "missing") if app.api.get("find") else ("stage",)  # these say something about one application only
        if bad and (bad[-1] in ("key", "address", "unreachable", "busy") or len(bad) >= MAX_ROW and bad[-1] not in single):
            r["stopped"] = True
            break
    if good or app.api.get("find"):  # the place itself is right, so these really were deleted there
        for aid in gone:
            mine[aid] = {"gone": True, "at": now()}
            next(r for r in done if r["app"] == aid)["error"] = f"It was deleted in {app.name}, so it is left out from now on. To make it again: --job {aid} --again."
        C.write_json(state_path(), state)
    return done


def choose(only=None):
    """The connections to work with: the ones that are on, or the ones that are named."""
    known, mine = {p["id"]: p for p in C.presets()}, C.connections()
    if not only:
        return [App(known[c.get("preset") or c["id"]], c) for c in mine if c.get("on") and (c.get("preset") or c["id"]) in known]
    out = []
    for name in [n.strip() for n in only.split(",") if n.strip()]:
        c = next((c for c in mine if c["id"] == name), None) or next((c for c in mine if c.get("preset") == name and name != "webhook"), None)
        p = known.get((c.get("preset") or c["id"]) if c else name)
        if not p:
            raise C.ConfigError(f"There is no app '{name}'. " + (f"Set up: {', '.join(c['id'] for c in mine)}. " if mine else "") + f"Known: {', '.join(known)}.")
        out.append(App(p, c))
    return out


def pick_apps(d, app=None, since=None, aid=None):
    """The applications for one app, newest change first."""
    if aid and aid not in d:
        raise C.ConfigError(f"There is no application '{aid}'.")
    which = app.opt("which") if app else ""
    ok = {"sent": lambda x: x.get("status") in SENT, "open": lambda x: x.get("status") not in OVER}.get(which, lambda x: True)
    rows = [(k, x) for k, x in d.items() if (k == aid if aid else ok(x) and (not since or last_change(x) >= since))]
    return sorted(rows, key=lambda r: (last_change(r[1]), r[0]), reverse=True)


def cell(v):
    """As in the dashboard's files: a text that a spreadsheet would run as a formula gets a ' in front."""
    s = str(v)
    return v if isinstance(v, (int, float)) else "'" + s if re.match(r"[=@\t\r]", s) or (s[:1] in "+-" and s and not re.fullmatch(r"[+-]?[\d\s().-]+", s)) else s


def import_file(name, rows, path):
    """Write the file that this app can import (tools/export_crm.py --for). Returns the number of applications."""
    head, lines = choose(name)[0].rows_file(rows)
    text = io.StringIO()
    csv.writer(text, lineterminator="\r\n").writerows([head, *[[cell(v) for v in line] for line in lines]])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(text.getvalue())
    return len(lines)


# ------------------------------------------------------------------- command --
WORDS = {"new": "new", "changed": "changed", "same": "as before", "gone": "deleted there", "unsure": "maybe there already"}


def title(x):
    return f"{x.get('company') or '?'} - {x.get('role') or '?'}"


def show_plan(app, rows, limit):
    todo = [r for r in rows if r[0] in ("new", "changed")]
    count = ", ".join(f"{sum(1 for r in rows if r[0] == w)} {WORDS[w]}" for w in WORDS if any(r[0] == w for r in rows)) or "no applications"
    out = [f"{app.name}: {count}. Nothing was sent."]
    miss = app.missing()
    if miss:
        out.append(f"  First fill in (Customize > Connections > {app.name}): {', '.join(miss)}")
    out += [f"  {C.key_state(v)}" for v in app.variables()] or (["  no key needed"] if app.preset.get("kind") == "webhook" else [])
    out += [f"  {WORDS[w]:<8} {title(x)[:58]:<58}  {app.stage_name(app.stage_key(x))}" for w, _, x, _ in todo[:min(limit or 12, 12)]]
    if len(todo) > min(limit or 12, 12):
        out.append(f"  and {len(todo) - min(limit or 12, 12)} more (--json shows all)")
    if todo and not miss:
        what, aid, x, _ = todo[0]
        try:
            step = app.api["create" if what == "new" else "update"]
            look = app.values(aid, x, False, "(its id there)")
            body = fill(step["body"], look)
            out += [f"  The first one, as it would go to {netcall.host(str(fill(app.api['base'], look))) or 'the address you get when it signs in'}:"]
            out += ["    " + l for l in json.dumps(body.get("variables", body) if "query" in body else body, ensure_ascii=False, indent=1).split("\n")]
            out.append(f"  To send: python tools/connect.py --only {app.id} --send{C.flag()}     (one as a test: add --limit 1)")
        except Problem as e:
            out.append(f"  {e}")
    return out


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=("list", "check", "send"), help="the same as --list, --check, --send")
    ap.add_argument("--send", action="store_true", help="really send")
    ap.add_argument("--check", action="store_true", help="test the key and the stage names, change nothing")
    ap.add_argument("--list", action="store_true", help="the apps ApplyJet knows")
    ap.add_argument("--only", metavar="APP", help="this app (or a,b), also when it is off")
    ap.add_argument("--since", metavar="YYYY-MM-DD", help="changed on or after this day")
    ap.add_argument("--job", "--app", dest="app", metavar="ID", help="only this application")
    ap.add_argument("--limit", type=int, default=0, metavar="N", help="at most N for each app")
    ap.add_argument("--again", action="store_true", help="also what has not changed or was deleted there")
    ap.add_argument("--from", dest="source", metavar="FILE", help="a dashboard export or backup")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = C.add_client(ap).parse_args(argv)
    if a.what:
        setattr(a, a.what, True)
    say = (lambda *t: None) if a.json else print
    if a.since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.since):
        raise C.ConfigError("--since needs a day such as 2026-12-01.")
    if a.list:
        rows = [{"id": p["id"], "name": p["name"], "note": p.get("note", ""), "needs": [n["l"] for n in p.get("needs") or []], "key_env": App(p).variables(),
                 "key_how": p["api"].get("key_how", ""), "docs": p.get("docs", "")} for p in C.presets()]
        for r in rows:
            say(f"{r['id']:<11}{r['name']}: {r['note']}\n           Fill in: {', '.join(r['needs'])}. Key: {', '.join(r['key_env']) or 'only if it asks for one'}\n           {r['key_how']}".rstrip())
        if a.json:
            print(json.dumps({"ok": True, "apps": rows}, ensure_ascii=False, indent=1))
        return 0

    apps = choose(a.only)
    if not apps:
        say("No app is on. Set one up in the dashboard (Customize > Connections), or look at one: python tools/connect.py --only hubspot\n"
            "Without the dashboard: python tools/config.py set connections.list '[{\"id\":\"hubspot\",\"preset\":\"hubspot\",\"on\":true}]'\n"
            f"Known apps: {', '.join(p['id'] for p in C.presets())}")
        if a.json:
            print(json.dumps({"ok": True, "connections": []}))
        return 0
    if a.source:
        d = read_apps(C.read_json(C.find(a.source), "applications file"))
        if not d:
            raise C.ConfigError(f"There are no applications in {a.source}.")
    else:
        import tracker
        d = read_apps(tracker.load())
    state, report, failed = load_state(), [], False
    for app in apps:
        r = {"id": app.id, "name": app.name, "on": app.on}
        report.append(r)
        try:
            if not app.api.get("create"):
                raise Problem("it can only get a file: python tools/applyjet.py export --for " + app.id)
            rows = plan(app, pick_apps(d, app, a.since, a.app), state, a.again)
            r["count"] = {w: sum(1 for x in rows if x[0] == w) for w in WORDS}
            todo = [x for x in rows if x[0] in ("new", "changed")]
            todo = todo[:a.limit] if a.limit > 0 else todo
            if a.send or a.check:
                miss = app.missing()
                if miss:
                    raise Problem(f"first fill in {', '.join(miss)} (Customize > Connections > {app.name}).")
            if a.check:
                app.prepare()
                r["stages"] = check_stages(app)
                wrong = [s for s in r["stages"] if not s["ok"]]
                failed |= bool(wrong)
                looked = app.api.get("find") or app.api.get("token")
                say(f"{app.name}: " + ("the key works. " if looked else "nothing can be tested without sending. Try one: --limit 1 --send. ") + ("" if not wrong else "Stage names that are not there:"))
                for s in wrong:
                    say("  " + s["error"])
                if app.found.get("columns") is not None:
                    r["left_out"] = lost_columns(app)
                    if r["left_out"]:
                        say(f"  Not there, so left out: {', '.join(r['left_out'])}. Make columns with these names if you want them.")
            elif a.send:
                res = send(app, todo, state)
                r.update(sent=sum(x["ok"] for x in res), failed=sum(not x["ok"] for x in res), items=res)
                failed |= r["failed"] > 0
                say(f"{app.name}: {r['sent']} sent" + (f", {r['failed']} not" if r["failed"] else "") + f", {r['count']['same']} as before"
                    + (f", {len(todo) - len(res)} left for the next run" if len(todo) > len(res) else ""))
                told = set()
                for x in res:
                    if not x["ok"] and x["error"] not in told:
                        told.add(x["error"])
                        n = sum(1 for y in res if y.get("error") == x["error"])
                        say(f"  {x['app']}{f' and {n - 1} more' if n > 1 else ''}: {x['error']}")
                if res and res[-1].get("stopped"):
                    say("  Stopped there. The same command goes on where it stopped.")
            else:
                r["items"] = [{"app": k, "what": w, "title": title(x), "stage": app.stage_name(app.stage_key(x)),
                               "body": fill(app.api["create" if w == "new" else "update"]["body"], app.values(k, x, False, (state.get(app.id, {}).get(k) or {}).get("id")))} for w, k, x, _ in todo] if a.json and not app.missing() else []
                say("\n".join(show_plan(app, rows, a.limit)))
        except (Problem, CallError) as e:
            r["error"], failed = str(e), True
            say(f"{app.name}: {e}")
    if a.send:
        say(f"What was sent is kept in {C.rel(state_path())}. In a cloud run save it in the dashboard too: collection settings, document connect_state.")
    if a.json:
        print(json.dumps({"ok": not failed, "sent": bool(a.send), "state": C.rel(state_path()), "connections": report}, ensure_ascii=False, indent=1))
    return 1 if failed else 0


def check_stages(app):
    """Every stage of the board with its name over there: is it known?"""
    out = []
    for k in dict.fromkeys([c["k"] for c in C.columns()] + ["dropped", "skipped"]):
        name, r = app.stage_name(k), {}
        try:
            sid = app.stage_id(k)
            name = next((x["name"] for x in app.found.get("stage") or [] if x["id"] == sid), name)
            r["ok"] = True
        except CallError as e:
            r.update(ok=False, error=str(e))
        out.append({"stage": k, "name": name, **r})
    return out


def lost_columns(app):
    """Columns of ours that the app has not got."""
    there = {plain(c["name"]) for c in app.found["columns"]}
    return [c["h"] for i, c in enumerate(app.preset["file"]["columns"]) if i and plain(c["h"]) not in there]


if __name__ == "__main__":
    sys.exit(main())
