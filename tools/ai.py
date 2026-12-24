#!/usr/bin/env python3
"""ai.py: run a prompt of ApplyJet with any AI, from the command line.

  python tools/ai.py list                                   the prompts, the AIs, and which one is set up
  python tools/ai.py test                                   one small question: does the set-up work?
  python tools/ai.py models                                 the models this AI offers you
  python tools/ai.py run cover_letter --app acme-sales-manager --out letter.md
  python tools/ai.py run jd_analysis --jd jobs/jd_Acme.txt --out jobs/jd_Acme.json
  python tools/ai.py run follow_up --app acme-sales-manager --set situation="after the first interview"
  python tools/ai.py run humanise --input draft.md
  python tools/ai.py run assistant --ask "Which jobs need a follow-up this week?"

  --show       print the finished text and stop. Nothing is sent: good for another AI, which can answer it itself
  --out FILE   save the answer there (a file that exists is kept, unless you add --force)
  --provider anthropic|openai|google|compatible|paste, --model, --base-url, --key-env    another AI, only for this time

Which AI: Customize > Connections in the dashboard (setting ai.runner, tools/config.py). "compatible" is every address that
works like OpenAI's: Ollama, LM Studio, OpenRouter, Mistral, Groq, DeepSeek, Azure and more. "paste" prints the text, you
put it into any chat and paste the answer back.
The key: only from the environment variable that is named there. It is never saved, printed or asked for.
What the AI gets: the prompt with your changes, your fact sheet, and what the prompt needs of the application (job ad,
resume, projects). It goes to the AI you chose and to nobody else. Left out: address, nationality, work rights and the
standard answers for forms. docs/connections.md has the set-up for each AI.
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.parse

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import config as C  # noqa: E402  first: it chooses the client's files
import tracker  # noqa: E402
import world  # noqa: E402
from netcall import CallError, call, here, host, reason  # noqa: E402

AIS = {
    "anthropic": {"l": "Claude (Anthropic)", "base": "https://api.anthropic.com", "key": "ANTHROPIC_API_KEY", "model": "claude-opus-5-6"},
    "openai": {"l": "ChatGPT (OpenAI)", "base": "https://api.openai.com/v1", "key": "OPENAI_API_KEY", "model": "gpt-6.2-sol"},
    "google": {"l": "Gemini (Google)", "base": "https://generativelanguage.googleapis.com/v1beta", "key": "GEMINI_API_KEY", "model": "gemini-3.8-flash"},
    "compatible": {"l": "Any AI that works like OpenAI's", "base": "", "key": "", "model": ""},
    "paste": {"l": "Copy and paste with any chat", "base": "", "key": "", "model": ""},
}
KEYS = {"api.mistral.ai": "MISTRAL_API_KEY", "api.groq.com": "GROQ_API_KEY", "api.deepseek.com": "DEEPSEEK_API_KEY", "openrouter.ai": "OPENROUTER_API_KEY"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")


class NoAnswer(Exception):
    """The AI was reached, but there is no answer we can use. The text says why."""


def say(text):
    """For the person. Not mixed with the answer, so the answer can go straight into a file or another program."""
    print(text, file=sys.stderr, flush=True)


# --------------------------------------------------------------- the AI --
class Ai:
    """The chosen AI: the dashboard's choice, or what the options say for this time."""

    def __init__(self, a):
        saved = C.cfg("ai").get("runner") or {}
        self.kind = a.provider or saved.get("provider") or ""
        if not self.kind:
            raise C.ConfigError("No AI is chosen yet. Choose one in the dashboard (Customize > Connections), or add for example --provider anthropic. "
                                "--provider paste works with every chat, and --show only prints the text.")
        if self.kind not in AIS:
            raise C.ConfigError(f"There is no AI '{self.kind}'. Choose one of: {', '.join(AIS)}.")
        std = AIS[self.kind]
        # a model or a key that belongs to another AI or another address never goes along
        if saved.get("provider") != self.kind or (a.base_url and self.address(a.base_url) != self.address(saved.get("base_url") or std["base"])):
            saved = {}
        pick = lambda option, k: str(option or saved.get(k) or "").strip()
        self.base = self.address(pick(a.base_url, "base_url") or std["base"])
        self.model = pick(a.model, "model") or std["model"]
        usual = std["key"] if self.base == std["base"] else KEYS.get(host(self.base), "")
        self.key_env = pick(a.key_env, "key_env") or usual
        self.name = std["l"] if self.kind != "compatible" else host(self.base) or std["l"]
        self.azure = host(self.base).endswith(".azure.com")
        if self.kind == "compatible" and not self.base:
            raise C.ConfigError("This kind of AI needs its address: --base-url, or the setting ai.runner.base_url. For Ollama it is http://localhost:11434/v1")
        if self.key_env and (C.looks_secret(self.key_env) or not C.KEY_NAME.match(self.key_env)):
            raise C.ConfigError("The key name is not a NAME such as MISTRAL_API_KEY. Never put the key itself into a setting or a command.")

    def address(self, url):
        url = re.sub(r"/(chat/completions|messages|interactions|models)$", "", str(url or "").strip().rstrip("/"))
        if self.kind == "anthropic":
            return re.sub(r"/v1$", "", url)
        return url + "/v1" if self.kind == "compatible" and url and here(url) and not urllib.parse.urlsplit(url).path else url  # Ollama, LM Studio

    def key(self):
        v = os.environ.get(self.key_env, "").strip() if self.key_env else ""
        if self.key_env and not v:
            raise C.ConfigError(f"The key for {self.name} is missing: the environment variable {self.key_env} is not set here. Set it, or write it into the file .env (docs/connections.md).")
        return v

    def _call(self, method, path, body=None, more=None, timeout=600):
        key = self.key()
        if self.kind == "anthropic":
            head = {"x-api-key": key, "anthropic-version": "2026-10-21"}
        elif self.kind == "google":
            head = {"x-goog-api-key": key, "Api-Revision": "2026-05-20"}
        else:
            head = {"api-key" if self.azure else "Authorization": key if self.azure else "Bearer " + key} if key else {}
        try:
            return call(method, self.base + path, {**head, **(more or {})}, body, secrets=[key], timeout=timeout, tries=4, again=method == "GET",
                        wait=lambda s, why: say(f"{why}. Next try in {round(s)} seconds."))
        except CallError as e:
            tip = {"key": f" The key comes from the environment variable {self.key_env}." if self.key_env else " No key name is set: add --key-env NAME.",
                   "missing": f" Is '{self.model}' the right name? python tools/ai.py models shows the names." if body else "",
                   "unreachable": " Start it first, then try again." if here(self.base) else ""}.get(e.kind, "")
            raise CallError(e.kind, str(e) + tip, e.status, e.data) from None

    def models(self):
        got = self._call("GET", {"anthropic": "/v1/models?limit=100", "google": "/models?pageSize=200"}.get(self.kind, "/models"), timeout=60)
        rows = (got.get("data") or got.get("models") or []) if isinstance(got, dict) else got
        names = [str(x.get("id") or x.get("name") or "") for x in rows if isinstance(x, dict)] if isinstance(rows, list) else []
        return [re.sub(r"^models/", "", n) for n in names if n]

    def choose(self):
        """A model when none is set: the only one there is, else the person has to say."""
        if self.model or self.kind == "paste":
            return
        names = self.models()
        if not names:
            raise NoAnswer(f"{self.name} has no model yet. In Ollama: ollama pull <name>. In LM Studio: load a model.")
        if len(names) > 1:
            raise NoAnswer(f"Which model? {self.name} has {', '.join(names[:12])}{' and more' if len(names) > 12 else ''}. "
                           "Add --model NAME, or save it: python tools/config.py set ai.runner.model NAME")
        self.model = names[0]

    def ask(self, text, effort="", most=0):
        """{"text", "cut" (it stopped before the end), "model", "in", "out" (tokens)}"""
        self.choose()
        if self.kind == "paste":
            return {"text": pasted(text), "cut": False, "model": "", "in": None, "out": None}
        got = {"anthropic": self._claude, "google": self._gemini}.get(self.kind, self._openai)(text, effort, most)
        got["text"] = re.sub(r"\A\s*<think>.*?</think>\s*", "", got["text"], flags=re.S).strip()  # some open models print their thoughts first
        if not got["text"]:
            raise NoAnswer(f"{self.name} sent no text" + (": the limit was reached before the answer began. Try a larger --max-tokens." if got["cut"] else "."))
        return got

    def _claude(self, text, effort, most):
        body = {"model": self.model, "max_tokens": most or 16000, "messages": [{"role": "user", "content": text}]}
        if effort or re.search(r"-5(-\d)?$", self.model):
            body["output_config"] = {"effort": effort or "medium"}
        more = {}
        if re.match(r"claude-(opus-5(-[56])?|sonnet-5-[56]|fable-5-[12])$", self.model):  # another Claude answers when this one may not
            body["fallbacks"], more["anthropic-beta"] = "default", "server-side-fallback-2026-07-01"
        try:
            d = self._call("POST", "/v1/messages", body, more)
        except CallError as e:
            if not (more and e.kind == "refused" and "fallback" in str(e).lower()):
                raise
            del body["fallbacks"]
            d = self._call("POST", "/v1/messages", body)
        d = d if isinstance(d, dict) else {}
        if d.get("stop_reason") == "refusal":
            about = (d.get("stop_details") or {}).get("category")
            raise NoAnswer(f"{self.name} did not want to answer this{f' ({about})' if about else ''}. Check the text of the job ad, then try again.")
        u = d.get("usage") or {}
        return {"text": "".join(b.get("text") or "" for b in d.get("content") or [] if b.get("type") == "text"), "model": d.get("model") or self.model,
                "cut": d.get("stop_reason") in ("max_tokens", "model_context_window_exceeded"), "in": u.get("input_tokens"), "out": u.get("output_tokens")}

    def _openai(self, text, effort, most):
        body = {"model": self.model, "messages": [{"role": "user", "content": text}]}
        if most:
            body["max_completion_tokens" if self.kind == "openai" or self.azure else "max_tokens"] = most
        if effort:
            body["reasoning_effort"] = effort
        d = self._call("POST", "/chat/completions", body)
        d = d if isinstance(d, dict) else {}
        first = (d.get("choices") or [{}])[0]
        m, u = first.get("message") or {}, d.get("usage") or {}
        if m.get("refusal") or first.get("finish_reason") == "content_filter":
            raise NoAnswer(f"{self.name} did not want to answer this" + (f": {m['refusal']}" if m.get("refusal") else ". Check the text of the job ad, then try again."))
        t = m.get("content")
        t = "".join(p.get("text") or "" for p in t if isinstance(p, dict)) if isinstance(t, list) else t or ""
        return {"text": t, "cut": first.get("finish_reason") == "length", "model": d.get("model") or self.model, "in": u.get("prompt_tokens"), "out": u.get("completion_tokens")}

    def _gemini(self, text, effort, most):
        body = {"model": self.model, "input": text, "store": False}  # store: Google must not keep it for later turns
        more = {**({"max_output_tokens": most} if most else {}), **({"thinking_level": effort} if effort else {})}
        d = self._call("POST", "/interactions", {**body, **({"generation_config": more} if more else {})})
        d = d if isinstance(d, dict) else {}
        out = "".join(c.get("text") or "" for s in d.get("steps") or [] if s.get("type") == "model_output" for c in s.get("content") or [] if c.get("type") == "text")
        if d.get("status") in ("failed", "cancelled") or (not out and d.get("errors")):
            raise NoAnswer(f"{self.name} did not answer: {reason(d.get('errors')) or d.get('status')}.")
        u = d.get("usage") or {}
        return {"text": out, "cut": d.get("status") in ("incomplete", "requires_continuation"), "model": d.get("model") or self.model,
                "in": u.get("total_input_tokens"), "out": u.get("total_output_tokens")}


