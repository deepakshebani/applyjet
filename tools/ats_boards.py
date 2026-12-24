"""Jobs from public Greenhouse / Ashby / Lever job boards (no API key needed), at the chosen places and with the chosen way of working.

  python tools/ats_boards.py --days 7 [--all] [--client <id>]   # --all keeps non-sales roles

For a client the roles and keywords in their own profile decide instead of the sales filter (tools/companies.py).
Prints JSON lines {company, title, location, url, posted, source, text, way, remote_in, marks, why}. Boards are listed in tools/companies.py;
the ones under OFF there are not asked. A board that says how the work is done has it in the location: "Hybrid, Berlin, Germany".
Direct API access is blocked in some cloud sandboxes; use Firecrawl search there (docs/sources.md).
"""
import argparse, datetime as dt, html, json, re, sys
import requests
import run_schedule
import ws
import world
from companies import GREENHOUSE, ASHBY, LEVER, OFF, left_text, sieve, wanted

SALES = re.compile(r"sales|account|business development|partner|customer", re.I)  # a general example
NOT_SALES = re.compile(r"engineer|developer|scientist|designer|counsel|accountant|recruiter|security analyst|architect", re.I)
H = {"User-Agent": "Mozilla/5.0 ApplyJet"}


def _plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _where(way, places, cc=""):
    """The location text: every place with the way of working that the board states ("On-site, Berlin; On-site, Munich"). cc: the country
    code that belongs to the first place."""
    way = {"onsite": "On-site", "hybrid": "Hybrid", "remote": "Remote"}.get(re.sub(r"\W", "", str(way or "")).lower(), "")
    places = [p for p in dict.fromkeys(str(x or "").strip() for x in places) if p]
    got = world.place_of(places[0]) if places else []
    if cc in world.LANDS and not any(p["cc"] or p["area"] for p in got):
        meant = next((m["label"] for p in got for m in p["maybe"] if m["cc"] == cc), "")  # Georgia, Newcastle
        land = world.label_of({"cc": cc, "st": "", "city": "", "area": ""})
        places[:1] = [meant or (f"{places[0]}, {land}" if places else land)]
    if not way:
        return "; ".join(places)
    return "; ".join(p if way.lower() in p.lower() else f"{way}, {p}" for p in places) or way


def greenhouse(slug, name):
    r = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"}, headers=H, timeout=30)
    r.raise_for_status()
    for j in r.json().get("jobs", []):
        yield dict(company=name, title=j.get("title", ""), location=(j.get("location") or {}).get("name", ""),
                   url=j.get("absolute_url", ""), posted=(j.get("updated_at") or "")[:10], source="Greenhouse",
                   text=_plain(html.unescape(j.get("content", ""))))


def ashby(slug, name):
    r = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", headers=H, timeout=30)
    r.raise_for_status()
    for j in r.json().get("jobs", []):
        places = [j.get("location"), *((x or {}).get("location") for x in j.get("secondaryLocations") or [])]
        # isRemote is true on many hybrid jobs, so only workplaceType counts
        yield dict(company=name, title=j.get("title", ""), location=_where(j.get("workplaceType"), places), url=j.get("jobUrl", ""),
                   posted=(j.get("publishedAt") or "")[:10], source="Ashby", text=j.get("descriptionPlain", "") or "")


def lever(slug, name):
    r = requests.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}, headers=H, timeout=30)
    r.raise_for_status()
    for j in r.json():
        ts = j.get("createdAt")
        posted = dt.datetime.fromtimestamp(ts / 1000, dt.timezone.utc).strftime("%Y-%m-%d") if ts else ""
        c = j.get("categories") or {}
        yield dict(company=name, title=j.get("text", ""), location=_where(j.get("workplaceType"), [c.get("location"), *(c.get("allLocations") or [])], j.get("country")),
                   url=j.get("hostedUrl", ""), posted=posted, source="Lever", text=j.get("descriptionPlain", "") or "")


def scan(days=7, all_roles=False):
    """The jobs of all boards in the field of the search, at every place: companies.sieve() keeps the chosen ones."""
    since = (run_schedule.today() - dt.timedelta(days=days)).isoformat()
    asked, silent = 0, []
    for fn, boards in ((greenhouse, GREENHOUSE), (ashby, ASHBY), (lever, LEVER)):
        for slug, name in boards.items():
            if f"{fn.__name__}:{slug}" in OFF:
                continue
            asked += 1
            try:
                for j in fn(slug, name):
                    if not all_roles and not wanted(j["title"], SALES, NOT_SALES):
                        continue
                    if j["posted"] and j["posted"] < since:
                        continue
                    yield j
            except Exception as e:  # board renamed, blocked or down
                silent.append((f"{fn.__name__}:{slug}", str(e)[:80]))
    if silent:  # one line, also when there is no network at all
        names = "none answered" if len(silent) == asked else ", ".join(n for n, _ in silent[:8]) + (f" and {len(silent) - 8} more" if len(silent) > 8 else "")
        print(f"skip {len(silent)} of {asked} job boards: {names} ({silent[0][1]})", file=sys.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--all", action="store_true")
    ws.add_arg(ap)
    a = ap.parse_args()
    left = {}
    for j in sieve(scan(a.days, a.all), world.me(), left):
        print(json.dumps(j, ensure_ascii=False))
    if left:
        print(left_text(left), file=sys.stderr)
