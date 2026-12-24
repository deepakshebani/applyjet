"""profile.py: load the candidate profile that every ApplyJet tool and prompt reads.

Everything candidate-specific lives in one folder (default `profile/` in the repo root):
  candidate.json      name, file prefix, contact line, targets, work-rights rules, form answers
  facts.md            the only source of facts for resumes, letters and forms
  projects_certs.md   verified projects, project line library, certifications

Whose profile: the owner's by default, a client's with `--client <id>` or APPLYJET_CLIENT (tools/ws.py; then the
folder is clients/<id>/profile, and a missing or broken file is an error, never the owner's data). The owner can keep
the folder somewhere else with APPLYJET_PROFILE (an absolute path or a path relative to the repo root).

Library use:
  import profile as P            (from a script in tools/)
  P.load()                       dict from candidate.json, missing keys filled from DEFAULTS
  P.require()                    same, but raises P.ProfileError if candidate.json is missing,
                                 broken or has no name/contact (builders call this, no fallback)
  P.display_name()               "NORA BYRNE"  (name in capitals, as printed on the resume)
  P.contact_line()               "Dublin, Ireland  |  +353 ...  |  example.com"
  P.file_prefix()                "Nora-Byrne"  -> resumes/<prefix>-<Code>.docx
  P.author()                     docx author / last-modified-by
  P.path("facts.md")             full path of a file in the profile folder
  P.form_answers()               standard answers for forms: those from the dashboard first, then candidate.json
  P.company_code("MintHaven")     "MH"  (file name code rule, resume_prompt.md section 15)

CLI:
  python tools/profile.py [--client <id>]
                                   print where the profile is and the main values
  python tools/profile.py --check  exit 1 if files are missing, template placeholders remain, or candidate.json
                                   leaves out name, contact, author or file_prefix
  python tools/profile.py --code "XYZ Bakery" [--json]
                                   the company code and md name the resume files use (section 15 rule)
  python tools/profile.py --dashboard
                                   JSON for the dashboard doc settings/profile (fact sheet, house rules)
"""
import contextlib
import copy
import functools
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))
import world  # noqa: E402
import ws  # noqa: E402

# Used when candidate.json is missing or leaves a key out. No candidate identity here: name, author, file
# prefix and contact come only from candidate.json (author and file prefix fall back to the name), so a
# profile that leaves them out can never print one person's details on someone else's files.
DEFAULTS = {
    "contact": [],
    "contact_separator": "  |  ",
}
REQUIRED_KEYS = ("name", "contact", "author", "file_prefix")  # --check wants all four set in candidate.json

_cache = {}


def typed():
    """What was typed about a client in the dashboard (Customize, Your profile), {} for the owner: his has tools/config.py."""
    said = {} if ws.client() == ws.ME else ws.read_json(ws.path("data", "settings", "config.json"), {})
    said = said.get("profile") if isinstance(said, dict) else None
    return said if isinstance(said, dict) else {}


def _filled(raw):
    """A client's candidate.json. Where the name or a contact detail is empty or still the template's text, what is known counts: their
    record first, then what was typed in the dashboard."""
    empty = lambda v: not str(v or "").strip() or "<" in str(v)
    line = [dict(x) for x in raw.get("contact") or [] if isinstance(x, dict)]
    if ws.client() == ws.ME or not (any(empty(raw.get(k)) for k in REQUIRED_KEYS) or not line or any(empty(x.get("value")) for x in line)):
        return raw
    r, known = ws.record(), {x.get("field"): x.get("value") for x in typed().get("contact") or [] if isinstance(x, dict) and x.get("value")}
    known.update({k: r[k] for k in ("city", "phone", "email") if r.get(k)})
    for x in line:
        x["value"] = known.get(x.get("field"), x.get("value")) if empty(x.get("value")) else x["value"]
    have = [x.get("field") for x in line]
    line += [{"field": k, "value": known[k]} for k in ("city", "phone", "email", "linkedin", "website") if known.get(k) and k not in have]
    name = r["name"] if empty(raw.get("name")) else raw["name"]
    return {**raw, "name": name, "contact": line, "author": name if empty(raw.get("author")) else raw["author"],
            "file_prefix": ws.file_prefix(name) if empty(raw.get("file_prefix")) else raw["file_prefix"]}