def pasted(text):
    """Any chat, by hand: the text goes out, the answer comes back."""
    print(text, flush=True)
    say("\n" + "-" * 70 + "\nCopy everything above this line into your AI. Then paste its whole answer here,\nand end with a line that only says END.")
    lines = []
    for line in sys.stdin:
        if line.strip() == "END":
            break
        lines.append(line)
    if not "".join(lines).strip():
        raise NoAnswer("Nothing was pasted.")
    return "".join(lines).strip()


# ------------------------------------------- the text: prompt + what is known --
def file_text(name):
    if name == "-":
        return sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    path = C.find(name)
    try:
        if path.lower().endswith(".pdf"):
            import pypdf
            return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(path).pages)
        if path.lower().endswith(".docx"):
            return C.module("ats_hound").read(path)
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        raise C.ConfigError(f"Cannot read {name}: {e.strerror or e}")
    except UnicodeDecodeError:
        raise C.ConfigError(f"{name} is not a text file. Use .md, .txt, .docx or .pdf.")


def kept(name):
    """A file that the tracker names (jobs/jd_x.txt), "" when it is not there."""
    path = os.path.join(C.root(), name) if name else ""
    return file_text(os.path.abspath(path)) if path and os.path.isfile(path) else ""


def section(text, start, end):
    i = text.find("\n" + start)
    j = text.find("\n" + end, i + 1) if i >= 0 else -1
    return "" if i < 0 else text[i:j if j >= 0 else len(text)].strip()


