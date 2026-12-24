"""Fill (and, with --submit, send) a standard Greenhouse, Lever or Ashby application form with Playwright.

  python tools/apply_form.py --id <doc_id>                       dry run: fill, screenshot, report, do not submit
  python tools/apply_form.py --id <doc_id> --submit              fill and press Submit (only after every gate passed)
  python tools/apply_form.py --url <job url> --resume resumes/X.docx [--letter resumes/L.docx] [--company Co]
                                                                 dry run on any supported URL, no tracker record
  options: --profile profile/candidate.json  --headed  --wait-human 300  --timeout 45  --worker w1  --json

What it does
  1. Loads the candidate's standard answers from profile/candidate.json (schema in docs/data_model.md).
  2. Opens the form (Lever /apply, Ashby /application, Greenhouse job page or embed), rejects optional cookies.
  3. Stops and reports at any sign-in page, password box, verification-code box or CAPTCHA. It never types a
     password, never solves or clicks a CAPTCHA, never creates an account. Portals that show a CAPTCHA are left to
     the human: the run ends with "WAITING: <what the human must do> <url>". With --headed --wait-human N it
     re-checks the same tab every 30 s for up to N seconds and carries on only if the human cleared it.
  4. Uploads the tailored .docx resume (and the cover letter when there is a field), then fills name, email, phone,
     LinkedIn, website, location and every custom question it can match to a standard answer. Demographic
     questions stay blank, or "decline to answer" when required. Only required privacy/terms boxes are ticked;
     marketing, SMS and talent-pool boxes stay unticked.
  5. Any required question it cannot answer from the profile stops the run (exit 4) with the list, so a human or
     the model can answer it. Nothing is guessed. Questions about the right to work, a sponsor, citizenship or moving are
     answered only by world.form_answer (tools/world.py), for the country of the job, never by a general answer. When such a
     field says something else than the profile, also when the browser or the portal filled it in, nothing is sent (exit 6).
  6. Without --submit it saves a screenshot of the filled form and exits. --submit needs --id, and sends only what the gates
     have approved: the address of the job and the very files whose fingerprints are in the tracker (field approved).
     stops() names everything that is against it: the next step of the job is not `apply` (gates, open-check, a person has
     it), the mode is not auto_submit, a pause, the days, hours and targets, no recorded approval. It is asked before the
     browser opens and once more directly before the click, because filling a form takes minutes. A job that a person let
     through (`log <id> gated --force`) is never sent from here. A field or an upload
     that failed, or a name, email or phone in the form that is not the one on the record, stops it too.
  7. Directly before the click the job gets the mark `sending` (time and worker). A job with this mark is never sent or
     offered again. With the thank-you page the job becomes applied and data/confirmations/<Company>_<date>.png is saved.
     Without it the job is UNSURE, and a person must look whether the application arrived.

--client <id> (tools/ws.py): the profile, files, tracker and screenshots of that client. --submit then also needs a live claim
(tools/batch.py claim; --worker or APPLYJET_WORKER says whose), the client to be active today (dates, consent), their agreement
to sending without asking (consent_submit_on), and a resume and letter with nobody else's details in them (tools/guard.py).

Exit codes: 0 done, 2 Playwright missing, 3 bad input or unsupported portal (Workday, LinkedIn, Indeed, others: apply
by hand per docs/portal_playbook.md), 4 not sent (sign-in, password, code, CAPTCHA, unknown required question, a field or
upload that failed), 5 Submit was pressed but nothing confirmed it (UNSURE), 6 not sent: something is against it now.
"""
import argparse, contextlib, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world  # noqa: E402
import ws  # noqa: E402

CONFIRM_DIR = ws.path("data", "confirmations")

INSTALL = ("Playwright is not installed. To use the form filler:\n"
           "  python -m pip install playwright\n  python -m playwright install chromium\n"
           "Or fill the form by hand (or with your own browser tool) using docs/portal_playbook.md.")

FIELD_MAP = [  # (label regex, profile key); first match wins
    (r"\bpreferred (first )?name\b", "first_name"),
    (r"\bfirst name\b|\bgiven name\b|\bforename\b", "first_name"),
    (r"\blast name\b|\bsurname\b|\bfamily name\b", "last_name"),
    (r"^\s*(full )?name\s*\*?\s*$|\bfull name\b|\byour name\b", "name"),
    (r"\be-?mail\b", "email"),
    (r"\bphone\b|\bmobile\b|\btelephone\b", "phone"),
    (r"linkedin", "linkedin"),
    (r"github", "github"),
    (r"\bwebsite\b|\bportfolio\b|\bpersonal (site|url)\b|\bother url\b", "website"),
    (r"\bcurrent (location|city)\b|^\s*location\b|\bcity\b|where are you (currently )?(based|located)", "location"),
    (r"^\s*country\b", "country"),
    (r"\baddress\b", "address"),
    (r"\bcurrent (company|employer)\b", "current_company"),
]
EEO = re.compile(r"gender|\bsex\b|\brace\b|ethnic|veteran|disabilit|sexual orientation|transgender|hispanic|latino", re.I)
DECLINE = re.compile(r"decline|prefer not|don'?t wish|do not wish|not to (say|answer|disclose)|rather not", re.I)
CONSENT = re.compile(r"\bprivacy\b|\bterms\b|\bconsent|\bdata (?:processing|protection|policy)\b|\bprocess\w* (?:of )?(?:my |your )?(?:personal )?(?:data|information)\b|\bpersonal (?:data|information)\b|\bgdpr\b|\bcandidate (?:notice|agreement)\b|\bcookies?\b|\binformation (?:above|below|provided|given|supplied|submitted|entered)\b"
                     r"|\b(?:true|truthful\w*|accura\w+|correct\w*|complete(?:ness)?|false|misleading|honest\w*)\b", re.I)
AGREE = re.compile(r"\W*(?:yes\W+)?i (?:hereby )?(?:agree|acknowledge|accept|understand|confirm|certify)(?: and (?:agree|acknowledge|accept|understand|confirm|certify))*(?: (?:this|to this|to the above|the above|with the above|all of the above))?\W*", re.I)
FACT = re.compile(r"\b(?:i|you)(?: am| are|'m|'re)(?: (?:not|currently|also|now))*\b(?! (?:not |currently |also |now )*(?:aware|happy|informed|applying|submitting|providing|giving|agreeing|consenting|accepting|acknowledging|bound|confirming|certifying|responsible))"
                  r"|\b(?:i|you) (?:(?:do|will|can|currently|also|still|legally|fully|not) )*(?:hold|live|reside|possess|own|meet|speak|work|qualify|need|require|satisfy|graduated|completed|was|were)\b"
                  r"|\b(?:i|you)(?: have|'ve)(?: (?:not|never|currently|also|now))*\b(?! (?:not |currently |also |now |carefully |fully )*(?:read|understood|reviewed|received|seen|been (?:informed|given|provided)|provided|given|answered|made|supplied|submitted|entered|completed|filled|agreed|accepted|the right to (?:withdraw|access|object|request|erase|delete|correct)|withheld|omitted|falsified|misrepresented))"
                  r"|\bmy (?:nationality|citizenship|status|visa|permit)\b", re.I)
