"""LinkedIn guest-API scan (last 7 days, at the places of the plan). Works from a home connection; blocked in cloud sandboxes.
Writes jobs/linkedin_latest.json. Prefer tools/find_jobs.py, which also filters and de-duplicates.

  python tools/linkedin_scan.py [--days 7] [--client <id>]

Three requests for each search word, shared between the places of today (world.search_at). With "remote only" LinkedIn is asked for remote
jobs, but nobody promises that it keeps to that: tools/world.py decides on each job.
--client <id>: that client's search words, places and jobs folder (tools/companies.py, tools/ws.py)."""
import argparse, html, json, os, re, sys, time

import requests

import world, ws
from companies import is_top as top, keywords, left_text, sieve

URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/127 Safari/537.36"}


def asks(kw, days, me, most=3):
    """The parameters of the requests for one search word, at most three: [[page 1, page 2 ...] of each place]."""
    rows = world.search_at(me)
    return [[{"keywords": kw, "location": r["text"], "f_TPR": f"r{days * 86400}", **({"f_WT": 2} if r["remote"] else {}), "start": 25 * n}
             for n in range((most + len(rows) - 1 - i) // len(rows))] for i, r in enumerate(rows[:most])]


def cards(page, kw=""):
    """The jobs on one page of results."""
    for c in page.split("<li")[1:]:
        find = lambda rx: re.search(rx, c, re.S)
        jid, t = find(r"jobPosting:(\d+)"), find(r"base-search-card__title[^>]*>(.*?)<")
        co = find(r"base-search-card__subtitle[^>]*>\s*(?:<a[^>]*>)?\s*([^<]+?)\s*<")
        loc, day = find(r"job-search-card__location[^>]*>(.*?)<"), find(r'datetime="([^"]+)"')
        if jid and t and co:
            yield dict(id=jid.group(1), title=html.unescape(t.group(1).strip()), company=html.unescape(co.group(1).strip()),
                       location=html.unescape(loc.group(1).strip()) if loc else "", date=day.group(1) if day else "", kw=kw)


def main():
    ap = argparse.ArgumentParser(description="Scan LinkedIn's public job list. tools/find_jobs.py does more.")
    ap.add_argument("--days", type=int, default=7)
    a = ws.add_arg(ap).parse_args()
    rows, me, left = {}, world.me(), {}
    for k in keywords():
        for pages in asks(k, a.days, me):
            for params in pages:
                try:
                    r = requests.get(URL, params=params, headers=H, timeout=20)
                except Exception as e:
                    print("err", e, file=sys.stderr)
                    continue
                if r.status_code != 200:
                    print("status", r.status_code, k, file=sys.stderr)
                    time.sleep(30)
                    continue
                if "<li" not in r.text:
                    break
                for row in cards(r.text, k):
                    rows.setdefault(row["id"], row)
                time.sleep(3)
    found = list(sieve(rows.values(), me, left))
    out = ws.path("jobs")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "linkedin_latest.json"), "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False, indent=1)
    print("total", len(found), "top", sum(top(r["company"]) for r in found))
    if left:
        print(left_text(left))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