# Parts of profile/facts.md that only application forms need: no AI needs them to write or to judge a job.
PRIVATE = re.compile(r"identity|contact|work rights|work permit|visa|form answers|forms only|open questions", re.I)


def facts():
    speaks = C.module("profile").load().get("languages") or {}
    spoken = world.me()["languages"] if speaks.get("fluent") or world.plan_of().get("languages") else []  # not noted: then nothing is said
    first = [f"{C.author()}" + (f", {value('city')}" if value("city") else ""), "Speaks " + ", ".join(spoken) if spoken else "", speaks.get("skip_rule") or ""]
    keep, on = [". ".join(s.rstrip(".") for s in first if s) + ".", ""], True
    for line in C.facts().split("\n"):
        if re.match(r"#{1,2} ", line):
            on = not PRIVATE.search(line)
        if on and "forms only" not in line.lower():
            keep.append(line)
    return "\n".join(keep).strip()


def projects():
    path = C.module("profile").path("projects_certs.md")
    text = file_text(path) if os.path.exists(path) else ""  # the same two parts as in the dashboard
    return "\n\n".join(p for p in (section(text, "## Pool rules for resumes", "## Project match terms"),
                                   section(text, "### Resume-ready certification lines", "### ")) if p)


def day(v):
    try:
        d = dt.date.fromisoformat(str(v)[:10])
        return f"{d.day} {d:%B %Y}"
    except ValueError:
        return ""