MARKETING = re.compile(r"marketing|newsletter|\bsms\b|text messag|whatsapp|promotion|future (job )?opportunit|talent (pool|community)|"
                       r"other (roles|positions|opportunities)|keep me (updated|informed)", re.I)
SIGNIN = re.compile(r"sign in to apply|log ?in to apply|create an account to apply|sign in with (google|linkedin|apple)|"
                    r"please (sign|log) in|create (your )?account", re.I)
CODE = re.compile(r"verification code|security code|enter the code|one-time (pass)?code|we (sent|emailed) (you )?a code", re.I)
CONFIRMED = re.compile(r"thank(s| you) for (applying|your application|your interest)|application (has been |was )?(submitted|received)|"
                       r"we('ve| have) received your application|successfully (submitted|applied)", re.I)

JS_FIELDS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return (r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none') || el.type === 'file'; };
  const txt = el => (el ? (el.innerText || el.textContent || '') : '').replace(/\s+/g, ' ').trim();
  const labelOf = el => {
    let t = '';
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) t = txt(l); }
    if (!t && el.getAttribute('aria-labelledby')) t = el.getAttribute('aria-labelledby').split(' ')
        .map(i => txt(document.getElementById(i))).join(' ');
    if (!t && el.getAttribute('aria-label')) t = el.getAttribute('aria-label');
    if (!t) { const l = el.closest('label'); if (l) t = txt(l); }
    if (!t) { const f = el.closest('fieldset'); if (f) { const lg = f.querySelector('legend'); if (lg) t = txt(lg); } }
    if (!t) { let p = el.parentElement; for (let i = 0; i < 4 && p && !t; i++, p = p.parentElement) {
        const l = p.querySelector('label, .application-label, .text, [class*="label"], [class*="question"]');
        if (l && !l.contains(el)) t = txt(l); } }
    return (t || el.name || el.placeholder || '').slice(0, 300);
  };
  const groupLabel = el => { const f = el.closest('fieldset, [role="radiogroup"], [role="group"], .application-question, li');
    if (!f) return '';
    const lg = f.querySelector('legend, .application-label, label:not(:has(input)), [class*="label"], [class*="question"]');
    return lg ? txt(lg).slice(0, 300) : txt(f).slice(0, 200); };
  const shown = el => {  // what a list made of divs shows as picked (its input stays empty)
    for (let i = 0, p = el.parentElement; i < 6 && p && p.querySelectorAll('input:not([type=hidden]), select, textarea').length < 2; i++, p = p.parentElement) {
      const s = p.querySelector('[class*="single-value" i], [class*="singleValue" i], [class*="multi-value" i], [class*="multiValue" i]');
      if (s) return txt(s); }
    return ''; };
  const out = []; let i = 0; const seenRadio = {};
  for (const el of document.querySelectorAll('input, select, textarea')) {
    const type = (el.type || el.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'search'].includes(type)) continue;
    if (!vis(el)) continue;
    const label = labelOf(el);
    const req = el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(label) || /\*/.test(groupLabel(el)) && type !== 'checkbox';
    el.setAttribute('data-aj', String(i));
    const f = {i, tag: el.tagName.toLowerCase(), type, name: el.name || '', label, required: !!req,
               role: el.getAttribute('role') || '', value: (type === 'checkbox' || type === 'radio') ? el.checked : (el.value || '')};
    if (el.tagName === 'SELECT') { f.options = Array.from(el.options).map(o => o.text.trim()).filter(Boolean);
      f.chosen = Array.from(el.selectedOptions).filter(o => o.value).map(o => o.text.trim()).join('; '); }
    if (f.role === 'combobox' && el.tagName !== 'SELECT') f.chosen = f.value || shown(el);
    if (type === 'radio' || type === 'checkbox') { f.group = groupLabel(el); }
    if (type === 'radio') { if (seenRadio[el.name]) { const g = seenRadio[el.name]; g.options.push(label); g.ids.push(i); if (el.checked) g.chosen = label; i++; continue; }
      f.options = [label]; f.ids = [i]; f.chosen = el.checked ? label : ''; seenRadio[el.name] = f; }
    out.push(f); i++;
  }
  for (const g of document.querySelectorAll('[role="radiogroup"]')) {  // radio buttons made of divs: only read, never clicked
    const all = Array.from(g.querySelectorAll('[role="radio"]'));
    if (!vis(g) || !all.length || g.querySelector('input')) continue;
    const label = labelOf(g) || groupLabel(g), on = all.find(o => o.getAttribute('aria-checked') === 'true');
    out.push({i: i++, tag: 'div', type: 'aria', name: '', label, group: label, required: g.getAttribute('aria-required') === 'true' || /\*/.test(label),
              role: 'radiogroup', value: '', options: all.map(txt), chosen: on ? txt(on) || on.getAttribute('aria-label') || 'picked' : ''});
  }
  return out;
}
"""


# ----------------------------------------------------------------- profile --
# Form question (regex) -> key of candidate.json "form_answers" (regex). Order matters: first match wins. The right to work, a sponsor,
# citizenship and moving are not here: they need the country of the job (world.form_answer).
QUESTION_MAP = [
    (r"driv(ing|er'?s) licen[cs]e", r"^driving"),
    (r"criminal|convict", r"^criminal"),
    (r"non-?compete|restrictive covenant|non-?solicit", r"^non-compete"),
    (r"\b18\b.*(years|older|over)|over 18|at least 18|age of 18", r"^18 or over"),
    (r"(previously|ever) (worked|been employed)|worked (for|at|with) (us|.{0,40}) before|former employee", r"^worked for"),
    (r"\bai\b.{0,60}(screen|interview|transcri|record)|artificial intelligence", r"^ai screening"),
    (r"start date|when can you start|earliest (possible )?start|available to start", r"^start date"),
    (r"notice period", r"^notice"),
    (r"\bnationality\b", r"^nationality"),
    (r"\bpronouns?\b", r"^pronouns"),
    (r"\b(prefix|salutation)\b", r"^prefix"),
]
INSTRUCTION = re.compile(r"^(leave|always|tick|official|the real source|never|use |pick )", re.I)


def clean_answer(v):
    """Profile answer -> value to put in a form, or None when the profile holds an instruction, not a value."""
    v = str(v or "").strip()
    if not v or INSTRUCTION.match(v):
        return None
    m = re.match(r"^(yes|no)\b", v, re.I)
    if m:
        return m.group(1).capitalize()
    return v


def _url(v):
    return v if not v or re.match(r"^https?://", v) else "https://" + v


def load_profile(path=None):
    """candidate.json (tools/profile.py layout, or a flat {first_name, email, answers} file) -> flat dict:
    first_name, last_name, name, email, phone, location, country, address, linkedin, website, github,
    salary {family: text}, answers [{match, answer}], me (world.me: the right to work and the rest that tools/world.py asks for)."""
    import profile as P
    usual = path is None
    path = ws.path("profile", "candidate.json") if usual else ws.find(path)
    if os.path.isdir(path):
        path = os.path.join(path, "candidate.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found. " + (
            "Copy profile.template/ to profile/ (or point APPLYJET_PROFILE at the candidate's folder) and fill in "
            "candidate.json (docs/data_model.md, 'profile')." if ws.client() == ws.ME else
            f"Fill in the profile of {ws.client()} first (python tools/clients.py check {ws.client()})."))
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    raw = P.for_forms(raw) if usual else raw  # with the answers and contact details from the dashboard
    p = {k: v for k, v in raw.items() if isinstance(v, (str, int, float))}
    for item in raw.get("contact") or []:
        if isinstance(item, dict) and item.get("field"):
            p.setdefault({"city": "location"}.get(item["field"], item["field"]), item.get("value"))
    pers = raw.get("personal") or {}
    for k in ("address", "github", "phone", "email", "linkedin", "website"):
        if pers.get(k) and not p.get(k):
            p[k] = pers[k]
    fa = raw.get("form_answers") or {}
    for k, key in (("Address", "address"), ("Phone", "phone"), ("Email", "email"), ("LinkedIn", "linkedin"),
                   ("GitHub", "github"), ("Website", "website")):
        if fa.get(k) and not p.get(key):
            p[key] = fa[k]
    if p.get("name") and not p.get("first_name"):
        p["first_name"], _, p["last_name"] = str(p["name"]).partition(" ")
    p["name"] = p.get("name") or f"{p.get('first_name', '')} {p.get('last_name', '')}".strip()
    p.setdefault("location", p.get("city", ""))
    p["me"] = world.me() if usual else world.person({"home": str(p["location"] or ""), "rights": raw.get("rights"), "relocate": raw.get("relocate"), "answers": fa})
    home = next(iter(world.place_of(p["me"]["home"])), {}).get("cc") or str((raw.get("locations") or {}).get("country_code") or "").upper().replace("UK", "GB")
    p["home_country"] = home if home in world.LANDS else ""
    p.setdefault("country", world.LANDS.get(home, {}).get("n", ""))
    for k in ("linkedin", "website", "github"):
        p[k] = _url(p.get(k))
    p["salary"] = raw.get("salary_answers") or {}
    answers = []
    for a in raw.get("answers") or raw.get("answer_patterns") or []:  # optional explicit {match, answer} list
        if isinstance(a, dict) and a.get("match") and a.get("answer") is not None:
            answers.append({"match": a["match"], "answer": str(a["answer"])})
    for q_rx, key_rx in QUESTION_MAP:
        key = next((k for k in fa if re.search(key_rx, k, re.I)), None)
        val = clean_answer(fa.get(key)) if key else None
        if val:
            answers.append({"match": q_rx, "answer": val})
    p["answers"] = answers
    missing = [k for k in ("first_name", "last_name", "email", "phone") if not p.get(k)]
    if missing:
        raise ValueError(f"profile {path} is missing {missing}")
    return p


# two kinds of sales jobs that have short and long titles: they count as the same word
SAME_TITLE = ((r"\b(?:\w+ )?development rep\w*|\bbdr\b", "sdr"), (r"\baccount executive\b|\binside sales rep\w*|\bisr\b", "ae"))


def salary_for(profile, role):
    """Salary answer for the role: the key of salary_answers whose words are all in the title ("Office Manager"; "Planner/Buyer" are two
    titles), of several the one with the most words, else the first one. A person who has only the keys SDR/BDR and AE/ISR gets the first for
    SDR and graduate jobs and the second for all others. None when there are no salary answers."""
    sal = profile.get("salary") or {}
    if not sal:
        return None

    def words(s):
        s = str(s or "").lower()
        for long, short in SAME_TITLE:
            s = re.sub(long, short, s)
        return frozenset(re.findall(r"[\w+#]+", s))

    title, sdr, ae = words(role), frozenset({"sdr"}), frozenset({"ae"})
    keys = [(w, -i, k) for i, k in enumerate(sal) for w in map(words, re.split(r"[/,|]| or ", k, flags=re.I)) if w]
    if {w for w, _, _ in keys} == {sdr, ae}:
        want = sdr if title & {"sdr", "graduate"} else ae
        return sal[next(k for w, _, k in keys if w == want)]
    fits = [(len(w), i, k) for w, i, k in keys if w <= title]
    return sal[max(fits)[2] if fits else next(iter(sal))]


NO_JOB = {"title": "", "location": "", "text": ""}


def _money(text, home):
    """The currencies that a salary text names; without one it is the money of the person's own country."""
    own = world.LANDS.get(home, {}).get("cur", "")
    known = {x.get("cur") for x in world.LANDS.values()}
    said = {c for c in re.findall(r"\b[A-Z]{3}\b", text) if c in known} | {c for sign, c in (("€", "EUR"), ("£", "GBP"), ("₹", "INR")) if sign in text}
    return said | ({own if own.endswith("D") else "USD"} if "$" in text and not said else set()) or {own}


