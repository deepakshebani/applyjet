"""Is a job posting still open? Decides open / closed / unknown for a job URL.

  python tools/open_check.py "<job url>" [--json] [--timeout 15]
  exit 0 = open, 1 = closed, 2 = unknown (network blocked, bot wall, or no clear signal: check by hand)

Methods, by URL:
  Greenhouse  boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>: 200 = open, 404 = closed.
              Works for boards.greenhouse.io, job-boards(.eu).greenhouse.io and company sites with ?gh_jid=<id>
              (the board token is guessed from the domain and tools/companies.py; a miss falls back to the page).
  Lever       api.lever.co/v0/postings/<company>/<id> (api.eu.lever.co for jobs.eu.lever.co): 200 open, 404 closed.
  Ashby       api.ashbyhq.com/posting-api/job-board/<org>: id listed = open, board found but id missing = closed.
  Workday     <tenant>.wdN.myworkdayjobs.com/wday/cxs/<tenant>/<site>/job/<path>: 200 open, 404/410 closed,
              then the page text.
  LinkedIn    guest API jobs-guest/jobs/api/jobPosting/<id>: "No longer accepting applications" = closed.
  Indeed and any other page: HTTP 404/410 = closed, closed phrases ("this job has expired", "no longer accepting
              applications", "position has been filled" ...) = closed, a redirect from a job page to a search or
              listing page = closed, an apply button with no closed phrase = open, else unknown.

Offline-safe: every request has a timeout and any network error gives "unknown", never a crash. The decide_*
functions take plain data so tests can feed them fixtures (tests/fixtures/open_check/).
"""
import argparse, html, json, os, re, sys
from urllib.parse import urlparse, parse_qs

import ws

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/127 Safari/537.36",
     "Accept-Language": "en"}

CLOSED_PHRASES = [
    r"no longer accepting applications", r"this job has expired", r"job has expired", r"this job is no longer available",
    r"job is no longer available", r"position has been filled", r"this position (?:has been|is) (?:filled|closed)",
    r"this (?:job|position|vacancy|posting|role|requisition) (?:is|has been) (?:closed|removed|filled)",
    r"(?:job|vacancy|posting|position) (?:is )?no longer (?:open|active|available|exists)",
    r"applications (?:are|have) (?:now )?closed", r"(?:the )?posting has closed", r"vacancy has (?:now )?closed",
    r"no longer (?:open|available) for applications", r"the job you are looking for (?:is no longer|could not|cannot|was not)",
    r"(?:job|page) (?:was )?not found", r"sorry, this job", r"this job posting (?:has|is) (?:expired|closed)",
    r"we (?:are|'re) no longer (?:accepting|hiring)",
]
OPEN_PHRASES = [r"apply (?:now|for this job|to this job|for this position|on company site)", r"submit (?:your )?application",
                r"easy apply", r"start your application", r"apply\s*</(?:a|button)>", r"data-automation-id=\"adventureButton\""]
CLOSED_RX = re.compile("|".join(CLOSED_PHRASES), re.I)
OPEN_RX = re.compile("|".join(OPEN_PHRASES), re.I)
LISTING_PATH = re.compile(r"/(jobs|careers|search|job-search|jobsearch|vacancies|positions|openings)/?$|/jobs\?|/search", re.I)


def result(url, status, reason, method):
    return {"url": url, "status": status, "reason": reason, "method": method, "checked": ws.today()}


def _text(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))


# --------------------------------------------------------------- deciders --
def decide_api(code, found=True):
    """Generic JSON API answer: 200 + found = open, 404/410 = closed, else unknown."""
    if code == 200 and found:
        return "open", "posting returned by the API"
    if code == 200 and not found:
        return "closed", "board answered but the posting is not on it"
    if code in (404, 410):
        return "closed", f"API says {code} (posting removed)"
    return "unknown", f"API answered {code}"


def decide_ashby(code, data, job_id):
    if code != 200 or not isinstance(data, dict):
        return "unknown", f"Ashby board answered {code}"
    for j in data.get("jobs", []):
        if job_id in (j.get("id", ""), ) or job_id in (j.get("jobUrl") or ""):
            return "open", "posting listed on the Ashby board"
    return "closed", "Ashby board has no posting with this id"


def decide_workday(code, data):
    if code == 200 and isinstance(data, dict) and data.get("jobPostingInfo"):
        info = data["jobPostingInfo"]
        if info.get("canApply") is False:
            return "closed", "Workday says canApply false"
        return "open", "Workday posting found"
    if code in (404, 410):
        return "closed", f"Workday says {code}"
    return "unknown", f"Workday answered {code}"


def decide_page(url, code, final_url, page):
    """Plain page check: status code, redirect target and phrases. `page` is the raw HTML (or plain text).
    Closed phrases are read from the visible text only (script bundles often carry them for every job)."""
    page = page or ""
    no_script = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    text = _text(page)
    if code in (404, 410):
        return "closed", f"page answered {code}"
    if code in (401, 403, 429, 999) or code is None or code >= 500:
        return "unknown", f"page answered {code} (blocked or down)"
    m = CLOSED_RX.search(text)
    if m:
        return "closed", f"page says '{m.group(0).strip()[:60]}'"
    if final_url and final_url.rstrip("/") != url.rstrip("/"):
        fu, ou = urlparse(final_url), urlparse(url)
        ids = re.findall(r"\d{5,}|[0-9a-f]{8}-[0-9a-f-]{27,}|jk=[0-9a-f]+", url, re.I)
        lost_id = ids and not any(i.replace("jk=", "") in final_url for i in ids)
        if lost_id and (LISTING_PATH.search(fu.path + ("?" + fu.query if fu.query else "")) or fu.path in ("", "/")
                        or fu.netloc != ou.netloc):
            return "closed", f"redirected away from the job to {final_url[:80]}"
    if OPEN_RX.search(text) or OPEN_RX.search(no_script):
        return "open", "apply button and no closed notice"
    return "unknown", "no clear open or closed signal: check by hand"