def value(field):
    return next((str(i.get("value") or "").strip() for i in C.cfg("profile").get("contact") or [] if isinstance(i, dict) and i.get("field") == field), "")


def places(x):
    """What goes into {{company}}, {{role}} and the other places of a prompt."""
    met = x.get("status") in ("interview", "offer")
    so_far = ["after an interview" + (f" on {day(x.get('iv_when'))}" if day(x.get("iv_when")) else "") if met else "",
              "they wrote: " + str(x["email_summary"]) if x.get("email_tone") == "positive" and x.get("email_summary") else "",
              "already followed up once" if x.get("followed_up") else ""]
    return {"company": x.get("company"), "role": x.get("role"), "job": x.get("link"), "name": x.get("contact_name"), "applied": day(x.get("date")),
            "situation": "; ".join(s for s in so_far if s),
            "signature": "\n".join(v for v in (C.author(), value("phone"), value("email"), value("linkedin")) if v)}


def fill(text, short, more, pastes, known_facts, answer):
    """The finished text. The same rules as promptText in web/src/js/03_prompts.js: the first word of a place decides."""
    word = lambda s: (re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split() or [""])[0]
    known, queue = {word(k): str(v or "").strip() for k, v in short.items()}, list(pastes)

    def place(m):
        other = re.search(r'\bor\s+"([^"]*)"', m[1])
        w = word(re.sub(r"\bor\s+\".*$", "", m[1]))
        return known.get(w) or (known.get("name") if w == "person" else "") or (other[1] if other else "") or ("link not given" if w == "job" else "not given")
    text = re.sub(r"\{\{([^}]*)\}\}", place, text)
    text = re.sub(r"<<<PASTE[\s\S]*?>>>", lambda m: queue.pop(0) if queue else "(see below)", text)
    have = [f"FACTS ABOUT THE CANDIDATE (the only facts you may use):\n{known_facts}"] if known_facts else []
    have += [f"{k.replace('_', ' ').upper()}:\n{str(v).strip()}" for k, v in [*more.items(), *(("the text to work on", q) for q in queue)] if str(v or "").strip()]
    return ("You are working for ApplyJet. You have no files or tools here: where the instructions name a file such as profile/facts.md, use the text under "
            "WHAT YOU HAVE. Skip steps that save files or run commands.\n\nINSTRUCTIONS:\n" + text.strip()
            + ("\n\nWHAT YOU HAVE:\n" + "\n\n".join(have) if have else "")
            + (f"\n\nANSWER FORMAT (this wins over any other format above):\n{answer}" if answer else ""))


