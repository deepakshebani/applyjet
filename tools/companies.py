"""Shared lists for the job search: target keywords, top-tier employers, ATS board slugs and filters.

Everybody's search follows their own profile/candidate.json: targets (search_keywords, roles, max_years_required, avoid_title_words,
priority_employers) and work_rights.skip_if_job_requires. What it does not say is not filtered. The lists KEYWORDS and TOP_TIER are a
general example, used only when a profile says "targets": {"built_in_search": true}.
Places, way of working, right to work, languages and pay are the settings of world.me(), and tools/world.py decides on each job:
sieve() asks it for every source of the search in the same way.
"""
import re

import world, ws

# A general example: titles of many kinds, and very large employers of the world. Your own go into the profile (targets).
KEYWORDS = ["office manager", "account executive", "registered nurse", "accountant", "software engineer", "teacher", "project manager", "warehouse operative"]
TOP_TIER = [
    "google", "microsoft", "amazon", "ibm", "intel", "oracle", "sap", "cisco", "siemens", "bosch", "samsung", "sony", "toyota", "volvo",
    "airbus", "boeing", "maersk", "dhl", "nestlé", "unilever", "coca-cola", "pepsico", "procter", "danone", "ikea", "walmart", "carrefour",
    "nike", "adidas", "pfizer", "novartis", "roche", "bayer", "johnson & johnson", "hsbc", "allianz", "axa", "deloitte", "marriott", "hilton",
]

# Public ATS boards (slug -> display name). They list the jobs of a company in all countries. Unknown/renamed slugs are skipped quietly.
GREENHOUSE = {
    "stripe": "Stripe", "intercom": "Intercom", "datadog": "Datadog", "okta": "Okta", "twilio": "Twilio",
    "cloudflare": "Cloudflare", "mongodb": "MongoDB", "dropbox": "Dropbox", "gitlab": "GitLab", "airbnb": "Airbnb",
    "pinterest": "Pinterest", "toast": "Toast", "samsara": "Samsara", "squarespace": "Squarespace",
    "elastic": "Elastic", "asana": "Asana", "databricks": "Databricks",
    "fivetran": "Fivetran", "pagerduty": "PagerDuty", "zscaler": "Zscaler", "coinbase": "Coinbase",
}
ASHBY = {
    "vanta": "Vanta", "harvey": "Harvey", "notion": "Notion", "ramp": "Ramp",
    "linear": "Linear", "deel": "Deel", "openai": "OpenAI", "cohere": "Cohere",
}
LEVER = {"palantir": "Palantir", "spotify": "Spotify", "mistral": "Mistral AI"}
OFF = {  # boards that are not asked, and why; take the line out when the company has jobs under this name again
    "ashby:deel": "looked dead on 23 Dec 2026: nothing under this name",
    "lever:spotify": "looked dead on 23 Dec 2026: nothing under this name",
}

TOO_SENIOR = re.compile(r"\b(senior|sr\.?|lead|head|director|vp|vice president|principal|staff|chief|manager of|enterprise)\b|^manager\b|\bmanager,", re.I)
PLACE_MOST = 200  # letters of a place, as in db/schema.json


def built_in() -> bool:
    """The lists of this file and the patterns of the search tools are a general example, used when profile/candidate.json says so (targets.built_in_search)."""
    if ws.client() != ws.ME:
        return False
    import profile as P  # tools/profile.py
    return (P.load().get("targets") or {}).get("built_in_search") is True


def client_says(part, key):
    """A list from the profile of the person we work for, for example ("targets", "roles"). None when the built-in lists are used."""
    if built_in():
        return None
    import profile as P  # tools/profile.py
    v = (P.load().get(part) or {}).get(key) or []
    return [str(x).strip() for x in ([v] if isinstance(v, (str, int, float)) else v) if str(x).strip()]


