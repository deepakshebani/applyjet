"""One-shot job search: every available source, filtered, de-duplicated against the tracker, ranked.

  python tools/find_jobs.py --days 7 --max 40 [--no-firecrawl] [--no-ats] [--no-linkedin-guest] [--no-feeds] [--json]
  python tools/find_jobs.py --place "Berlin, Germany" --place Austria --way remote     # other places or another way, for this run only
  python tools/find_jobs.py --offline --import rows.json     # only rows a model found itself (web search, Indeed)

Places, way of working (any, onsite = on-site or hybrid, remote = remote only), right to work, visa, languages and lowest pay come from
the settings of the person (the plan on the dashboard, `python tools/world.py me`), and tools/world.py decides on each job. A job at
another place or with another way of working is not in the list, it is only counted: "Left out: 31 not in a chosen place, 9 not remote".
A job that fails a later rule stays in the list with the reason as a flag, so shortlist leaves it out.
--import takes a JSON list (or JSON lines) of {company, title, url, location?, posted?, source?, text?}: what any
model with web search or a job connector found. They go through the same filters, flags and tracker check.
--offline skips every network source.
--locations "Dublin;Remote (Ireland);Hybrid" and --no-remote are the old way to say places and way; they still work.
--client <id>: searches with that client's own words, places and limits (profile/candidate.json, tools/companies.py) and
compares with that client's applications only.

Writes jobs/candidates.json and prints a ranked table. Sources (docs/sources.md):
  - LinkedIn via Firecrawl search (needs FIRECRAWL_API_KEY)
  - Greenhouse / Ashby / Lever board APIs (tools/ats_boards.py)
  - LinkedIn guest API (home connection only; skipped quietly when blocked)
  - Himalayas, Jobicy and We Work Remotely, only for "remote only" (tools/remote_feeds.py)
  - Indeed has no public API: agents with the Indeed connector should add those results themselves.
"""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ws
ws.use(ws.client())  # before tracker, which reads its path when it is imported
import config as C
from companies import by_hand, flags, is_top, keywords, left_text, linkedin_site, sieve
import tracker, world

JOBS = ws.path("jobs")  # tests point this at a temp folder with APPLYJET_JOBS


def _place_said(words):
    """The place in the words of a hit, without the piece at the end that was cut off ("Berlin, Berlin, Ger ..."). "" when none is said."""
    if re.search(r"(?:\.\.\.|…)\s*$", words):
        words = words.rpartition(",")[0]
    words = words.strip(" ,.-–—")
    return words if len(words) <= 100 and any(p["cc"] or p["area"] or p["maybe"] for p in world.place_of(words)) else ""


def parse_linkedin_hit(r):
    """Search hit -> job. Titles come as 'X at Y - Dublin - LinkedIn' or 'Y hiring X in ...' and are often
    truncated, so the URL slug (/jobs/view/<title>-at-<company>-<id>) is the fallback. The place comes from these words only."""
    url = r["url"].split("?")[0]
    m = re.search(r"/jobs/view/(.+)-at-(.+)-(\d{6,})/?$", url)
    if not m:
        return None
    t_slug, co_slug, _ = m.groups()
    title, company = t_slug.replace("-", " ").title(), co_slug.replace("-", " ").title()
    raw = re.sub(r"\s*[-|]\s*LinkedIn.*$", "", r.get("title", ""))
    a = re.match(r"(?P<t>.+?) at (?P<co>.+?)(?: [-–—] (?P<at>.*))?$", raw)
    b = re.match(r"(?P<co>.+?) hiring (?P<t>.+?)(?: in (?P<at>.*))?$", raw)
    hit = a or b
    if hit and "..." not in hit["t"] and "…" not in hit["t"]:
        title = hit["t"].strip()
    if hit and "..." not in hit["co"]:
        company = hit["co"].strip()
    where = _place_said(hit["at"] or "") if hit else ""
    if b and not a and " in " in (b["at"] or ""):          # "Manager in Training in Dublin"
        where = _place_said(b["at"].rpartition(" in ")[2]) or where
    posted = re.match(r"(\d+ (?:hour|day|week)s? ago)", r.get("description", ""))
    return dict(company=company, title=title, location=where, url=url, posted=posted.group(1) if posted else "",
                source="LinkedIn (Firecrawl)", text=f"{r.get('title','')} {r.get('description','')}", part=True)