def letter_format():
    name = C.author()
    line = " · ".join(v for v in map(value, ("city", "phone", "email", "linkedin")) if v)
    return (f"Only the letter, nothing before or after it, no headings and no code fences. Line 1: {name}. Line 2: {line}. An empty line, then "
            f"{day(tracker.today())}, an empty line, the greeting, an empty line, then 3 or 4 paragraphs with an empty line between them, 220 to 300 words "
            f"together, an empty line, then \"Best regards,\" and on the next line {name}. No long dashes.")


RESUME_FORMAT = """Only the finished resume in Markdown, nothing before or after it and no code fences. Use these headings in this order, each on its own line: ## Professional Summary, ## Key Skills, ## Professional Experience, ## Selected Projects (only when a project fits this job), ## Education, ## Certifications, and last ## Key Optimizations Summary with 3 to 5 short notes for the candidate: what to confirm and which wishes of the job ad are missing and were not claimed.
Each job: a line with only **the job heading**, then a line Company | Location | Month Year – Month Year, then its lines, each starting with "- ". Every other list also uses "- ". No name and no contact line: they are added later. No long dashes."""
JSON_FORMAT = "JSON only, with exactly the keys above. No code fences. Short sentences in plain words. No long dashes."
MAIL_FORMAT = ('Plain text, no JSON. The first line is "Subject: " and the subject, 3 to 6 words. Then an empty line. Then the email. No brackets to fill in. '
               'If you do not know the name, start with "Hi there,".')
# What goes with a prompt, and an answer the other tools can read. "job!" = it cannot do without a job ad. A prompt that is not in this list (one
# you wrote yourself) gets the job ad and the resume of --app and answers in the format it asks for.
TASKS = {
    "resume": {"give": ("job!", "keywords", "current", "projects"), "answer": lambda: RESUME_FORMAT, "next": "save it as resumes_md/<Company>_v8.md, then: python tools/applyjet.py build <Company>_v8 <Code>"},
    "cover_letter": {"give": ("job!", "resume", "projects", "availability"), "answer": letter_format, "next": "python tools/humanize_check.py {out}, then: python tools/applyjet.py letter {out} <Code>"},
    "jd_analysis": {"paste": ("job!",), "answer": lambda: JSON_FORMAT, "json": True},
    "humanise": {"paste": ("flags", "input!"), "facts": False, "answer": lambda: "The full text again, with every heading and every line, also the ones you did not change. No code fences and nothing before or after it. No long dashes."},
    "inspiration_analysis": {"paste": ("input!",), "facts": False, "answer": lambda: JSON_FORMAT, "json": True},
    "cold_email": {"give": ("job", "availability"), "answer": lambda: MAIL_FORMAT},
    "follow_up": {"give": ("job",), "answer": lambda: MAIL_FORMAT},
    "referral": {"give": ("job",), "json": True},
    "assistant": {"give": ("applications", "ask!")},
}


def application(name):
    """(id, application) for an id, or for a part of it when only one fits."""
    d = tracker.load()
    if name in d:
        return name, d[name]
    near = [k for k, x in d.items() if name.lower() in k.lower() or name.lower() in str(x.get("company") or "").lower()]
    if len(near) == 1:
        say(f"Application: {near[0]}")
        return near[0], d[near[0]]
    raise C.ConfigError(f"There is no application '{name}'." + (f" Did you mean: {', '.join(near[:6])}?" if near else " python tools/tracker.py list shows them."))