def decide_linkedin(code, text):
    if code in (404, 410):
        return "closed", f"LinkedIn guest API answered {code}"
    if code != 200:
        return "unknown", f"LinkedIn answered {code} (rate limit or block)"
    if re.search(r"no longer accepting applications|closed-job", text or "", re.I):
        return "closed", "LinkedIn says no longer accepting applications"
    if re.search(r"show-more-less-html__markup|top-card-layout__title", text or ""):
        return "open", "LinkedIn posting live with no closed notice"
    return "unknown", "LinkedIn page without the posting body"


# ---------------------------------------------------------------- fetching --
def _get(url, timeout, as_json=False, allow_redirects=True):
    """-> (code, body, final_url). Never raises."""
    try:
        import requests
        r = requests.get(url, headers=H, timeout=timeout, allow_redirects=allow_redirects)
        body = None
        if as_json:
            try:
                body = r.json()
            except ValueError:
                body = None
        else:
            body = r.text
        return r.status_code, body, r.url
    except Exception as e:  # offline, DNS, proxy block, timeout
        return None, str(e)[:120], None


def _gh_boards(host, company_hint=None):
    """Candidate Greenhouse board tokens for a company career site."""
    out = []
    # the last part is the country or .com; what stays before it in "acme.co.uk" is no name either
    parts = [p for p in host.lower().split(".")[:-1] if p not in ("www", "careers", "jobs", "job-boards", "boards", "eu", "com", "ie", "io", "co", "uk", "net", "org")]
    out += parts[:2]
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from companies import GREENHOUSE
        for slug, name in GREENHOUSE.items():
            if any(p and (p in slug or slug in p) for p in parts) or (company_hint and name.lower() == company_hint.lower()):
                out.append(slug)
    except Exception:
        pass
    if company_hint:
        out.append(re.sub(r"[^a-z0-9]", "", company_hint.lower()))
    return list(dict.fromkeys(o for o in out if o))


def check(url, timeout=15, company=None):
    url = (url or "").strip()
    if not url.startswith("http"):
        return result(url, "unknown", "not a URL", "none")
    u = urlparse(url); host = u.netloc.lower(); q = parse_qs(u.query)

    # Greenhouse
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url)
    gh_id = (q.get("gh_jid") or q.get("token") or [None])[0] if ("gh_jid" in q or "greenhouse" in host) else None
    if m or gh_id:
        boards = [m.group(1)] if m else _gh_boards(host, company)
        jid = m.group(2) if m else gh_id
        if "for" in q and not m:
            boards = q["for"][:1] + boards
        codes = []
        for b in boards:
            code, _, _ = _get(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs/{jid}", timeout, as_json=True)
            codes.append(code)
            if code == 200:
                return result(url, "open", f"Greenhouse board {b} lists job {jid}", "greenhouse-api")
            if code is None:
                break
        if m and codes and codes[0] in (404, 410):
            return result(url, "closed", f"Greenhouse board {boards[0]} has no job {jid} (404)", "greenhouse-api")
        # board guessed or API blocked: fall back to the page

    # Lever
    m = re.search(r"jobs\.(eu\.)?lever\.co/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        api = f"https://api.{'eu.' if m.group(1) else ''}lever.co/v0/postings/{m.group(2)}/{m.group(3)}"
        code, _, _ = _get(api, timeout, as_json=True)
        if code is not None:
            st, why = decide_api(code)
            if st != "unknown":
                return result(url, st, "Lever: " + why, "lever-api")

    # Ashby
    m = re.search(r"jobs\.ashbyhq\.com/([\w.%-]+)/([0-9a-f-]{36})", url)
    if m:
        code, data, _ = _get(f"https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}", timeout, as_json=True)
        st, why = decide_ashby(code, data, m.group(2))
        if st != "unknown":
            return result(url, st, why, "ashby-api")

    # Workday
    m = re.search(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w-]+)/job/(.+?)(?:\?|$)", url)
    if m:
        tenant, wd, site, path = m.groups()
        code, data, _ = _get(f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/job/{path}", timeout, as_json=True)
        st, why = decide_workday(code, data)
        if st != "unknown":
            return result(url, st, why, "workday-cxs")

    # LinkedIn
    m = re.search(r"linkedin\.com/jobs/view/(?:[^/]*-)?(\d{6,})", url) or (
        re.search(r"(\d{6,})", q.get("currentJobId", [""])[0]) if "linkedin.com" in host else None)
    if m:
        code, body, _ = _get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{m.group(1)}", timeout)
        st, why = decide_linkedin(code, body if code else "")
        return result(url, st, why, "linkedin-guest")

    # Indeed and everything else: the page itself
    code, body, final = _get(url, timeout)
    if code is None:
        return result(url, "unknown", f"network: {body}", "page")
    st, why = decide_page(url, code, final, (body or "")[:400000])
    return result(url, st, why, "page")


EXIT = {"open": 0, "closed": 1, "unknown": 2}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="open / closed / unknown for a job URL")
    ap.add_argument("url"); ap.add_argument("--json", action="store_true")
    ap.add_argument("--timeout", type=float, default=15); ap.add_argument("--company")
    ws.add_arg(ap)  # accepted like everywhere; the answer is the same for every client
    a = ap.parse_args()
    r = check(a.url, a.timeout, a.company)
    print(json.dumps(r, ensure_ascii=False) if a.json else f"{r['status'].upper()}: {r['reason']} [{r['method']}]")
    sys.exit(EXIT[r["status"]])
