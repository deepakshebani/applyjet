"""Remote jobs from three free feeds that need no key and allow it: Himalayas, Jobicy and We Work Remotely.

  python tools/remote_feeds.py [--days 7] [--client <id>]      # prints JSON lines, as tools/ats_boards.py does

Asked only when the way of working is "remote only" and the feed is switched on in the job sites (kind "feed"). tools/find_jobs.py calls it.
What the feeds ask for, and how it is kept (docs/sources.md):
  - few requests: one for each feed and run, Himalayas up to five; an answer counts for six hours (jobs/feeds.json); "429" means stop,
    and the feed is left alone for six hours
  - credit: "source" is the name of the feed and "url" is its own address, unchanged
  - an honest name in the request, and nothing about the person: only search words and a country go out
Where a job is open stands in the location: "Remote, Ireland; Remote, United Kingdom", "Remote, anywhere", or "Remote" (not said).
"""
import argparse, collections, datetime as dt, email.utils, html, itertools, json, os, re, sys, time
import xml.etree.ElementTree as ET
import requests
import config as C, run_schedule, world, ws
from ats_boards import NOT_SALES, SALES, _plain
from companies import keywords, left_text, sieve, wanted

H = {"User-Agent": "ApplyJet/1.0 (job search for one person)"}
KEEP = 6 * 3600   # seconds an answer counts, and a feed is left alone after "429"
MOST = 5          # questions to Himalayas in one run
# Jobicy's names for countries, where they are other than ours; a country it does not list is searched without one
JOBICY = {"US": "usa", "GB": "uk", **{cc: "" for cc in (
    "AR AU AT BE BR BG CA CN CR HR CY CZ DK EE FI FR DE GR HU IE IL IT JP LV LT MX NL NZ NO PH PL PT RO SG SK SI KR ES SE CH TH TR AE VN").split()}}


# official names that the list of places does not have
OFFICIAL = {"Lao People's Democratic Republic": "Laos", "Syrian Arab Republic": "Syria", "Virgin Islands, British": "British Virgin Islands"}


def _name(n):
    """The usual name of a country or an area: "United States of America" is "United States". Georgia is the country here, never the US state."""
    p = next(iter(world.place_of(OFFICIAL.get(n, n))), None) or {"maybe": [], "label": ""}
    land = next((m for m in p["maybe"] if m["cc"] and not m["st"] and not m["city"]), None)
    return (land or p)["label"] or n


def _where(names):
    """The location text of the countries and areas in which a remote job is open. [] = not said."""
    names = [n.strip(" ,") for n in names if n and n.strip(" ,")]
    if any(re.match(r"(?i)(?:anywhere|worldwide)\b", n) for n in names):
        return "Remote, anywhere"
    return "; ".join(f"Remote, {n}" for n in dict.fromkeys(map(_name, names))) or "Remote"


def _day(x):
    """2026-12-23 from seconds, an ISO time or the date of an RSS feed."""
    try:
        if isinstance(x, (int, float)):
            return dt.datetime.fromtimestamp(x, dt.timezone.utc).date().isoformat()
        x = str(x or "")
        return x[:10] if re.match(r"\d{4}-\d\d-\d\d", x) else email.utils.parsedate_to_datetime(x).date().isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


# ------------------------------------------------------- what they answer --
def himalayas(r):
    for j in r.json().get("jobs") or []:
        # a list of countries; an empty one means anywhere
        yield dict(company=j.get("companyName", ""), title=j.get("title", ""), location=_where(j.get("locationRestrictions") or ["anywhere"]),
                   url=j.get("applicationLink") or j.get("guid", ""), posted=_day(j.get("pubDate")), source="Himalayas", text=_plain(j.get("description", "")))


def jobicy(r):
    for j in r.json().get("jobs") or []:
        yield dict(company=html.unescape(j.get("companyName", "")), title=html.unescape(j.get("jobTitle", "")), location=_where((j.get("jobGeo") or "").split(",")),
                   url=j.get("url", ""), posted=_day(j.get("pubDate")), source="Jobicy", text=_plain(j.get("jobDescription", "")))


def weworkremotely(r):
    for j in ET.fromstring(r.content).iter("item"):
        got = lambda k: (j.findtext(k) or "").strip()
        company, _, title = got("title").partition(": ")
        # <country> has flags in it: "🇫🇷 France and 🇳🇱 Netherlands". Without one, <region> counts when it is narrow ("USA Only");
        # "Anywhere in the World" stands on nearly every job and says nothing
        lands = [x.strip(" ,").removesuffix(" and").removesuffix(",") for x in re.split(r"[\U0001F1E6-\U0001F1FF]+", got("country"))]
        region = re.sub(r"\s+Only$", "", got("region"))
        yield dict(company=company, title=title, location=_where([x for x in lands if x] or ([] if region.startswith("Anywhere") else [region])),
                   url=got("link") or got("guid"), posted=_day(got("pubDate")), source="We Work Remotely", text=_plain(html.unescape(got("description"))))