def _any(words, text):
    """True when one of the plain words or phrases is in the text as whole words."""
    return bool(words) and bool(re.search(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)", text, re.I))


def keywords() -> list:
    """Search phrases for the job boards."""
    mine = client_says("targets", "search_keywords")
    return KEYWORDS if mine is None else mine or client_says("targets", "roles")


def linkedin_site(at) -> str:
    """LinkedIn's address for the country of a search place (a row of world.search_at)."""
    return f"{at['li']}.linkedin.com" if at.get("li") else "linkedin.com"


def by_hand(me) -> list:
    """What the tools cannot search by themselves, one line for each question: the sites that are switched on, with the places of today."""
    import config as C
    rows, out = world.search_at(me), []
    word = "remote " if me["way"] == "remote" else ""
    for s in C.sites():
        if s.get("kind") == "indeed":
            for r in rows:
                town = "remote" if word else r["text"].split(",")[0]
                out.append(f"{s.get('l')} (the Indeed connector): country_code {r['cc']}, location \"{town}\"")
        elif s.get("kind") != "feed" and s.get("domain") and s["id"] not in ("linkedin", "greenhouse", "ashby", "lever"):
            lands = [r["cc"] for r in rows]
            if s.get("cc"):  # a site of one country is asked only when a chosen place is there
                lands = [s["cc"]] if s["cc"] in world.LANDS and any(world.inside(x, world.LANDS[s["cc"]]["n"]) for x in me["places"]) else []
            out += [f"{s.get('l')}: site:{s['domain']} <keyword> {word}{world.LANDS[cc]['n']}" for cc in dict.fromkeys(lands)]
    return out


# ----------------------------------------------- does it fit, for every source --
def judge(job, me) -> dict:
    """world.fits() for a job that was found. A few words of a search page are not the posting: when they do not say how the work is
    done, nobody has read it yet."""
    r = world.fits(job, me)
    if r["step"] == 1 and (job.get("part") or len((job.get("text") or "").split()) < 60) and not world.way_of_working(job)["said"]:
        return world.fits({**job, "text": ""}, me)
    return r


def _short(location, me):
    """A long list of places in the length that is saved, the ones that count for this person first."""
    mine = [p for x in (*me["places"], *me["remote_from"]) for p in world.place_of(x)]
    parts = [x.strip() for x in location.split(";") if x.strip()]
    parts.sort(key=lambda x: not any(world.touches(p, q) for p in world.place_of(x) for q in mine))
    while len(parts) > 1 and len("; ".join(parts)) > PLACE_MOST:
        parts.pop()
    return "; ".join(parts)[:PLACE_MOST]


def sieve(jobs, me, left):
    """The jobs at a chosen place and with the chosen way of working. Each one gets way, remote_in, marks and why (left out by a later
    rule, "" when not), and clear: False when only a person can say if place and way are right. The others are only counted, in the dict left."""
    for j in jobs:
        j["location"] = str(j.get("location") or "")
        if len(j["location"]) > PLACE_MOST:
            j["location"] = _short(j["location"], me)
        r = judge(j, me)
        if r["step"] in (1, 2):
            left[(j["company"].lower(), j["title"].lower(), j["location"].lower())] = {**r, "location": j["location"]}
            continue
        clear = r["ok"] and world.fits_place(j, me)["clear"]
        yield {**j, "way": r["way"], "remote_in": r["remote_in"], "marks": r["marks"], "why": "" if r["ok"] else r["why"], "clear": clear}


def left_text(left) -> str:
    """"Left out: 31 not in a chosen place, 9 not remote", or "" when nothing was."""
    n = {}
    for r in left.values():
        k = ("not in a chosen place" if not r["why"].startswith("Remote, but") else "remote, but for people elsewhere") if r["step"] == 2 \
            else "fully remote" if r["way"] == "remote" else "not remote"
        n[k] = n.get(k, 0) + 1
    return "Left out: " + ", ".join(f"{v} {k}" for k, v in sorted(n.items(), key=lambda x: -x[1])) if n else ""


def wanted(title: str, owner_rx, owner_not) -> bool:
    """The title is in the field of the search: the owner's two patterns, or the roles and keywords of the client."""
    if built_in():
        return bool(owner_rx.search(title)) and not owner_not.search(title)
    import run_schedule
    return run_schedule.family_ok(title, client_says("targets", "roles") + keywords())


def is_top(company: str) -> bool:
    c = (company or "").lower() + " "
    mine = client_says("targets", "priority_employers")
    return any(re.search(r"(^|[^a-z])" + re.escape(t.strip().lower()) + r"([^a-z]|$)", c) for t in (TOP_TIER if mine is None else mine))


def _client_flags(t, body):
    """flags() with the client's own rules."""
    out = ["title to avoid"] if _any(client_says("targets", "avoid_title_words"), t) else []
    out += [f"asks for {x}" for x in client_says("work_rights", "skip_if_job_requires") if _any([x], body)]
    most = re.search(r"\d+", " ".join(client_says("targets", "max_years_required")))
    m = re.search(r"(\d+)\+?\s*(?:-\s*\d+\s*)?years", body)
    if m and most and int(m.group(1)) > int(most.group()):
        out.append(f"{m.group(1)}+ years")
    return out


def flags(title: str, text: str = "", why: str = "") -> list:
    """Reasons a job may not fit: its title, the years it asks for, and why, the answer of tools/world.py. Empty list = looks fine."""
    t, body, out = title or "", (text or "").lower(), [why] if why else []
    if not built_in():
        return out + _client_flags(t, body)
    if TOO_SENIOR.search(t):
        out.append("senior title")
    m = re.search(r"(\d+)\+?\s*(?:-\s*\d+\s*)?years", body)
    if m and int(m.group(1)) >= 5:
        out.append(f"{m.group(1)}+ years")
    return out