def salary_answer(profile, ctx):
    """The salary text, only when its currency is that of the country where the job is done; else a person answers. A text without a
    number, such as Negotiable, is right everywhere. Without a job (only an address was given) the text is shown as it is."""
    v = salary_for(profile, ctx.get("role"))
    if not v or not re.search(r"\d", str(v)) or ctx.get("job") is None:
        return v
    land = world.fits(ctx["job"], profile.get("me") or {})["works_in"]
    return v if land in world.LANDS and _money(str(v), profile.get("home_country")) == {world.LANDS[land].get("cur")} else None


def permission(question, profile=None, ctx=None):
    """What world.form_answer says to a question about the right to work, a sponsor, citizenship or moving; None for other questions."""
    return world.form_answer(question, (ctx or {}).get("job") or NO_JOB, (profile or {}).get("me") or {})


def consent(text, group=""):
    """A box about privacy, the terms, the use of the data or the truth of the application, or a bare "I agree". A box that states a fact
    about the person ("I confirm that I live in Germany") is a question: it is answered by the profile or by the person."""
    text, group = (" ".join(str(x or "").replace("\u2019", "'").split()) for x in (text, group))
    if FACT.search(text):
        return False
    if CONSENT.search(text):
        return True
    if group and (AGREE.fullmatch(text) or re.fullmatch(r"\W*yes\W*", text, re.I)):  # what is agreed to stands in the question
        return bool(CONSENT.search(group)) and not FACT.search(group) or len(group.split()) < 4 and "?" not in group
    return bool(AGREE.fullmatch(text))