def overview():
    """The applications as short lines, for questions about them. No names, mail addresses or notes."""
    rows = [f"{x.get('company')} | {x.get('role')} | {C.column_of(x).get('l')}" + "".join(f" | {l} {x[k]}" for k, l in (("date", "applied"), ("follow_up", "follow up"), ("iv_when", "interview")) if x.get(k))
            for x in sorted(tracker.load().values(), key=lambda x: str(x.get("updated") or x.get("date") or ""), reverse=True)]
    return f"Today is {day(tracker.today())}.\n" + ("\n".join(rows[:300]) or "none yet")


def compose(a):
    """The finished text for `run`, with all that the prompt needs."""
    p = C.item("prompt", a.prompt)
    if not p:
        C.prompt(a.prompt)  # says which prompts there are
    if not p["on"]:
        raise C.ConfigError(f"The prompt {p['id']} is switched off in the dashboard (Customize > Prompts).")
    task = TASKS.get(p["id"], {"give": ("job", "resume")})
    aid, x = application(a.app) if a.app else ("", {})
    texts = [file_text(f).strip() for f in a.input]

    def get(what):
        """One thing a prompt needs. A name with "!" stops with a clear sentence when it is not there."""
        k = what.rstrip("!")
        if k == "job":
            t = file_text(a.jd) if a.jd else x.get("jd") or kept(x.get("jd_file")) or (texts.pop(0) if texts else "")
            miss = "There is no job ad" + (f" for {aid}. Save it first: python tools/applyjet.py jd \"{x.get('link') or '<link>'}\" --id {aid}, or" if aid else ":") + " name a file with --jd."
        elif k == "input":
            t, miss = texts.pop(0) if texts else "", "Which text? Name the file with --input."
        elif k == "resume":
            t, miss = file_text(a.resume) if a.resume else x.get("md") or kept(x.get("resume_md")), ""
        elif k == "current":
            t, miss = file_text(a.resume) if a.resume else "", ""
        elif k == "flags":
            found = C.module("humanize_check").check(texts[0]) if texts else []
            if texts and not found and not a.ask:
                raise NoAnswer("The writing check finds nothing to change, so nothing was sent. Say what you want with --ask.")
            t, miss = "\n".join("- " + f for f in found) or "- (nothing: only do what the candidate asks for)", ""
        elif k == "ask":
            t, miss = a.ask, 'What is the question? Add --ask "..."'
        elif k == "availability":
            forms = C.module("profile").form_answers()
            t, miss = "\n".join(f"{f}: {forms[f]}" for f in ("Start date", "Notice period") if forms.get(f)), ""
        else:
            t, miss = {"projects": projects, "applications": overview, "keywords": lambda: x.get("keywords")}[k](), ""
        t = str(t or "").replace("\r\n", "\n").strip()
        if what.endswith("!") and not t:
            raise C.ConfigError(miss)
        return t.split("## Key Optimizations Summary")[0].strip() if k in ("resume", "current") else t

    names = {"job": "job_ad", "resume": "the_resume_sent_with_it", "current": "current_resume", "projects": "projects_and_certificates",
             "keywords": "job_keywords", "ask": "the_candidate_asks"}
    pastes = [get(k) for k in task.get("paste", ())]
    more = {names.get(k.rstrip("!"), k.rstrip("!")): get(k) for k in task.get("give", ())}
    if p["id"] == "resume":
        more = {"task": "Improve the CURRENT RESUME for this job. Keep what is good in it, change only what helps." if more["current_resume"] else "Write a new resume for this job.", **more}
    if a.ask:
        more["the_candidate_asks"] = a.ask
    short = places(x)
    if not x and (more.get("job_ad") or "job!" in task.get("paste", ())):
        short.update(company="the company in the job ad", role="advertised")
    for pair in a.set:
        k, eq, v = pair.partition("=")
        if not eq or not k.strip():
            raise C.ConfigError(f"--set needs name=value, not '{pair}'.")
        short[k.strip()] = v
    short.setdefault("person", short["name"] or "an employee, name not known")
    answer = task["answer"]() if task.get("answer") else ""
    return fill(p["text"], short, more, [*pastes, *texts], facts() if task.get("facts", True) else "", answer), task