def dashboard_rows(col):
    """The documents of one of the person's lists in the database, where tools/db.py pull puts what was changed in the dashboard."""
    if not ws.db_path():
        return []
    import db
    try:
        with db.Store(ws.db_path()) as s:
            return sorted(s.list(ws.client(), col), key=lambda x: x.get("order") if isinstance(x.get("order"), (int, float)) else 9999)
    except db.DbError as e:
        if e.code == "not_found":                 # the example client, or one who has only a folder so far: nothing was typed in the dashboard
            return []
        raise ws.WsError(str(e))


def form_answers(mine=None):
    """{question: answer} for forms: the answers from the dashboard come first, then those of candidate.json (mine) that it has not got."""
    said = {x["q"]: x["a"] for x in dashboard_rows("answers") if x.get("q") and str(x.get("a") or "").strip()}
    mine = load().get("form_answers") if mine is None else mine
    return {**said, **{q: a for q, a in (mine if isinstance(mine, dict) else {}).items() if q not in said}}


def for_forms(raw):
    """A candidate.json as tools/apply_form.py needs it: with what was typed in the dashboard. Nothing from the built-in defaults."""
    return {**_filled(raw), "form_answers": form_answers(raw.get("form_answers") or {})}


def profile_dir():
    """The profile folder of the person we work for. The owner: APPLYJET_PROFILE (absolute or repo-relative) or <repo>/profile."""
    return ws.path("profile")


def path(name):
    return os.path.join(profile_dir(), name)


def load():
    """candidate.json merged over DEFAULTS. A broken or missing file falls back to DEFAULTS; for a client it is an error."""
    p = path("candidate.json")
    if p in _cache:
        return _cache[p]
    if ws.client() != ws.ME and not isinstance(ws.read_json(p), dict):
        raise ws.WsError(f"{ws.client()} has no profile yet. Fill in {p} (profile.template/candidate.json shows the shape).")
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(p, encoding="utf-8") as f:
            raw = _filled(json.load(f))
        for k, v in raw.items():
            if v not in (None, "", []):
                data[k] = v
    except FileNotFoundError:
        pass
    except (ValueError, OSError) as e:
        print(f"profile.py: cannot read {p} ({e}); using built-in defaults", file=sys.stderr)
    _cache[p] = data
    return data


class ProfileError(RuntimeError):
    """The candidate profile cannot identify the candidate (see require())."""