def asked(f):
    """A field as world.form_stops reads it: with the text that a person sees in it, and for one box of a list ("Where may you work?
    [ ] Germany") with the whole question."""
    f, lab, group = dict(f), str(f.get("label") or f.get("name") or ""), str(f.get("group") or "")
    if f.get("type") == "aria":
        return {**f, "type": "radio"}
    if f.get("type") == "checkbox":
        if not (group and permission(group)) or consent(lab) and not permission(lab):
            return f
        ticked = lab if f.get("value") else ""
        if re.match(r"\W*(yes|no)\b", lab, re.I) or permission(lab) and permission(group)["country"] and not permission(lab)["country"]:
            return {**f, "type": "radio", "chosen": ticked}
        return f if permission(lab) else {**f, "label": f"{group} {lab}"}
    if f.get("type") != "radio" and f.get("chosen"):  # the value of a list can be a number, the text says what is picked
        f["value"] = f["chosen"]
    return f


def form_stops(fields, job, me):
    """What the form says about the right to work and is not what the profile says, no matter who filled it in."""
    return world.form_stops([asked(f) for f in fields], job, me)


SOURCES = [(r"linkedin", "LinkedIn"), (r"indeed", "Indeed"), (r"irishjobs", "IrishJobs"), (r"glassdoor", "Glassdoor"),
           (r"greenhouse|lever|ashby|workday|career|company", "Company website")]


def answer_for(label, profile, ctx=None):
    """Standard field or custom question -> (answer, source) or (None, None). Never returns a password.
    ctx: {role, source, job} of the job: job (world.job_of) for the country of the right to work and of the salary."""
    lab = (label or "").strip()
    ctx = ctx or {}
    if re.search(r"password|passcode", lab, re.I):
        return None, None
    said = permission(lab, profile, ctx)  # first of all, and never from a general answer
    if said:
        return (said["answer"], "right to work") if said["answer"] else (None, None)
    if re.search(r"salary|compensation|pay (expectation|requirement)|expected (pay|package|base)", lab, re.I):
        v = salary_answer(profile, ctx)
        return (v, "salary") if v else (None, None)
    if re.search(r"how did you (hear|find|learn)|where did you (hear|find|see)|source of (this )?application|referral source", lab, re.I):
        src = ctx.get("source") or ""
        v = next((name for rx, name in SOURCES if re.search(rx, src, re.I)), None)
        return (v, "source") if v else (None, None)
    for rx, key in FIELD_MAP:
        if re.search(rx, lab, re.I) and profile.get(key):
            return str(profile[key]), key
    for a in profile["answers"]:
        try:
            if re.search(a["match"], lab, re.I):
                return str(a["answer"]), "answers"
        except re.error:
            if a["match"].lower() in lab.lower():
                return str(a["answer"]), "answers"
    return None, None


def pick_option(options, answer):
    """Best option text for an answer: exact, then starts-with, then contains (case-insensitive)."""
    a = (answer or "").strip().lower()
    opts = [o for o in options if o and not re.match(r"^(select|choose|--|please select)", o.strip(), re.I)]
    if a in ("yes", "no"):  # "no" is also in "now" and "None"
        return next((o for o in opts if o.strip().lower() == a), None) or next((o for o in opts if re.match(rf"{a}\b", o.strip(), re.I)), None)
    for test in (lambda o: o.lower() == a, lambda o: o.lower().startswith(a), lambda o: a in o.lower(),
                 lambda o: len(o) > 1 and re.search(r"\b" + re.escape(o.lower()) + r"\b", a)):
        for o in opts:
            if test(o.strip()):
                return o
    return None


def choose(f, opt, q):
    """Action that selects option text `opt` on a select or radio group."""
    if f.get("type") == "radio" and f.get("ids"):
        return dict(i=f["ids"][f["options"].index(opt)], kind="check", value=True, label=f"{q} = {opt}")
    return dict(i=f["i"], kind="choose", value=opt, label=q)