# ------------------------------------------------------------ the answer --
def tidy(pid, text, task):
    """Only the answer: no code fence or chat around it, no long dashes in what a person will send."""
    text = text.replace("\r\n", "\n").strip()
    fence = re.search(r"^```[\w-]*[ \t]*\n(.*?)\n```[ \t]*$", text, re.S | re.M)
    if fence and (task.get("json") or fence.group().strip() == text or (pid == "resume" and "\n## " in "\n" + fence[1])):
        text = fence[1].strip()
    if task.get("json"):
        a, b = text.find("{"), text.rfind("}")
        try:
            return json.dumps(json.loads(text[a:b + 1]), ensure_ascii=False, indent=1)
        except ValueError:
            raise Unreadable("The answer is not valid JSON.", text)
    if pid == "resume":
        i = ("\n" + text).find("\n## ")
        if i < 0 or len(re.findall(r"^## ", text, re.M)) < 3:
            raise Unreadable("The answer is not a full resume.", text)
        text = re.sub(r"(\d{4}|\b(?:Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*)[ \t]*(?:—|--)[ \t]*(?=[A-Z\d])", r"\1 – ", text[i:])
    return re.sub(r"[ \t]*—[ \t]*|[ \t]+--[ \t]+", ", ", text) if pid in TASKS else text


class Unreadable(NoAnswer):
    def __init__(self, why, text):
        super().__init__(why)
        self.text = text


def letter_words(text):
    m = re.search(r"^dear\b.*?\n(.*?)(?:\n\s*(?:(?:best|kind|warm)\s+)?(?:regards|wishes)|\Z)", text, re.S | re.M | re.I)
    return len((m[1] if m else text).split())


# --------------------------------------------------------------- commands --
def run(a):
    text, task = compose(a)
    if a.show:
        print(json.dumps({"ok": True, "text": text}, ensure_ascii=False, indent=1) if a.json else text)
        return 0
    if C.why_not():
        raise C.ConfigError(f"No new work for {C.client()}: {C.why_not()}")
    out = C.find(a.out, new=True) if a.out else ""
    if out and os.path.exists(out) and not a.force:
        raise C.ConfigError(f"{a.out} is there already. Choose another name, or add --force to replace it.")
    ai = Ai(a)
    ai.choose()
    if ai.kind != "paste":
        say(f"Asking {ai.name}, {ai.model} ...")
    t0, got = time.time(), ai.ask(text, a.effort, a.max_tokens)
    if got["cut"]:
        raise Unreadable("The answer stopped before the end, so it was not saved. Try again with a larger --max-tokens.", got["text"])
    answer = tidy(a.prompt, got["text"], task)
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(answer + "\n")
    if a.json:
        print(json.dumps({"ok": True, "provider": ai.kind, "model": got["model"], "tokens": {"in": got["in"], "out": got["out"]},
                          "file": C.rel(out) if out else None, "text": answer}, ensure_ascii=False, indent=1))
    elif not out:
        print(answer)
    used = f", {got['in']} tokens in and {got['out']} out" if got["in"] is not None else ""
    say((f"Saved {C.rel(out)}. " if out else "") + (f"{got['model']}, {time.time() - t0:.0f} seconds{used}." if ai.kind != "paste" else ""))
    if a.prompt == "cover_letter" and not 220 <= letter_words(answer) <= 300:
        say(f"Note: the letter has {letter_words(answer)} words. Good is 220 to 300.")
    if task.get("next") and (out or a.prompt == "resume"):
        say("Next: " + task["next"].format(out=C.rel(out) if out else ""))
    return 0


def test(a):
    ai = Ai(a)
    if ai.kind == "paste":
        print("Nothing to test: you copy the text into your chat yourself.")
        return 0
    t0, got = time.time(), ai.ask("Answer with one word: ready", "low" if ai.kind == "anthropic" else "", 0)
    data = {"ok": True, "provider": ai.kind, "name": ai.name, "model": got["model"], "answer": got["text"][:80]}
    print(json.dumps(data, ensure_ascii=False, indent=1) if a.json else f"OK: {ai.name} answered in {time.time() - t0:.1f} seconds with {got['model']}.")
    return 0


def models(a):
    ai = Ai(a)
    names = [] if ai.kind == "paste" else ai.models()
    print(json.dumps({"ok": True, "provider": ai.kind, "models": names}, indent=1) if a.json else "\n".join(names) or "No models: " + (
        "in a chat you choose the model yourself." if ai.kind == "paste" else f"{ai.name} shows none."))
    return 0