def require():
    """For tools that print the candidate's identity (resume and letter builders, docx metadata).

    Unlike load(), this never falls back to DEFAULTS: candidate.json must exist, parse, and set
    "name" and a non-empty "contact" list itself, so a missing or broken profile can never print
    somebody else's name and contact details on a resume. Returns load()."""
    p = path("candidate.json")
    try:
        with open(p, encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        raise ProfileError(f"no candidate profile at {p} (copy profile.template/ and fill it in, "
                           f"or set {'APPLYJET_PROFILE' if ws.client() == ws.ME else '--client to another client'})")
    except (ValueError, OSError) as e:
        raise ProfileError(f"cannot read {p} ({e})")
    if not isinstance(raw, dict):
        raise ProfileError(f"{p} is not a JSON object")
    raw = _filled(raw)
    missing = [k for k in ("name", "contact") if not raw.get(k)]
    if missing:
        raise ProfileError(f"{p} does not set {', '.join(missing)}")
    left = [v for v in (str(raw["name"]), *contact_items()) if "<" in v]
    if left:
        raise ProfileError(f"{p} still has template text in the name or contact line: {', '.join(left)}")
    return load()


def name():
    return load().get("name") or ""


def display_name():
    return name().upper()


def author():
    return load().get("author") or name()


def never_names():
    """Employer names the resume must never show (candidate.json employer_naming[].never), e.g. an old trading name."""
    out = []
    for e in load().get("employer_naming") or []:
        if isinstance(e, dict) and e.get("never"):
            out += [e["never"]] if isinstance(e["never"], str) else list(e["never"])
    return [n for n in out if n and n.strip()]


def file_prefix():
    pre = load().get("file_prefix") or name() or "Candidate"
    return re.sub(r"[\s_]+", "-", pre.strip()).strip("-")


def contact_items():
    """Contact values in print order (such as city, phone, email, linkedin, website)."""
    out = []
    for item in load().get("contact") or []:
        v = item.get("value", "") if isinstance(item, dict) else str(item)
        if v.strip():
            out.append(v.strip())
    return out


def contact_line(sep=None):
    return (sep if sep is not None else load().get("contact_separator", "  |  ")).join(contact_items())


def company_code(company):
    """Short company code in capitals (resume_prompt.md section 15).
    CamelCase initials, with an all-capitals chunk kept whole (NutTV -> NTV),
    or the first 3 letters of a one-word name (Tilia -> TIL, XYZ -> XYZ).
    A name that starts with an all-capitals brand keeps it (XYZ Bakery -> XYZ, IBM Ireland -> IBM);
    legal suffixes (Ltd, Limited, Inc, plc, LLC, GmbH, Group) and a bracket part are ignored."""
    s = re.sub(r"\(.*?\)", " ", company or "")
    s = re.sub(r"[^A-Za-z0-9]+", " ", s).strip()
    words = [w for w in s.split() if w.lower() not in ("ltd", "limited", "inc", "plc", "llc", "gmbh", "group")] or s.split()
    if not words:
        return "X"
    if len(words) > 1:
        if re.fullmatch(r"[A-Z][A-Z0-9]{1,5}", words[0]):
            return words[0]
        return "".join(w[0] for w in words).upper()
    w = words[0]
    chunks = re.findall(r"[A-Z]{2,}(?![a-z])|[A-Z]?[a-z0-9]+|[A-Z]", w)
    if len(chunks) > 1 and re.fullmatch(r"[A-Z][A-Z0-9]{1,5}", chunks[0]):
        return chunks[0]  # same brand rule as two words: XYZBakery -> XYZ
    if len(chunks) > 1:
        return "".join(c if (c.isupper() and len(c) > 1) else c[0] for c in chunks).upper()
    return w[:3].upper()


def submit_approved():
    """(ok, why): the candidate's approval to submit their own applications is recorded in
    approvals.submit_own_applications of candidate.json (AGENTS.md section 6), with a real 'by' and
    'date' (template placeholders such as <Candidate> do not count). A client's approval is the date
    consent_submit_on in the client's record (tools/clients.py)."""
    if ws.client() != ws.ME:
        ok = (ws.record().get("consent_submit_on") or "9999") <= ws.today()
        return ok, "" if ok else f"{name()} has not agreed that we send without asking (consent_submit_on in the client's record)"
    a = (load().get("approvals") or {}).get("submit_own_applications") or {}
    by, date = str(a.get("by") or "").strip(), str(a.get("date") or "").strip()
    if not by or not date or "<" in by or "<" in date:
        return False, "no candidate approval recorded in approvals.submit_own_applications (candidate.json)"
    return True, ""


def md_name(company):
    """Resume source name for a company: resumes_md/<MdName>.md with MdName = '<Company>_v8' (letters and digits only)."""
    s = re.sub(r"\(.*?\)", " ", company or "")
    words = [w for w in re.split(r"[^A-Za-z0-9]+", s) if w and w.lower() not in ("ltd", "limited", "inc", "plc", "llc", "gmbh")]
    return ("".join(words) or "Company") + "_v8"


# ---------------------------------------------------------------- schedule --
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
SCHEDULE_DEFAULT = {
    "enabled": True, "timezone": "Europe/Dublin", "days": list(DAYS), "slots": [{"start": "08:00", "end": "22:00"}],
    "daily_target": 5, "weekly_target": None, "max_per_run": 3, "mode": "prepare", "job_families": [], "locations": [],
    "remote_ok": True, "min_fit": 0, "pause_until": None, "updated": None,
    # tools/world.py says what these mean. locations and remote_ok are for older pages and tools, old_was shows if one of them changed these two
    "places": [], "way": "any", "remote_from": [], "visa": "all", "languages": [], "min_pay": None, "old_was": None,
}
OWN_RULE = ("Europe/Dublin", "Europe/London")  # tools/run_schedule.py knows their clock by heart
NO_ZONES = "Python has no list of time zones here. Repair: python -m pip install tzdata"
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$|^24:00$")


@functools.lru_cache(1)
def zones():
    """The names of all time zones, empty when Python has no list (Windows without the package tzdata)."""
    import zoneinfo
    return frozenset(zoneinfo.available_timezones())


def zone_problem(name):
    """What is wrong with the name of a time zone, "" when it is right. Without Python's list only its shape can be looked at."""
    name, known = str(name or "Europe/Dublin"), zones()
    if name in OWN_RULE or name in known or not known and re.fullmatch(r"UTC|[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){1,2}", name):
        return ""
    typed = "_".join(name.split()).casefold()
    near = [z for z in known if z.casefold() == typed] or sorted(  # not Etc/GMT+8: that is eight hours behind, the other way round
        z for z in known if z.casefold().endswith("/" + typed.rpartition("/")[2]) and not z.startswith("Etc/"))
    return f"timezone {name[:60]!r}: write it like Asia/Manila" + (f" (did you mean {' or '.join(near)}?)" if 0 < len(near) < 5 else "")


def schedule_problems(s):
    """Shape check of a schedule block (dashboard doc settings/schedule). -> list of problems."""
    if not isinstance(s, dict):
        return ["not an object"]
    p = []
    if "mode" in s and s["mode"] not in ("prepare", "auto_submit"):
        p.append(f"mode {s['mode']!r} (use prepare or auto_submit)")
    if "days" in s and (not isinstance(s["days"], list) or any(str(x).lower()[:3] not in DAYS for x in s["days"])):
        p.append(f"days {s['days']!r} (use mon..sun)")
    wrong = zone_problem(s.get("timezone"))
    if wrong:
        p.append(wrong)
    elif s.get("timezone") not in (None, "", *OWN_RULE) and not zones():
        print(f"The time zone {s['timezone']} could not be checked. {NO_ZONES}", file=sys.stderr)
    for sl in s.get("slots") or []:
        if not (isinstance(sl, dict) and _HHMM.match(str(sl.get("start", ""))) and _HHMM.match(str(sl.get("end", "")))):
            p.append(f"slot {sl!r} (use {{start: HH:MM, end: HH:MM}})")
    for k in ("daily_target", "weekly_target", "max_per_run", "min_fit"):
        if k in s and s[k] is not None and not (isinstance(s[k], (int, float)) and not isinstance(s[k], bool) and s[k] >= 0):
            p.append(f"{k} must be a number 0 or more")
    for k in ("job_families", "locations"):
        if k in s and not isinstance(s[k], list):
            p.append(f"{k} must be a list")
    return p + world.plan_problems(s)


def schedule():
    """The profile's schedule block over SCHEDULE_DEFAULT (tools/applyjet.py schedule layers the dashboard copy on top)."""
    out = copy.deepcopy(SCHEDULE_DEFAULT)
    for k, v in (load().get("schedule") or {}).items():
        if not k.startswith("_"):
            out[k] = v
    return out


def dashboard_doc():
    """The dashboard doc settings/profile: fact sheet, house rules and follow-up details from candidate.json "dashboard"."""
    d = load().get("dashboard") or {}
    cand = dict(d.get("candidate") or {})
    cand.setdefault("name", name())
    phone = next((i.get("value") for i in load().get("contact") or [] if isinstance(i, dict) and i.get("field") == "phone"), "")
    cand.setdefault("phone", phone)
    cand.setdefault("years", (load().get("experience") or {}).get("years_text", ""))
    return {"facts": d.get("facts", ""), "rules": d.get("rules", ""), "candidate": cand}


PLACEHOLDER = re.compile(r"<[A-Z][A-Za-z0-9 _/.-]*>|\bTODO\b|REPLACE_ME")


def _no_notes(x):
    """JSON without the keys that start with _: they are notes, and a note can explain what <...> means."""
    if isinstance(x, dict):
        return {k: _no_notes(v) for k, v in x.items() if not k.startswith("_")}
    return [_no_notes(v) for v in x] if isinstance(x, list) else x


def placeholders(f, txt):
    """What is still to be filled in: every <...> of the template file with this name that is still there."""
    if f.endswith(".json"):
        with contextlib.suppress(ValueError):  # broken JSON is searched as it is
            txt = json.dumps(_no_notes(json.loads(txt)), ensure_ascii=False)
    hits = set(PLACEHOLDER.findall(txt))
    try:
        with open(os.path.join(ROOT, "profile.template", f), encoding="utf-8") as h:
            hits |= {t for t in re.findall(r"<[^<>\n]+>", h.read()) if t in txt} - {"<id>", "<any jd.txt>"}  # these two are explanations
    except OSError:
        pass
    return sorted(hits)


def check():
    """Problems that stop the tools from using this profile. Empty list = ready."""
    probs = []
    d = profile_dir()
    try:
        with open(os.path.join(d, "candidate.json"), encoding="utf-8") as h:
            raw = json.load(h)
        if isinstance(raw, dict):
            raw = _filled(raw)
            unset = [k for k in REQUIRED_KEYS if not raw.get(k)]
            if unset:
                probs.append("candidate.json does not set " + ", ".join(unset))
            sch = raw.get("schedule")
            if sch is not None:
                probs += [f"candidate.json schedule: {e}" for e in schedule_problems(sch)]
            probs += [f"candidate.json {e}" for e in world.rights_problems(raw["rights"])] if raw.get("rights") else []
            probs += ["candidate.json relocate must be true or false"] if not isinstance(raw.get("relocate", False), (bool, type(None))) else []
    except (OSError, ValueError):
        pass  # reported below (missing file or invalid JSON)
    for f in ("candidate.json", "facts.md", "projects_certs.md"):
        if f == "facts.md" and str(typed().get("facts") or "").strip():
            continue  # their facts are in the dashboard (tools/config.py facts gives them)
        p = os.path.join(d, f)
        if not os.path.exists(p):
            probs.append(f"missing {p}")
            continue
        with open(p, encoding="utf-8", errors="replace") as h:
            txt = h.read()
        if f.endswith(".json"):
            try:
                data = json.loads(txt)
                txt = json.dumps(_filled(data), ensure_ascii=False) if isinstance(data, dict) else txt
            except ValueError as e:
                probs.append(f"{f}: not valid JSON ({e})")
        hits = placeholders(f, txt)
        if hits:
            probs.append(f"{f}: template placeholders left: {', '.join(hits[:8])}")
    return probs


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = ws.args()
    if "--code" in args:
        co = " ".join(a for a in args[args.index("--code") + 1:] if a != "--json").strip()
        if not co:
            sys.exit('usage: python tools/profile.py --code "<Company>"')
        print(json.dumps({"company": co, "code": company_code(co), "md_name": md_name(co),
                          "docx": f"resumes/{file_prefix()}-{company_code(co)}.docx"}) if "--json" in args
              else f"{company_code(co)}  (md name {md_name(co)}, docx resumes/{file_prefix()}-{company_code(co)}.docx)")
        sys.exit(0)
    if "--dashboard" in args:
        print(json.dumps(dashboard_doc(), ensure_ascii=False, indent=1))
        sys.exit(0)
    if "--check" in args:
        probs = check()
        for p in probs:
            print("PROBLEM:", p)
        print("PROFILE CHECK:", "FAIL" if probs else "OK", f"({profile_dir()})")
        sys.exit(1 if probs else 0)
    print("profile folder:", profile_dir())
    print("name:", display_name())
    print("contact:", contact_line())
    print("file prefix:", file_prefix(), "->", f"resumes/{file_prefix()}-<Code>.docx")
    print("author:", author())