def plan(fields, profile, resume, letter, ctx=None):
    """Decide what to do with each field. Pure function, tested without a browser.
    -> (actions, unknown_required, blockers); action = dict(i, kind, value, label)."""
    actions, unknown, blockers = [], [], []
    job, me = (ctx or {}).get("job") or NO_JOB, profile.get("me") or {}
    for f in fields:
        lab, typ = f.get("label") or f.get("name") or "", f.get("type")
        if typ == "password":
            blockers.append("password field (sign-in or account creation)"); continue
        if typ == "file":
            if re.search(r"cover|letter", lab, re.I):
                if letter:
                    actions.append(dict(i=f["i"], kind="file", value=letter, label=lab))
                elif f.get("required"):
                    unknown.append(lab + " (cover letter required: build one with `python tools/applyjet.py letter`)")
            elif re.search(r"resume|cv\b|curriculum|attach", lab, re.I) or not lab:
                actions.append(dict(i=f["i"], kind="file", value=resume, label=lab or "resume"))
            elif f.get("required"):
                unknown.append(lab)
            continue
        if CODE.search(lab):
            blockers.append("verification code box"); continue
        group = f.get("group") or ""
        if typ == "checkbox":
            q = lab + " " + group
            if MARKETING.search(q):
                continue  # never tick marketing / SMS / talent pool
            it = asked(f)
            if permission(it.get("group") if it["type"] == "radio" else it.get("label"), profile, ctx):  # before the consent boxes: "I confirm that I may work in ..."
                if f.get("value"):  # ticked already, by the page or the browser
                    unknown += form_stops([f], job, me)
                elif not form_stops([{**f, "value": True}], job, me):
                    actions.append(dict(i=f["i"], kind="check", value=True, label=lab))
                elif f.get("required"):
                    unknown.append(q.strip())
                continue
            if consent(lab, group) and f.get("required"):
                actions.append(dict(i=f["i"], kind="check", value=True, label=lab)); continue
            ans, _ = answer_for(group or lab, profile, ctx)
            if ans and pick_option([lab], ans):
                actions.append(dict(i=f["i"], kind="check", value=True, label=lab))
            elif f.get("required"):
                unknown.append(q.strip())
            continue
        q = group if typ in ("radio", "aria") and group else lab
        said = permission(q, profile, ctx)
        if said:
            wrong = form_stops([f], job, me)  # what stands in it already, and who put it there does not matter
            fine = [o for o in f.get("options") or [] if said["answer"] and re.match(rf"\W*{said['answer']}\b", o, re.I)
                    and not form_stops([{"type": "radio", "group": q, "chosen": o}], job, me)]
            opt = next((o for o in fine if o.strip().lower() == said["answer"].lower()), fine[0] if len(fine) == 1 else None)
            if typ == "aria" or not said["answer"] or f.get("options") and not opt:
                unknown += wrong or ([f"{q} ({said['why']})"] if f.get("required") and not (f.get("chosen") or f.get("value")) else [])
            elif opt:
                actions.append(choose(f, opt, q))
            else:
                actions.append(dict(i=f["i"], kind="combo" if f.get("role") == "combobox" else "fill", value=said["answer"], label=q))
            continue
        if typ == "aria":  # made of divs: only a person can click it
            if f.get("required") and not f.get("chosen"):
                unknown.append(q)
            continue
        if EEO.search(q):
            if f.get("required"):
                opt = next((o for o in f.get("options") or [] if DECLINE.search(o)), None)
                if opt:
                    actions.append(choose(f, opt, q))
                else:
                    unknown.append(q + " (demographic question with no decline option)")
            continue
        ans, src = answer_for(q, profile, ctx)
        if ans is None:
            if f.get("required") and not f.get("value"):
                unknown.append(q)
            continue
        if f.get("options"):
            opt = pick_option(f["options"], ans)
            if opt:
                actions.append(choose(f, opt, q))
            elif f.get("required"):
                unknown.append(f"{q} (answer '{ans}' is not one of the options)")
            continue
        if f.get("role") == "combobox":
            actions.append(dict(i=f["i"], kind="combo", value=ans, label=q)); continue
        actions.append(dict(i=f["i"], kind="fill", value=ans, label=q))
    return actions, list(dict.fromkeys(unknown)), list(dict.fromkeys(blockers))


# ------------------------------------------------------------------ portal --
def portal_of(url):
    if re.search(r"greenhouse\.io|[?&]gh_jid=", url):
        return "greenhouse"
    if re.search(r"jobs\.(eu\.)?lever\.co/", url):
        return "lever"
    if "jobs.ashbyhq.com/" in url:
        return "ashby"
    return None