def show_list(a):
    r = C.cfg("ai").get("runner") or {}
    if a.json:
        rows = [{"id": p["id"], "name": p["name"], "on": p["on"], "changed": p["changed"], "needs": [k.rstrip("!") for g in ("paste", "give") for k in TASKS.get(p["id"], {}).get(g, ()) if k.endswith("!")]} for p in C.items("prompt")]
        print(json.dumps({"set": r, "prompts": rows, "providers": {k: {"name": v["l"], "key_env": v["key"], "model": v["model"]} for k, v in AIS.items()}}, ensure_ascii=False, indent=1))
        return 0
    if r.get("provider"):
        ai = Ai(a)
        print(f"Set up: {ai.name}, model {ai.model or 'the only one there'}" + (f", {C.key_state(ai.key_env)}" if ai.kind != "paste" else ""))
    else:
        print("No AI is set up. Customize > Connections in the dashboard, or: python tools/config.py set ai.runner.provider anthropic")
    print("\nPrompts (python tools/ai.py run <id>)")
    for p in C.items("prompt"):
        need = [{"job!": "--app or --jd", "input!": "--input", "ask!": "--ask"}[k] for g in ("paste", "give") for k in TASKS.get(p["id"], {}).get(g, ()) if k.endswith("!")]
        print(f"  {p['id']:<21} " + ("OFF" if not p["on"] else p["name"] + (f"  (needs {', '.join(need)})" if need else "")))
    print("\nAIs (--provider <id>)")
    for k, v in AIS.items():
        print(f"  {k:<11} {v['l']}" + (f", {C.key_state(v['key'])}, usual model {v['model']}" if v["key"] else ""))
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdin, "reconfigure") and not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    both = argparse.ArgumentParser(add_help=False)
    g = both.add_argument_group("another AI, only for this time")
    g.add_argument("--provider", choices=list(AIS), help="default: the setting ai.runner")
    g.add_argument("--model")
    g.add_argument("--base-url", metavar="URL", help="https://..., or http:// on this computer")
    g.add_argument("--key-env", metavar="NAME", help="the environment variable that holds the key, never the key")
    both.add_argument("--json", action="store_true", help="machine-readable output")
    C.add_client(both)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, text in (("list", show_list, "the prompts, the AIs, and what is set up"), ("test", test, "one small question"),
                           ("models", models, "the models this AI offers you"), ("run", run, "run a prompt")):
        s = sub.add_parser(name, help=text, parents=[both])
        s.set_defaults(fn=fn)
    s.add_argument("prompt", help="python tools/ai.py list shows them")
    s.add_argument("--job", "--app", dest="app", default="", metavar="ID", help="fill in this application, its job ad and its resume")
    s.add_argument("--jd", default="", metavar="FILE", help="the job ad (default: the one saved with --app)")
    s.add_argument("--resume", default="", metavar="FILE", help="the resume (default: the one saved with --app)")
    s.add_argument("--input", action="append", default=[], metavar="FILE", help="the text to work on: .md .txt .docx .pdf, - = stdin")
    s.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="fill a place, such as name=Mei or situation=...")
    s.add_argument("--ask", default="", metavar="TEXT", help="your own wish or question")
    s.add_argument("--out", default="", metavar="FILE", help="save the answer")
    s.add_argument("--force", action="store_true", help="replace the file if it is there")
    s.add_argument("--show", action="store_true", help="print the finished text, send nothing")
    s.add_argument("--effort", default="", choices=EFFORTS, help="how long it thinks, for models that know this")
    s.add_argument("--max-tokens", type=int, default=0, metavar="N", help="the longest answer")
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except C.ConfigError as e:
        if not a.json:
            raise
        print(json.dumps({"ok": False, "error": str(e), "kind": "settings"}, ensure_ascii=False, indent=1))
        return 1
    except (NoAnswer, CallError) as e:
        if a.json:
            print(json.dumps({"ok": False, "error": str(e), "kind": getattr(e, "kind", "answer"), **({"text": e.text} if isinstance(e, Unreadable) else {})}, ensure_ascii=False, indent=1))
        else:
            if isinstance(e, Unreadable):
                print(e.text)
            say(f"NOT DONE: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