def firecrawl_asks(me, day=None):
    """[(search words, location, country)]: one search for each search word, because each one costs credits. The places take turns."""
    rows, day = world.search_at(me, day), tracker.today().timetuple().tm_yday if day is None else day
    out = []
    for n, kw in enumerate(keywords() if rows else []):
        at = rows[(n + day) % len(rows)]
        out.append((f'site:{linkedin_site(at)}/jobs/view "{kw}" {"remote " if at["remote"] else ""}{at["text"]}', at["text"], at["cc"]))
    return out


def via_firecrawl(days, me):
    import firecrawl
    tbs = "qdr:d" if days <= 1 else "qdr:w" if days <= 7 else "qdr:m"
    for query, location, country in firecrawl_asks(me):
        try:
            for r in firecrawl.search(query, limit=20, tbs=tbs, location=location, country=country):
                job = parse_linkedin_hit(r)
                if job:
                    yield job
        except Exception as e:
            print(f"firecrawl {query}: {str(e)[:100]}", file=sys.stderr)
        time.sleep(0.5)


def via_ats(days, me):
    import ats_boards
    yield from ats_boards.scan(days)


def via_feeds(days, me):
    import remote_feeds
    yield from remote_feeds.scan(days, me)


def via_linkedin_guest(days, me):
    """The first page for each search word and place: at most three requests a word."""
    import linkedin_scan as L, requests
    for kw in keywords():
        for pages in L.asks(kw, days, me):
            try:
                r = requests.get(L.URL, params=pages[0], headers=L.H, timeout=20)
            except Exception as e:
                print(f"linkedin guest blocked ({str(e)[:60]}); skipping", file=sys.stderr); return
            if r.status_code != 200:
                time.sleep(10); continue
            for c in L.cards(r.text):
                yield dict(company=c["company"], title=c["title"], location=c["location"], posted=c["date"],
                           url=f"https://www.linkedin.com/jobs/view/{c['id']}", source="LinkedIn", text="")
            time.sleep(2)


def via_import(path):
    def gen(days, me):
        for r in C.read_rows(path):
            if not (r.get("company") and (r.get("title") or r.get("role")) and (r.get("url") or r.get("link"))):
                print(f"import: skipped row without company/title/url: {str(r)[:80]}", file=sys.stderr)
                continue
            yield dict(company=r["company"].strip(), title=(r.get("title") or r.get("role")).strip(),
                       location=r.get("location", ""), url=r.get("url") or r.get("link"), posted=r.get("posted", ""),
                       source=r.get("source", "import"), text=r.get("text", ""))
    return gen