# ------------------------------------------------------------- the questions --
def _word(words):
    """The one word that says most of the search: the commonest in the search phrases."""
    n = collections.Counter(w for x in words for w in dict.fromkeys(re.findall(r"[^\W\d_]{3,}", x.lower())))
    return n.most_common(1)[0][0] if n else ""


def questions(site, me, day=None):
    """[(address, parameters)] for one feed today. More words or countries than questions take turns by the day of the year."""
    day = run_schedule.today().timetuple().tm_yday if day is None else day
    words, lands = keywords(), [p["cc"] for x in me["remote_from"] for p in world.place_of(x)[:1] if p["cc"]]
    if site == "himalayas":
        rows = [{"q": w, **({"country": cc} if cc else {}), "page": 1} for w, cc in itertools.product(words, lands or [""])]
        rows = [rows[(day * MOST + k) % len(rows)] for k in range(MOST)] if len(rows) > MOST else rows
        return [("https://himalayas.app/jobs/api/search", q) for q in rows]
    if site == "jobicy":
        cc = lands[day % len(lands)] if lands else ""
        geo = JOBICY.get(cc) or (re.sub(r"\W+", "-", world.fold(world.LANDS[cc]["n"])) if cc in JOBICY else "")
        return [("https://jobicy.com/api/jobs", {"count": 100, **({"geo": geo} if geo else {}), "tag": _word(words)})]
    return [("https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss", {})]


FEEDS = {"himalayas": himalayas, "jobicy": jobicy, "weworkremotely": weworkremotely}


def _memory():
    """What was answered in the last six hours: {"answers": {address: {at, jobs}}, "stop": {feed: at}}."""
    try:
        with open(ws.path("jobs", "feeds.json"), encoding="utf-8") as f:
            m = json.load(f)
        fresh = lambda at: 0 <= time.time() - at < KEEP
        return {"answers": {k: v for k, v in m["answers"].items() if fresh(v["at"])}, "stop": {k: v for k, v in m["stop"].items() if fresh(v)}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"answers": {}, "stop": {}}


def _keep(memory):
    os.makedirs(ws.path("jobs"), exist_ok=True)
    with open(ws.path("jobs", "feeds.json"), "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False)


def scan(days=7, me=None):
    """The jobs of the feeds that are switched on, in the field of the search. Nothing unless the way of working is remote only."""
    me = me or world.me()
    if me["way"] != "remote":
        return
    since, memory = (run_schedule.today() - dt.timedelta(days=days)).isoformat(), _memory()
    for s in C.sites():
        site, name = s["id"], s.get("l") or s["id"]
        if s.get("kind") != "feed" or site not in FEEDS:
            continue
        for url, params in questions(site, me):
            key = requests.Request("GET", url, params=params).prepare().url
            if key not in memory["answers"]:
                if site in memory["stop"]:
                    print(f"{name} asked for fewer requests (429): it is left alone for 6 hours", file=sys.stderr)
                    break
                try:
                    r = requests.get(url, params=params, headers=H, timeout=40)
                    if r.status_code == 429:
                        memory["stop"][site] = time.time()
                        _keep(memory)
                        print(f"{name} asks for fewer requests (429): stopped, and it is left alone for 6 hours", file=sys.stderr)
                        break
                    r.raise_for_status()
                    memory["answers"][key] = {"at": time.time(), "jobs": list(FEEDS[site](r))}
                    _keep(memory)
                except Exception as e:  # down, blocked or another format
                    print(f"skip {name} ({str(e)[:80]})", file=sys.stderr)
                    break
            for j in memory["answers"][key]["jobs"]:
                if j["company"] and j["url"] and wanted(j["title"], SALES, NOT_SALES) and not (j["posted"] and j["posted"] < since):
                    yield dict(j)


def main():
    ap = argparse.ArgumentParser(description="Remote jobs from the free feeds. tools/find_jobs.py does more.")
    ap.add_argument("--days", type=int, default=7)
    a = ws.add_arg(ap).parse_args()
    me, left = world.me(), {}
    if me["way"] != "remote":
        print("The plan is not on \"Remote only\", so the feeds are not asked.", file=sys.stderr)
    for j in sieve(scan(a.days, me), me, left):
        print(json.dumps(j, ensure_ascii=False))
    if left:
        print(left_text(left), file=sys.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    main()