def form_url(url, company=None):
    p = portal_of(url)
    base = url.split("#")[0]
    if p == "lever":
        m = re.search(r"(https://jobs\.(?:eu\.)?lever\.co/[\w.-]+/[0-9a-f-]{36})", base)
        return m.group(1) + "/apply" if m else base
    if p == "ashby":
        m = re.search(r"(https://jobs\.ashbyhq\.com/[\w.%-]+/[0-9a-f-]{36})", base)
        return m.group(1) + "/application" if m else base
    if p == "greenhouse" and "greenhouse.io" not in base:
        jid = re.search(r"gh_jid=(\d+)", base).group(1)
        import open_check
        from urllib.parse import urlparse
        for b in open_check._gh_boards(urlparse(base).netloc, company):
            code, _, _ = open_check._get(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs/{jid}", 15, as_json=True)
            if code == 200:
                return f"https://job-boards.greenhouse.io/embed/job_app?for={b}&token={jid}"
        raise ValueError("could not find the Greenhouse board for this company site: open the form by hand")
    return base


# ----------------------------------------------------------------- browser --
def blockers_on(page):
    found = []
    for fr in page.frames:
        try:
            if fr.locator("input[type=password]").filter(visible=True).count():
                found.append("password field (sign-in or account creation)")
            for sel in ("iframe[src*='recaptcha/api2/anchor']", "iframe[src*='recaptcha/enterprise/anchor']",
                        "iframe[src*='hcaptcha.com']", "iframe[src*='challenges.cloudflare.com']",
                        "iframe[title*='challenge' i]", ".h-captcha", ".cf-turnstile"):
                loc = fr.locator(sel).filter(visible=True)
                for k in range(loc.count()):
                    box = loc.nth(k).bounding_box()
                    if box and box["width"] > 30 and box["height"] > 30:
                        found.append("CAPTCHA (left to the human)"); break
            body = fr.locator("body").inner_text(timeout=3000) if fr.locator("body").count() else ""
            if SIGNIN.search(body) and not fr.locator("input[type=file]").count():
                found.append("sign-in or account wall")
            if CODE.search(body) and fr.locator("input").filter(visible=True).count() <= 3:
                found.append("verification code page")
        except Exception:
            continue
    return list(dict.fromkeys(found))


def dismiss_cookies(page):
    for name in (r"reject all|reject optional|decline|necessary only|only necessary|refuse", r"^(close|dismiss)$"):
        try:
            b = page.get_by_role("button", name=re.compile(name, re.I))
            if b.count():
                b.first.click(timeout=2000); return
        except Exception:
            pass


def form_frame(page):
    for fr in [page.main_frame] + [f for f in page.frames if f is not page.main_frame]:
        try:
            if fr.locator("input[type=file]").count() or fr.locator("#application_form, #application-form, form[action*='apply']").count():
                return fr
        except Exception:
            continue
    return page.main_frame


def wait_for_human(page, what, url, seconds):
    print(f"WAITING: {what}. A human must clear it in the open browser window: {url}", flush=True)
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(30)
        if not blockers_on(page):
            return True
    return False


def do_actions(fr, actions, timeout_ms):
    done = []
    files_first = sorted(actions, key=lambda a: a["kind"] != "file")
    for a in files_first:
        loc = fr.locator(f"[data-aj='{a['i']}']")
        try:
            if a["kind"] == "file":
                loc.set_input_files(os.path.abspath(a["value"]), timeout=timeout_ms); time.sleep(3)
            elif a["kind"] == "fill":
                loc.fill(a["value"], timeout=timeout_ms)
            elif a["kind"] == "check":
                loc.check(timeout=timeout_ms)
            elif a["kind"] == "choose":
                tag = loc.evaluate("e => e.tagName.toLowerCase() + ':' + (e.type || '')")
                if not tag.startswith("select"):
                    raise RuntimeError(f"expected a select, found {tag}")
                loc.select_option(label=a["value"], timeout=timeout_ms)
            elif a["kind"] == "combo":
                loc.click(timeout=timeout_ms); loc.fill(a["value"], timeout=timeout_ms); time.sleep(1.2)
                opts = fr.locator("[role=option]")
                texts = [opts.nth(k).inner_text().strip() for k in range(min(opts.count(), 30))]
                want = a["value"].lower()
                hit = pick_option(texts, want) if want in ("yes", "no") else next((t for t in texts if want in t.lower()), None)
                pick = None if hit is None else opts.nth(texts.index(hit))
                if pick is None:
                    raise RuntimeError(f"no option matching '{a['value']}'")
                pick.click(timeout=timeout_ms)
            done.append(dict(label=a["label"][:80], kind=a["kind"], value=os.path.basename(a["value"]) if a["kind"] == "file" else a["value"]))
        except Exception as e:
            done.append(dict(label=a["label"][:80], kind=a["kind"], error=str(e)[:120]))
    return done


def shot_path(company, suffix=""):
    os.makedirs(CONFIRM_DIR, exist_ok=True)
    co = re.sub(r"[^A-Za-z0-9]+", "", company or "Company") or "Company"
    return os.path.join(CONFIRM_DIR, f"{co}_{ws.today()}{suffix}.png")


def launch(p, headed):
    """Playwright's own Chromium, else the installed Chrome or Edge (no download). None when nothing starts."""
    for kw in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            return p.chromium.launch(headless=not headed, **kw)
        except Exception:
            continue
    return None


def not_attached(actions, fields, text):
    """The papers that the form does not hold after the upload: a page can refuse a file without a word."""
    there = {os.path.basename(str(f.get("value") or "").replace("\\", "/")) for f in fields if f.get("type") == "file"}
    names = [os.path.basename(a["value"]) for a in actions if a["kind"] == "file"]
    return [n for n in names if n not in there and n not in text]


def run(url, profile, resume, letter, company, submit, headed, wait_human, timeout_s, ctx=None, last_look=None):
    """Open the form, fill it and, with submit, send it. -> (report, exit code). last_look(fields) is asked directly before the
    click with what stands in the form now: the reasons not to send it, or none, and then the job is marked as being sent."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(INSTALL); sys.exit(2)
    rep = dict(url=url, portal=portal_of(url), submitted=False, confirmed=False, filled=[], unknown_required=[], blockers=[])
    target = form_url(url, company)
    with sync_playwright() as p:
        browser = launch(p, headed)
        if browser is None:
            print(INSTALL); sys.exit(2)
        page = browser.new_page(viewport={"width": 1280, "height": 1600})
        page.set_default_timeout(timeout_s * 1000)
        try:
            page.goto(target, wait_until="domcontentloaded", timeout=timeout_s * 1000)
            page.wait_for_timeout(2500)
            dismiss_cookies(page)
            b = blockers_on(page)
            if b and not (headed and wait_human and wait_for_human(page, ", ".join(b), target, wait_human)):
                rep["blockers"] = b; rep["screenshot"] = shot_path(company, "_blocked"); page.screenshot(path=rep["screenshot"], full_page=True)
                return rep, 4
            fr = form_frame(page)
            fields = fr.evaluate(JS_FIELDS)
            actions, unknown, b2 = plan(fields, profile, resume, letter, ctx)
            if b2:
                rep["blockers"] = b2; return rep, 4
            rep["filled"] = do_actions(fr, actions, 8000)
            page.wait_for_timeout(1500)
            fields = fr.evaluate(JS_FIELDS)  # re-read: uploads can autofill or reveal questions
            _, unknown2, _ = plan([f for f in fields if not f.get("value")], profile, resume, letter, ctx)
            rep["unknown_required"] = list(dict.fromkeys(unknown + unknown2))
            wrong = form_stops(fields, (ctx or {}).get("job") or NO_JOB, profile.get("me") or {})
            rep["filled"] += [dict(label=n, kind="file", error="is not in the form after the upload")
                              for n in not_attached(actions, fields, fr.locator("body").inner_text()) if not any(d.get("error") for d in rep["filled"])]
            btn = fr.get_by_role("button", name=re.compile(r"submit( application)?|send application|apply$", re.I))
            if not btn.count():
                btn = fr.locator("button[type=submit], input[type=submit]")
            if submit and not btn.count():
                rep["filled"].append(dict(label="Submit", kind="click", error="there is no Submit button"))
            rep["errors"] = [d for d in rep["filled"] if d.get("error")]
            rep["stopped"] = wrong or (last_look(fields) if submit and last_look and not (rep["unknown_required"] or rep["errors"]) else [])
            if rep["unknown_required"] or not submit or rep["errors"] or rep["stopped"]:
                rep["screenshot"] = shot_path(company, "_form"); page.screenshot(path=rep["screenshot"], full_page=True)
                return rep, (6 if rep["stopped"] else 4 if rep["unknown_required"] or submit else 0)
            rep["submitted"] = True  # from here on it may have arrived, whatever goes wrong
            try:
                btn.first.click()
                for _ in range(20):
                    page.wait_for_timeout(1000)
                    text = " ".join(f.locator("body").inner_text() for f in page.frames if f.locator("body").count())
                    if CONFIRMED.search(text) or re.search(r"confirm|thank", page.url, re.I):
                        rep["confirmed"] = True; break
                    b = blockers_on(page)
                    if b:
                        if headed and wait_human and wait_for_human(page, ", ".join(b), page.url, wait_human):
                            continue
                        rep["blockers"] = b; break
                rep["screenshot"] = shot_path(company, "" if rep["confirmed"] else "_blocked" if rep["blockers"] else "_unconfirmed")
                page.screenshot(path=rep["screenshot"], full_page=True)
            except Exception as e:  # the page or the browser broke after the click
                rep["errors"].append(dict(label="after Submit", kind="click", error=str(e)[:120]))
            return rep, (0 if rep["confirmed"] else 5)
        finally:
            browser.close()


def _file(name):
    """A file named on the command line or in the tracker: from here, else from the person's own folder."""
    name = ws.find(name)
    return name if os.path.isabs(name) or os.path.exists(name) else os.path.join(ws.root(), name)


# ---------------------------------------------------------- may it be sent --
def client_stops(job, files):
    """Reasons not to send this application for a client: service dates, consent, the most for one day, other people's details in a
    file, and too many of our clients at the same job. For the owner, as soon as there are clients: their details in his files."""
    import guard, run_schedule, tracker
    if ws.client() == ws.ME:
        there = any(c != ws.ME and not ws.example(c) for c in ws.records())
        return [f"{os.path.basename(f)}: {p}" for f in filter(None, files if there else []) for p in guard.check(_file(f))["others"]]
    sent, most = run_schedule.counts(tracker.load(), None, run_schedule.now_local())["applied_today"], ws.limit("daily_cap")
    why = [ws.why_not(ws.record()), f"{sent} applications were sent today, the most for one client is {most}" if sent >= most else ""]
    for f in filter(None, files):
        why += [f"{os.path.basename(f)}: {p}" for p in guard.check(ws.find(f), ws.client(), job)["problems"]]
    return list(dict.fromkeys(filter(None, why)))


def not_now(begun=0):
    """Why nothing may be sent for this person now, whatever the job: the service, the schedule (mode, pause, days, hours, targets) and
    the recorded approval. The one rule for every Submit; tools/applyjet.py apply asks it too. What cannot be read stops as well.
    begun: so many other applications may have gone out just now (field sending) and are not yet in the numbers."""
    import clients, profile as P, run_schedule as RS, tracker
    cid, why = ws.client(), []
    try:
        r = ws.record()
        why.append(ws.why_not(r))
        with contextlib.nullcontext() if cid == ws.ME else clients.database(make=False) as s:
            sch = RS.effective()[0] if cid == ws.ME else clients.schedule(cid, s) or {}  # also what the dashboard changed since the sync
        now = RS.decide(tracker.load(), sch)
        left = [n for n in (now["run_limit"], None if cid == ws.ME else ws.limit("daily_cap") - now["applied_today"]) if n is not None]
        if sch.get("mode") != "auto_submit":
            why.append("the schedule is in prepare mode (only auto_submit submits)")
        elif not now["should_run_now"]:
            why.append(now["reason"])
        elif begun and left and begun >= min(left):
            why.append(f"the target is reached with the {begun} that may have been sent just now")
        why.append(P.submit_approved()[1])
    except ws.WsError as e:
        why.append(str(e))
    except Exception as e:
        why.append(f"the schedule or the profile could not be read ({e})")
    return list(dict.fromkeys(filter(None, why)))


def at_work():
    """The worker who has this client now (tools/batch.py claim), "" when nobody has."""
    import clients
    with clients.database(make=False) as s:
        return (clients.at_work(ws.record(), s) or {}).get("worker") or ""


def people_now():
    """The person we work for as tools/world.py needs them, all read again, for a client with the plan that the dashboard has now. When the
    dashboard has another list of the right to work than the folder, both: then only what both allow is sent."""
    import clients, run_schedule as RS
    cid = ws.client()
    if cid == ws.ME:
        return [world.me(plan=RS.effective()[0])]
    with clients.database(make=False) as s:
        me = world.me(plan=clients.schedule(cid, s) or {})
        there = (s.get(cid, "config", "profile") or {}).get("rights") if s and s.client(cid) else None
    return [me] + ([{**me, "rights": there}] if isinstance(there, list) and there != (clients.typed(cid).get("rights") or []) else [])


def where_stops(x, fields=None):
    """Why this job may not be sent by a program: its place, the way of working, the right to work, a language or the pay (world.fits), and
    with fields (what stands in the form now) every answer about permission that is not the one of the profile."""
    try:
        job, out = world.job_of(x), []
        for me in people_now():
            fit = world.fits(job, me)
            out += [] if fit["send"] else [fit["why"] or "the place could not be checked"]
            out += form_stops(fields or [], job, me)
        return out
    except Exception as e:  # what cannot be read stops as well
        return [f"the place and the right to work could not be checked ({e})"]


def stops(doc_id, worker="", papers=True, fields=None):
    """Every reason not to send this application now, all read again. main() asks before the browser opens, last_look() directly before
    the click; papers=False leaves out the slow look into the files (that they are the approved ones is seen from their fingerprints).
    No switch goes round where_stops: the person adds the place, corrects the job, or sends it and logs it."""
    import tracker
    cid, apps = ws.client(), tracker.load()
    x, why = apps.get(doc_id) or {}, []
    step, hint = tracker.stage_of(x, doc_id)[1:]
    if x.get("status") not in ("shortlisted", "tailored"):
        why.append(f"status is {x.get('status')}")
    elif (x.get("approved") or {}).get("forced"):
        why.append(tracker.LET_THROUGH)
    elif step != "apply":
        why.append(f"{step} comes first: {hint}" if step else hint)
    why += where_stops(x, fields)
    begun = [k for k, v in apps.items() if k != doc_id and v.get("status") in ("shortlisted", "tailored")
             and str((v.get("sending") or {}).get("at"))[:10] == ws.today()]
    why += not_now(len(begun))
    try:
        now = "" if cid == ws.ME else at_work()
        if cid != ws.ME and not worker:  # not simply whoever has the client now: that may be the next worker already
            why.append(f"it is not said who sends for {cid}: add --worker and the name of your claim (tools/batch.py claim), or set APPLYJET_WORKER")
        elif cid != ws.ME and now != worker:
            why.append(f"{now} works for {cid} now, not {worker}: stop working for {cid}" if now else
                       f"the time of {worker} is over: first `python tools/batch.py claim --worker {worker} --client {cid}`")
        why += client_stops(doc_id, [x.get("resume"), x.get("letter")]) if papers else []
    except ws.WsError as e:
        why.append(str(e))
    return list(dict.fromkeys(why))


def not_theirs(fields):
    """What stands in the form and is not this person's. Their name, email and phone are those on their record, not only those in
    candidate.json, and nothing in the form may belong to another client or to the owner."""
    import guard
    r, typed, names, why = ws.record(), [], set(), []
    line, name = guard.on_record(r), set(ws.plain(r.get("name")).split())
    for f in fields:
        v = str(f.get("value") or "").strip()
        if not v or f.get("type") in ("file", "checkbox", "radio"):
            continue
        typed.append(v)
        key = next((k for rx, k in FIELD_MAP if re.search(rx, f.get("label") or "", re.I)), "")
        digits, words = re.sub(r"\D", "", v), set(ws.plain(v).split())
        if (key == "email" and "@" in v and line["email"] and v.lower() not in line["email"]
                or key == "phone" and len(digits) > 6 and line["phone"] and digits[-8:] not in line["phone"]
                or key in ("name", "first_name", "last_name") and name and not words & name):
            why.append(f"the form says {f.get('label')}: {v}, the record of {ws.client()} says something else")
        names |= words if key in ("name", "first_name", "last_name") else set()
    if not why and names and name and not (names <= name or name <= names):
        why.append(f"the name in the form ({' '.join(sorted(names))}) is not the one on the record: {r.get('name')}")
    return why + [f"the {guard.WHAT[kind]} of {'the owner' if other == ws.ME else 'client ' + other} stands in the form: {written}"
                  for other, kind, written in guard.strangers("\n".join(typed), ws.client())]


def last_look(doc_id, worker, fields):
    """Directly before the click: the reasons not to send it after all. When there are none, the job gets the mark `sending` in the same
    step, so that no other program can send it too, and from now on it is on a person's list until a confirmation comes."""
    import run_schedule as RS, tracker
    try:
        why = not_theirs(fields)
    except ws.WsError as e:  # the client was deleted while the form was being filled
        return [str(e)]
    with tracker.locked():
        why += stops(doc_id, worker, papers=False, fields=fields)
        if not why:
            d = tracker.load()
            mark = {"at": RS.now_local().isoformat(timespec="seconds"), "by": worker or "apply_form.py", "state": "sending"}
            d[doc_id].update(sending=mark, handoff=tracker.unsure(mark))
            tracker.save(d)
    return why


def note_result(doc_id, rep):
    """What became of the click: applied when it was confirmed, else unsure, and a person must look. -> one sentence."""
    import tracker
    shot = ws.rel(rep["screenshot"]) if rep.get("screenshot") else ""
    with tracker.locked():
        d = tracker.load()
        x = d.get(doc_id)
        if x is None:
            return f"no such doc: {doc_id}"
        if rep["confirmed"]:  # force: whatever happened to the job meanwhile, it was sent
            msg = tracker.transition(d, doc_id, "applied", note=f"submitted via {rep['portal']} form filler", force=True,
                                     fields={"applied_via": rep["portal"], "confirmation": shot})[1]
        else:
            mark = {**(x.get("sending") or {}), "state": "unsure"}
            seen = [*rep["blockers"], *(e["error"] for e in rep["errors"]), *([f"picture: {shot}"] if shot else [])]
            msg = tracker.unsure(mark) + (f" ({'; '.join(seen)})" if seen else "")
            x.update(sending=mark, handoff=msg)
        tracker.save(d)
    return msg


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--id"); ap.add_argument("--url"); ap.add_argument("--resume"); ap.add_argument("--letter")
    ap.add_argument("--company"); ap.add_argument("--profile", help="candidate.json or profile folder (default: tools/profile.py, APPLYJET_PROFILE)")
    ap.add_argument("--submit", action="store_true"); ap.add_argument("--headed", action="store_true")
    ap.add_argument("--wait-human", type=int, default=0); ap.add_argument("--timeout", type=int, default=45)
    ap.add_argument("--worker", default=os.environ.get("APPLYJET_WORKER", ""), metavar="NAME",
                    help="who sends for a client: the name of your claim (default: APPLYJET_WORKER; without a name nothing is sent for a client)")
    ap.add_argument("--json", action="store_true")
    ws.add_arg(ap)
    a = ap.parse_args()
    ws.use(ws.client())  # before tracker, which reads its path when it is imported
    import tracker
    rec, own, worker = None, {}, a.worker
    if a.id:
        d = tracker.load(); rec = d.get(a.id)
        if rec is None:
            print(f"no such doc: {a.id}"); sys.exit(3)
        own = {"url": rec.get("link"), "resume": rec.get("resume"), "letter": rec.get("letter"), "company": rec.get("company")}
    other = [f"--{k}" for k, v in own.items() if getattr(a, k) and getattr(a, k) != v]
    for k, v in own.items():
        setattr(a, k, getattr(a, k) or v)
    if a.submit:
        if not rec:
            print("--submit needs --id so the gates can be checked in the tracker"); sys.exit(6)
        if a.profile and ws.client() != ws.ME:
            other.append("--profile")
        if other:
            why = [f"only what the gates have approved is sent, so not with another {', '.join(other)}: `python tools/applyjet.py set "
                   f"{a.id} link=... resume=...`, then the gates again"]
        else:
            why = stops(a.id, worker)
        if why:
            print(tracker.for_client("NOT SUBMITTING: " + "; ".join(why))); sys.exit(6)
    if not a.url or not portal_of(a.url):
        print(tracker.for_client(f"unsupported portal for {a.url!r}: only Greenhouse, Lever and Ashby forms are automated. "
              "Apply by hand per docs/portal_playbook.md, then `python tools/applyjet.py log <id> applied`.")); sys.exit(3)
    if not a.resume:
        print("no resume: pass --resume or record it with `python tools/applyjet.py build ... --id`"); sys.exit(3)
    a.resume, a.letter = _file(a.resume), a.letter and _file(a.letter)
    if not os.path.exists(a.resume):
        print(f"resume not found: {a.resume}"); sys.exit(3)
    try:
        prof = load_profile(a.profile) if a.profile else load_profile()
    except (FileNotFoundError, ValueError) as e:
        print(e); sys.exit(3)
    try:
        ctx = {"role": (rec or {}).get("role", ""), "source": (rec or {}).get("source", "") + " " + (a.url or ""), "job": world.job_of(rec) if rec else None}
        rep, code = run(a.url, prof, a.resume, a.letter, a.company, a.submit, a.headed, a.wait_human, a.timeout, ctx,
                        lambda fields: last_look(a.id, worker, fields))
    except ValueError as e:
        print(e); sys.exit(3)
    if rep["submitted"]:
        rep["tracker"] = note_result(a.id, rep)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        for f in rep["filled"]:
            print(f"  {'ERR ' if f.get('error') else 'ok  '} {f['label'][:60]:60} {f.get('value', f.get('error', ''))}")
        for u in rep["unknown_required"]:
            print(f"  ??   required, no standard answer: {u[:100]}")
        if rep["confirmed"]:
            print(f"DONE: applied to {a.company} ({rep['portal']}); confirmation {rep.get('screenshot')}")
        elif rep["submitted"]:
            print(f"SUBMITTED but no confirmation page seen. {rep['tracker']}")
        elif rep["blockers"]:
            print(f"WAITING: {', '.join(rep['blockers'])}: a human must handle this at {a.url}")
        elif rep.get("stopped"):
            print(tracker.for_client("NOT SUBMITTING: " + "; ".join(rep["stopped"])))
        elif a.submit:
            print(f"NOT SUBMITTED: the form is not complete; see {rep.get('screenshot')}")
        else:
            print(f"FILLED (dry run, not submitted): screenshot {rep.get('screenshot')}")
    sys.exit(code)


if __name__ == "__main__":
    main()