def settings(a):
    """The settings of the person we work for, with the places and the way of this run."""
    me = world.me()
    if a.place or a.way:
        places = []
        for x in [x.strip() for words in a.place or [] for x in words.split(";") if x.strip()]:
            got = world.place_of(x, me["home"])
            for p in got or [None]:
                if not p or p["maybe"] or not (p["cc"] or p["area"]):
                    raise SystemExit(f"Which place is '{x}'? " + ("Write " + " or ".join(m["label"] for m in p["maybe"][:4]) if p and p["maybe"] else "Write it with its country, such as \"Berlin, Germany\"") + ".")
                places.append(p["label"])
        return {**me, "places": places or me["places"], "way": a.way or me["way"]}
    if a.locations or a.no_remote:
        old = world.old_fields(me["places"], me["way"], me["home"])
        said = [x.strip() for x in (a.locations or "").split(";") if x.strip()]
        same = lambda names: sorted(world.fold(x) for x in names)
        if a.locations and same(said) == same(old["locations"]) and a.no_remote != old["remote_ok"]:
            return me  # the old fields of the plan itself: they cannot say the places abroad
        got = world.settle({"locations": said, "remote_ok": not a.no_remote}, me["home"])
        return {**me, "places": got["places"] or me["places"], "way": got["way"]}
    return me


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7); ap.add_argument("--max", type=int, default=40)
    ap.add_argument("--no-firecrawl", action="store_true"); ap.add_argument("--no-ats", action="store_true")
    ap.add_argument("--no-linkedin-guest", action="store_true"); ap.add_argument("--no-feeds", action="store_true")
    ap.add_argument("--import", dest="import_file", help="JSON rows found by the model itself")
    ap.add_argument("--offline", action="store_true", help="skip every network source")
    ap.add_argument("--json", action="store_true", help="print the ranked list as JSON")
    ap.add_argument("--place", action="append", help='a place for this run, such as "Berlin, Germany", Europe or Anywhere; may be repeated')
    ap.add_argument("--way", choices=world.CHOICES["way"], help="way of working for this run: any, onsite (on-site or hybrid) or remote (remote only)")
    ap.add_argument("--locations", help="old: accepted locations, ';'-separated")
    ap.add_argument("--no-remote", action="store_true", help="old: no fully remote jobs")
    ws.add_arg(ap)
    a = ap.parse_args()
    if a.offline:
        a.no_firecrawl = a.no_ats = a.no_linkedin_guest = a.no_feeds = True
    me = settings(a)
    if not world.search_at(me) and not a.offline:
        print("No place to search in: write where the person lives (profile, Contact details) or give --place.", file=sys.stderr)

    if not keywords() and not a.offline:
        print("There are no search words: write the jobs to look for in targets.roles or targets.search_keywords of profile/candidate.json.", file=sys.stderr)
    sources = [via_import(a.import_file)] if a.import_file else []
    if not a.no_firecrawl and os.environ.get("FIRECRAWL_API_KEY"):
        sources.append(via_firecrawl)
    elif not a.no_firecrawl:
        print("FIRECRAWL_API_KEY not set: skipping LinkedIn via Firecrawl", file=sys.stderr)
    if not a.no_ats:
        sources.append(via_ats)
    if not a.no_linkedin_guest:
        sources.append(via_linkedin_guest)

    if not a.no_feeds and me["way"] == "remote":
        sources.append(via_feeds)

    tracked, found, left = tracker.load(), {}, {}
    order = lambda j: (bool(j["flags"]), not j["clear"], not j["top_tier"], j.get("posted") or "~")
    for src in sources:
        for j in sieve(src(a.days, me), me, left):
            dup = tracker.find_dup(tracked, j["company"], j["title"])
            j["flags"] = flags(j["title"], j.get("text", ""), j.pop("why")) + ([f"tracked as {dup[0]}"] if dup else [])
            j["top_tier"] = is_top(j["company"])
            j.pop("text", None); j.pop("part", None)
            key = (j["company"].lower(), re.sub(r"\W+", " ", j["title"].lower()).strip())
            # the same job at several places or from several sources: the first one, unless a later one fits better
            if key not in found or order(j)[:2] < order(found[key])[:2]:
                found[key] = j

    out = sorted(found.values(), key=order)
    os.makedirs(JOBS, exist_ok=True)
    json.dump(out, open(os.path.join(JOBS, "candidates.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    clean = [j for j in out if not j["flags"]]
    unclear = sum(not j["clear"] for j in clean)
    hand = [] if a.offline else by_hand(me)
    if a.json:
        print(json.dumps({"found": len(out), "clean": len(clean), "unclear": unclear, "places": me["places"], "way": me["way"], "elsewhere": len(left),
                          "left_out": left_text(left), "by_hand": hand, "file": "jobs/candidates.json", "jobs": out[: a.max]}, ensure_ascii=False, indent=1))
        return
    way = {"any": "any way of working", "onsite": "on-site or hybrid", "remote": "remote only"}[me["way"]]
    away = list(dict.fromkeys(r["location"] for r in left.values() if r["step"] == 2))[:3]
    print(f"{'; '.join(me['places']) or 'No place'}, {way}: {len(out)} found, {len(clean)} without flags"
          + (f", {unclear} of them not clear yet" if unclear else "") + " -> jobs/candidates.json")
    if left:
        print(left_text(left) + (f". For example: {'; '.join(away)}" if away else ""))
    if hand:
        print("Search these yourself and pass the rows with --offline --import: " + "; ".join(hand))
    print()
    for j in out[: a.max]:
        star = "*" if j["top_tier"] else " "
        print(f"{star} {j['company'][:28]:28} | {j['title'][:50]:50} | {j['location'][:30]:30} | {j['source'][:20]:20} | {', '.join(j['flags'] or j['marks']) or 'ok'}\n    {j['url']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    main()
