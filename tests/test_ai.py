"""Tests of tools/ai.py: every kind of AI against a pretend service on this computer. No real AI is called, nothing is paid.

  python tests/test_ai.py [-v]
"""
import argparse, io, json, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakes import APPS, C, HANG_UP, Case, at, load  # noqa: E402  first: it sets the private folder
import ai as A  # noqa: E402

KEY = "test-key-7f3a91bc44de"  # made up; the tests look for it in every output
LETTER = "Nora Byrne\nDublin, Ireland\n\n20 December 2026\n\nDear Hiring Team,\n\n" + " ".join(["word"] * 230) + "\n\nBest regards,\nNora Byrne"
RESUME = "## Professional Summary\n\nSold software — in Dublin.\n\n## Key Skills\n\n- Sales\n\n## Professional Experience\n\n**Sales Adviser**\nAcme | Dublin | May 2023 — Present\n\n- Sold."
JD = "Acme is hiring a Sales Manager in Dublin. You sell software."


def claude(text="ready", stop="end_turn"):
    """The Messages interface as its documentation describes it: it refuses what a new model does not take."""
    def play(r):
        if r.headers.get("x-api-key") != KEY:
            return 401, {"type": "error", "error": {"type": "authentication_error", "message": f"invalid x-api-key {r.headers.get('x-api-key')}"}}
        if r.headers.get("anthropic-version") != "2026-10-21":
            return 400, {"type": "error", "error": {"type": "invalid_request_error", "message": "anthropic-version: header is required"}}
        if r.path == "/v1/models":
            return 200, {"data": [{"type": "model", "id": "claude-opus-5-6"}, {"type": "model", "id": "claude-haiku-5-5"}], "has_more": False}
        b = r.body
        extra = set(b) - {"model", "max_tokens", "messages", "output_config", "fallbacks"}
        if r.path != "/v1/messages" or extra or not isinstance(b.get("max_tokens"), int):
            return 400, {"type": "error", "error": {"type": "invalid_request_error", "message": f"{extra or 'max_tokens'}: not allowed"}}
        if ("fallbacks" in b) != (r.headers.get("anthropic-beta") == "server-side-fallback-2026-07-01"):
            return 400, {"type": "error", "error": {"type": "invalid_request_error", "message": "fallbacks: needs its beta header"}}
        if not b["model"].startswith("claude-"):
            return 404, {"type": "error", "error": {"type": "not_found_error", "message": f"model: {b['model']}"}}
        content = [] if stop == "refusal" else [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}]
        return 200, {"id": "msg_1", "type": "message", "role": "assistant", "model": b["model"], "content": content, "stop_reason": stop,
                     "stop_details": {"category": "cyber"} if stop == "refusal" else None, "usage": {"input_tokens": 900, "output_tokens": 40}}
    return play


def openai(text="ready", finish="stop", models=("one-model",), key=KEY, strict=True, **message):
    def play(r):
        if key and r.headers.get("authorization") != "Bearer " + key:
            return 401, {"error": {"message": "Incorrect API key provided.", "type": "invalid_request_error", "code": "invalid_api_key"}}
        if r.method == "GET":
            return 200, {"object": "list", "data": [{"id": m, "object": "model"} for m in models]}
        b = r.body
        extra = set(b) - {"model", "messages", "reasoning_effort", "max_completion_tokens" if strict else "max_tokens"}
        if extra:
            return 400, {"error": {"message": f"Unsupported parameter: {sorted(extra)}", "type": "invalid_request_error"}}
        return 200, {"id": "c1", "object": "chat.completion", "model": b["model"], "usage": {"prompt_tokens": 900, "completion_tokens": 40},
                     "choices": [{"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": text, **message}}]}
    return play


def gemini(text="ready", status="completed", errors=None):
    def play(r):
        if r.headers.get("x-goog-api-key") != KEY:
            return 400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}
        if r.method == "GET":
            return 200, {"models": [{"name": "models/gemini-3.8-flash", "displayName": "Gemini 3.8 Flash"}]}
        b = r.body
        if set(b) - {"model", "input", "store", "generation_config"} or b.get("store") is not False or r.headers.get("api-revision") != "2026-05-20":
            return 400, {"error": {"code": 400, "message": "Unknown name in the request", "status": "INVALID_ARGUMENT"}}
        steps = [{"type": "thought", "content": [{"type": "text", "text": "hm"}]}] + ([{"type": "model_output", "content": [{"type": "text", "text": text}]}] if text else [])
        return 200, {"id": "v1_1", "object": "interaction", "model": b["model"], "status": status, "steps": steps, "errors": errors or [],
                     "usage": {"total_input_tokens": 900, "total_output_tokens": 40, "total_tokens": 940}}
    return play


class AiCase(Case):
    def setUp(self):
        super().setUp()
        self.env(TEST_AI_KEY=KEY, ANTHROPIC_API_KEY=None, OPENAI_API_KEY=None, GEMINI_API_KEY=None)
        apps = json.loads(json.dumps(APPS))
        apps["acme-sales-manager"].update(jd=JD, contact_name="Mei Lin")
        C.write_json(at("applications.json"), apps)
        self.kind = "anthropic"

    def write(self, name, text, remove=True):
        with open(at(name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if remove:
            self.addCleanup(lambda: os.path.exists(at(name)) and os.remove(at(name)))
        return at(name)

    def ai(self, *argv, base=None, key="TEST_AI_KEY"):
        """Run the tool against the pretend service."""
        code, out = self.run_tool(A.main, argv[0], *argv[1:], "--provider", self.kind, "--base-url", (base or self.web.url), *(["--key-env", key] if key else []))
        self.assertNotIn(KEY, out + self.err)
        return code, out

    def sent(self):
        return self.web.sent("POST")[-1].body


class Claude(AiCase):
    def test_a_letter_from_the_prompt_to_the_file(self):
        self.web.play = claude(LETTER)
        out = at("letter.md")
        self.addCleanup(lambda: os.path.exists(out) and os.remove(out))
        code, shown = self.ai("run", "cover_letter", "--app", "acme-sales-manager", "--out", out)
        self.assertEqual((code, shown), (0, ""), self.err)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read(), LETTER + "\n")
        b = self.sent()
        self.assertEqual((b["model"], b["max_tokens"], b["output_config"], b["fallbacks"]), ("claude-opus-5-6", 16000, {"effort": "medium"}, "default"))
        text = b["messages"][0]["content"]
        for part in ("for the Sales Manager role at Acme Ltd", JD, "Sold software in Dublin for 3 years.", "Line 1: Nora Byrne.", "20 December 2026"):
            self.assertIn(part, text)
        self.assertIn("applyjet.py letter", self.err)
        self.assertIn("900 tokens in and 40 out", self.err)

    def test_options(self):
        self.web.play = claude("fine")
        self.assertEqual(self.ai("run", "cold_email", "--job", "acme-sales-manager", "--model", "claude-haiku-5-5", "--effort", "low", "--max-tokens", "500")[0], 0)
        b = self.sent()
        self.assertEqual((b["model"], b["output_config"], b["max_tokens"]), ("claude-haiku-5-5", {"effort": "low"}, 500))
        self.assertNotIn("fallbacks", b)  # this model does not take it

    def test_an_address_that_does_not_know_fallbacks(self):
        self.web.script = [(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "fallbacks: Extra inputs are not permitted"}})]
        self.web.play = claude("fine")
        self.assertEqual(self.ai("test")[0], 0, self.err)
        self.assertEqual(["fallbacks" in r.body for r in self.web.sent("POST")], [True, False])

    def test_it_does_not_want_to_answer(self):
        self.web.play = claude(stop="refusal")
        code, out = self.ai("run", "cold_email", "--app", "acme-sales-manager")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("did not want to answer this (cyber)", self.err)

    def test_a_cut_answer_is_shown_but_not_saved(self):
        self.web.play = claude("Dear Hiring", stop="max_tokens")
        code, out = self.ai("run", "cover_letter", "--app", "acme-sales-manager", "--out", at("cut.md"))
        self.assertEqual((code, out.strip()), (1, "Dear Hiring"))
        self.assertFalse(os.path.exists(at("cut.md")))
        self.assertIn("--max-tokens", self.err)

    def test_wrong_key(self):
        self.web.play = claude()
        self.env(TEST_AI_KEY=KEY + "x")
        code, out = self.run_tool(A.main, "test", "--provider", "anthropic", "--base-url", self.web.url, "--key-env", "TEST_AI_KEY", "--json")
        got = json.loads(out)
        self.assertEqual((code, got["ok"], got["kind"]), (1, False, "key"))
        self.assertIn("invalid x-api-key [key]", got["error"])  # the service repeats the key, we do not
        self.assertIn("environment variable TEST_AI_KEY", got["error"])
        self.assertEqual(len(self.web.log), 1)

    def test_busy_then_fine(self):
        self.web.play = claude()
        self.web.script = [(429, {"error": {"message": "rate limit"}}, {"Retry-After": "7"}), (529, {"error": {"message": "Overloaded"}})]
        self.assertEqual(self.ai("test")[0], 0)
        self.assertEqual(self.waits, [7, 4])
        self.assertIn("is busy (429). Next try in 7 seconds.", self.err)

    def test_a_lost_answer_is_not_asked_and_paid_twice(self):
        self.web.script = [HANG_UP]
        self.assertEqual(self.ai("test")[0], 1)
        self.assertEqual(len(self.web.log), 1)

    def test_a_wrong_model_name(self):
        self.web.play = claude()
        self.assertEqual(self.ai("test", "--model", "opus")[0], 1)
        self.assertIn("Is 'opus' the right name? python tools/ai.py models shows the names.", self.err)

    def test_models(self):
        self.web.play = claude()
        self.assertEqual(self.ai("models"), (0, "claude-opus-5-6\nclaude-haiku-5-5\n"))


class OpenAi(AiCase):
    def setUp(self):
        super().setUp()
        self.kind = "openai"

    def ai(self, *argv, **k):
        return super().ai(*argv, base=self.web.url + "/v1", **k)

    def test_a_question(self):
        self.web.play = openai("- Bright & Co: apply")
        code, out = self.ai("run", "assistant", "--ask", "What is next?", "--effort", "low", "--max-tokens", "900")
        self.assertEqual((code, out), (0, "- Bright & Co: apply\n"), self.err)
        r = self.web.sent("POST")[-1]
        self.assertEqual((r.path, r.body["model"], r.body["reasoning_effort"], r.body["max_completion_tokens"]), ("/v1/chat/completions", "gpt-6.2-sol", "low", 900))
        text = r.body["messages"][0]["content"]
        self.assertIn("Acme Ltd | Sales Manager | Applied | applied 2026-12-10", text)
        self.assertIn("THE CANDIDATE ASKS:\nWhat is next?", text)
        self.assertNotIn("omar@example.com", text)  # no mail addresses of other people

    def test_nothing_is_sent_that_was_not_asked_for(self):
        self.web.play = openai("ok")
        self.ai("test")
        self.assertEqual(set(self.sent()), {"model", "messages"})

    def test_no_and_cut(self):
        for play, said in ((openai(None, refusal="I can't help with that."), "did not want to answer this: I can't help with that."),
                           (openai("", finish="content_filter"), "did not want to answer this. Check"), (openai("", finish="length"), "the limit was reached before the answer began"),
                           (openai(""), "sent no text."), (openai("half", finish="length"), "stopped before the end")):
            self.web.play = play
            code, _ = self.ai("run", "cold_email", "--app", "acme-sales-manager")
            self.assertEqual(code, 1)
            self.assertIn(said, self.err)


class Google(AiCase):
    def setUp(self):
        super().setUp()
        self.kind = "google"

    def ai(self, *argv, **k):
        return super().ai(*argv, base=self.web.url + "/v1beta", **k)

    def test_a_job_ad_read(self):
        self.web.play = gemini('```json\n{"company": "Acme", "keywords": ["sales"]}\n```')
        code, out = self.ai("run", "jd_analysis", "--app", "acme-sales-manager", "--effort", "high", "--json")
        got = json.loads(out)
        self.assertEqual((code, json.loads(got["text"]), got["tokens"], got["model"]), (0, {"company": "Acme", "keywords": ["sales"]}, {"in": 900, "out": 40}, "gemini-3.8-flash"))
        r = self.web.sent("POST")[-1]
        self.assertEqual((r.path, r.body["store"], r.body["generation_config"]), ("/v1beta/interactions", False, {"thinking_level": "high"}))
        self.assertIn(JD, r.body["input"])
        self.assertNotIn("<<<PASTE", r.body["input"])

    def test_no_and_cut(self):
        for play, said in ((gemini("", "failed", [{"code": 13, "message": "Internal problem"}]), "did not answer: Internal problem."), (gemini("", "cancelled"), "did not answer: cancelled."),
                           (gemini("half", "incomplete"), "stopped before the end"), (gemini(""), "sent no text.")):
            self.web.play = play
            self.assertEqual(self.ai("run", "cold_email", "--app", "acme-sales-manager")[0], 1)
            self.assertIn(said, self.err)

    def test_models_and_wrong_key(self):
        self.web.play = gemini()
        self.assertEqual(self.ai("models"), (0, "gemini-3.8-flash\n"))
        self.env(TEST_AI_KEY="something-else")
        self.assertEqual(self.ai("test")[0], 1)
        self.assertIn("API key not valid", self.err)


class Compatible(AiCase):
    """Ollama, LM Studio, OpenRouter, Mistral, Groq, DeepSeek, Azure and everything else that speaks like OpenAI."""

    def setUp(self):
        super().setUp()
        self.kind = "compatible"

    def test_a_program_on_this_computer_without_a_key(self):
        self.web.play = openai([{"type": "text", "text": "<think>The user wants...</think>\n\nready"}], key="", strict=False)
        code, out = self.ai("test", "--json", key="")
        self.assertEqual((code, json.loads(out)["model"], json.loads(out)["answer"]), (0, "one-model", "ready"), self.err)
        self.assertEqual([r.path for r in self.web.log], ["/v1/models", "/v1/chat/completions"])  # /v1 is added, the only model is used
        self.assertNotIn("authorization", self.web.log[-1].headers)

    def test_which_model(self):
        self.web.play = openai(models=("small", "large"), strict=False)
        self.assertEqual(self.ai("test")[0], 1)
        self.assertIn("Which model? 127.0.0.1 has small, large.", self.err)
        self.web.play = openai(models=())
        self.assertEqual(self.ai("test")[0], 1)
        self.assertIn("ollama pull", self.err)
        self.web.play = openai(models=("small", "large"), strict=False)
        self.assertEqual(self.ai("test", "--model", "large")[0], 0, self.err)
        self.assertEqual(self.ai("run", "cold_email", "--app", "acme-sales-manager", "--model", "large", "--max-tokens", "50")[0], 0, self.err)
        self.assertEqual(self.sent()["max_tokens"], 50)

    def test_not_running(self):
        self.web.close()
        self.assertEqual(self.ai("test", "--model", "x", key="")[0], 1)
        self.assertIn("No program answers at 127.0.0.1", self.err)
        self.assertIn("Start it first", self.err)

    def test_azure(self):
        seen = {}

        def fake(method, url, headers, body, **k):
            seen.update(url=url, headers=headers, body=body)
            return openai("ready", key="")(argparse.Namespace(method=method, headers={}, body=body))[1]
        with mock.patch.object(A, "call", fake):
            code, _ = self.ai("run", "cold_email", "--app", "acme-sales-manager", "--model", "my-deployment", "--max-tokens", "80", base="https://acme.openai.azure.com/openai/v1/")
        self.assertEqual((code, seen["url"], seen["headers"]), (0, "https://acme.openai.azure.com/openai/v1/chat/completions", {"api-key": KEY}))
        self.assertEqual((seen["body"]["model"], seen["body"]["max_completion_tokens"]), ("my-deployment", 80))


class Paste(AiCase):
    def test_any_chat(self):
        with mock.patch.object(sys, "stdin", io.StringIO("Subject: hello there you\n\nHi Mei,\nEND\nnot this\n")):
            code, out = self.run_tool(A.main, "run", "cold_email", "--app", "acme-sales-manager", "--provider", "paste", "--out", at("mail.txt"))
        self.assertEqual(code, 0, self.err)
        self.assertIn("INSTRUCTIONS:", out)
        with open(at("mail.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "Subject: hello there you\n\nHi Mei,\n")
        os.remove(at("mail.txt"))
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            self.assertEqual(self.run_tool(A.main, "run", "cold_email", "--provider", "paste")[0], 1)
        self.assertIn("Nothing was pasted", self.err)
        self.assertEqual(self.run_tool(A.main, "test", "--provider", "paste")[0], 0)


class SetUp(AiCase):
    """Which AI, which address, which key."""

    def plain(self, *argv):
        code, out = self.run_tool(A.main, *argv)
        self.assertNotIn(KEY, out + self.err)
        return code, out

    def runner(self, **r):
        C.save("ai", {"runner": r})

    def test_nothing_chosen(self):
        code, out = self.plain("run", "cold_email", "--app", "acme-sales-manager")
        self.assertEqual(code, 1)
        self.assertIn("No AI is chosen yet", out)
        code, out = self.plain("list")
        self.assertEqual(code, 0)
        self.assertIn("No AI is set up", out)
        self.assertIn("cover_letter          Tailored cover letter  (needs --app or --jd)", out)

    def test_the_choice_of_the_dashboard(self):
        self.web.play = openai("ready", strict=False)
        self.runner(provider="compatible", base_url=self.web.url + "/v1", model="my-model", key_env="TEST_AI_KEY")
        code, out = self.plain("test")
        self.assertEqual(code, 0, self.err)
        self.assertIn("with my-model", out)
        self.assertIn("Set up: 127.0.0.1, model my-model, key TEST_AI_KEY is set", self.plain("list")[1])

    def test_a_key_never_goes_to_another_address(self):
        self.runner(provider="compatible", base_url="https://api.example.com/v1", model="my-model", key_env="TEST_AI_KEY")
        self.web.play = openai("ready", key="", strict=False)
        self.assertEqual(self.plain("test", "--base-url", self.web.url)[0], 0, self.err)
        self.assertTrue(self.web.log and all("authorization" not in r.headers for r in self.web.log))
        self.assertEqual(self.sent()["model"], "one-model")  # nor the model name of the other one
        self.env(ANTHROPIC_API_KEY=KEY)
        self.web.play = claude()
        self.assertEqual(self.plain("test", "--provider", "anthropic", "--base-url", self.web.url)[0], 1)
        self.assertIn("No key name is set", self.err)
        self.assertEqual(self.web.log[-1].headers.get("x-api-key"), "")

    def test_the_usual_key_at_the_usual_address(self):
        self.web.play = claude()
        self.env(ANTHROPIC_API_KEY=KEY)
        with mock.patch.dict(A.AIS["anthropic"], base=self.web.url):
            self.assertEqual(self.plain("test", "--provider", "anthropic")[0], 0, self.err)
            self.env(ANTHROPIC_API_KEY=None)
            code, out = self.plain("test", "--provider", "anthropic")
        self.assertEqual(code, 1)
        self.assertIn("the environment variable ANTHROPIC_API_KEY is not set here", out)
        for url, name in (("https://api.mistral.ai/v1", "MISTRAL_API_KEY"), ("https://api.groq.com/openai/v1", "GROQ_API_KEY"), ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY")):
            self.env(**{name: None})
            self.assertIn(name + " is not set here", self.plain("test", "--provider", "compatible", "--base-url", url)[1])

    def test_a_key_in_the_wrong_place(self):
        code, out = self.plain("test", "--provider", "openai", "--key-env", KEY)
        self.assertEqual(code, 1)
        self.assertIn("Never put the key itself", out)

    def test_addresses(self):
        self.assertIn("needs its address", self.plain("test", "--provider", "compatible")[1])
        self.assertEqual(self.plain("test", "--provider", "compatible", "--base-url", "http://ai.example.com/v1", "--model", "x")[0], 1)
        self.assertIn("is not an address that starts with https://", self.err)
        ns = lambda kind, url: argparse.Namespace(provider=kind, base_url=url, model="", key_env="")
        for kind, url, want in (("compatible", "http://localhost:11434", "http://localhost:11434/v1"), ("compatible", "https://api.deepseek.com/", "https://api.deepseek.com"),
                                ("compatible", "https://openrouter.ai/api/v1/chat/completions", "https://openrouter.ai/api/v1"), ("anthropic", "https://api.anthropic.com/v1/", "https://api.anthropic.com"),
                                ("google", "", "https://generativelanguage.googleapis.com/v1beta")):
            self.assertEqual(A.Ai(ns(kind, url)).base, want)


class Text(AiCase):
    """What an AI gets to read, and what is taken from its answer."""

    def show(self, *argv):
        code, out = self.run_tool(A.main, "run", *argv, "--show")
        self.assertEqual(code, 0, out + self.err)
        return out

    def test_every_prompt_is_filled_in(self):
        draft = self.write("draft.md", "We leverage synergy — daily.")
        for p in C.items("prompt"):
            more = {"humanise": ["--input", draft], "inspiration_analysis": ["--input", draft], "assistant": ["--ask", "Hi?"]}.get(p["id"], [])
            text = self.show(p["id"], "--app", "acme-sales-manager", *more)
            self.assertNotIn("{{", text, p["id"])
            self.assertNotIn("<<<PASTE", text, p["id"])
            self.assertIn("INSTRUCTIONS:", text)
        self.assertEqual(self.web.log, [])

    def test_places(self):
        fill = lambda t, **k: A.fill(t, k, {}, [], "", "").split("INSTRUCTIONS:\n")[1]
        self.assertEqual(fill('To {{name or "the recruiter"}} at {{company}} ({{job link}})', company="Acme"), "To the recruiter at Acme (link not given)")
        self.assertEqual(fill('To {{name or "the recruiter"}}, {{Company name}}: {{salary}}', name="Mei", company="Acme"), "To Mei, Acme: not given")
        self.assertEqual(fill("{{person name (headline)}}", person="Mei Lin (Recruiter)"), "Mei Lin (Recruiter)")
        self.assertEqual(fill("{{person name (headline)}}", name="Mei Lin"), "Mei Lin")
        self.assertIn("to an employee, name not known at Bright & Co", self.show("referral", "--app", "bright"))
        self.assertIn("to Omar at Bright & Co", self.show("referral", "--app", "bright", "--set", "name=Omar"))
        text = A.fill("A <<<PASTE one>>> B <<<PASTE\ntwo>>>", {}, {"job_ad": "x", "empty": ""}, ["1", "2", "3"], "Facts here", "JSON only")
        self.assertIn("A 1 B 2\n\nWHAT YOU HAVE:\nFACTS ABOUT THE CANDIDATE (the only facts you may use):\nFacts here\n\nJOB AD:\nx\n\nTHE TEXT TO WORK ON:\n3\n\nANSWER FORMAT", text)
        self.assertNotIn("EMPTY", text)

    def test_the_story_so_far(self):
        d = load(at("applications.json"))
        d["acme-sales-manager"].update(status="interview", iv_when="2026-12-15T10:00", followed_up=True, email_tone="positive", email_summary="They liked the call.")
        C.write_json(at("applications.json"), d)
        text = self.show("follow_up", "--app", "acme")  # a part of the id is enough when only one fits
        self.assertIn("Where things stand: after an interview on 15 December 2026; they wrote: They liked the call.; already followed up once. Applied on: 10 December 2026.", text)
        self.assertIn("to Mei Lin at Acme Ltd", text)
        self.assertIn("Nora Byrne\n+353 1 555 0100\nnora@example.com", text)
        self.assertIn("Where things stand: she called me", self.show("follow_up", "--app", "acme", "--set", "situation=she called me"))
        self.assertIn('after applying, with no reply yet', self.show("follow_up", "--app", "bright"))

    def test_form_answers_stay_here(self):
        facts = "# Candidate facts\n\n## Identity and contact\n\n- Address: 1 Secret Street\n\n## Work rights (forms only)\n\n- Visa until 2030\n\n## Experience\n\n- Sold software.\n- Driving licence (forms only)\n\n## Standard form answers\n\n- Gender: x\n"
        with open(at("profile", "facts.md"), encoding="utf-8") as f:
            before = f.read()
        self.addCleanup(self.write, "profile/facts.md", before, False)
        self.write("profile/facts.md", facts, False)
        text = self.show("cover_letter", "--app", "acme-sales-manager")
        self.assertIn("- Sold software.", text)
        for private in ("Secret Street", "Visa until", "Driving licence", "Gender"):
            self.assertNotIn(private, text)

    def test_changes_from_the_dashboard(self):
        C.save("prompt.cold_email", {"text": "Say hello to {{company}} in Irish."})
        self.assertIn("INSTRUCTIONS:\nSay hello to Acme Ltd in Irish.", self.show("cold_email", "--app", "acme"))
        C.save("prompt.thank_you", {"name": "Thank you", "text": "Thank {{name}} for the call."})
        text = self.show("thank_you", "--app", "acme")
        self.assertIn("Thank Mei Lin for the call.", text)
        self.assertIn("JOB AD:\n" + JD, text)
        C.save("prompt.referral", {"on": False})
        code, out = self.run_tool(A.main, "run", "referral", "--show")
        self.assertEqual(code, 1)
        self.assertIn("is switched off in the dashboard", out)

    def test_missing_things_are_named(self):
        for argv, said in ((["cover_letter", "--app", "bright"], 'There is no job ad for brightco-account-executive. Save it first: python tools/applyjet.py jd "<link>" --id brightco'),
                           (["cover_letter"], "There is no job ad: name a file with --jd."), (["humanise"], "Name the file with --input"), (["assistant"], "What is the question?"),
                           (["nothing"], "There is no prompt 'nothing'. Prompts: assistant"), (["cold_email", "--app", "zzz"], "There is no application 'zzz'"),
                           (["cold_email", "--app", "e"], "Did you mean: acme-sales-manager, brightco-account-executive, cedar-sdr?"), (["cold_email", "--set", "x"], "--set needs name=value"),
                           (["humanise", "--input", at("no.md")], "Cannot read")):
            code, out = self.run_tool(A.main, "run", *argv, "--show")
            self.assertEqual(code, 1, argv)
            self.assertIn(said, out)

    def test_the_writing_check_goes_along(self):
        text = self.show("humanise", "--input", self.write("draft.md", "We leverage synergy daily."))
        self.assertIn('- AI-sounding word "leverag" x1', text)
        self.assertIn("We leverage synergy daily.", text)
        self.assertNotIn("FACTS ABOUT", text)
        clean = self.write("clean.md", "Sold software to small shops.")
        self.assertEqual(self.run_tool(A.main, "run", "humanise", "--input", clean, "--show")[0], 1)
        self.assertIn("finds nothing to change", self.err)
        self.assertIn("Shorter, please", self.show("humanise", "--input", clean, "--ask", "Shorter, please"))

    def test_other_files(self):
        import docx
        d = docx.Document()
        d.add_paragraph("Grew sales by 20%.")
        d.save(at("cv.docx"))
        self.assertIn("Grew sales by 20%.", self.show("inspiration_analysis", "--input", at("cv.docx")))
        with open(at("photo.md"), "wb") as f:
            f.write(b"\xff\xfe\x00\x81")
        code, out = self.run_tool(A.main, "run", "humanise", "--input", at("photo.md"), "--show")
        self.assertEqual(code, 1)
        self.assertIn("is not a text file", out)
        jd = self.write("ad.txt", "A role in Cork.")
        text = self.show("resume", "--jd", jd, "--resume", self.write("old.md", "## Summary\nold\n## Key Optimizations Summary\nsecret note"))
        self.assertIn("Improve the CURRENT RESUME", text)
        self.assertIn("JOB AD:\nA role in Cork.", text)
        self.assertNotIn("secret note", text)
        self.assertIn("for the advertised role at the company in the job ad", self.show("cover_letter", "--jd", jd))

    def test_a_resume_is_cleaned(self):
        self.web.play = claude("Here is your resume:\n\n```markdown\n" + RESUME + "\n```\n\nLet me know!")
        code, out = self.ai("run", "resume", "--app", "acme")
        self.assertEqual(code, 0, self.err)
        self.assertTrue(out.startswith("## Professional Summary\n\nSold software, in Dublin."), out[:80])
        self.assertIn("May 2023 – Present", out)
        self.assertNotIn("Let me know", out)
        self.web.play = claude("I cannot do this without the job ad.")
        code, out = self.ai("run", "resume", "--app", "acme", "--out", at("r.md"))
        self.assertEqual((code, out.strip()), (1, "I cannot do this without the job ad."))
        self.assertFalse(os.path.exists(at("r.md")))

    def test_json_that_is_none(self):
        self.web.play = claude("Sure! Here it is: company Acme")
        code, out = self.ai("run", "jd_analysis", "--app", "acme", "--json")
        got = json.loads(out)
        self.assertEqual((code, got["ok"], got["text"]), (1, False, "Sure! Here it is: company Acme"))

    def test_a_file_is_not_replaced_by_accident(self):
        self.web.play = claude(LETTER)
        old = self.write("mine.md", "my own words")
        code, out = self.ai("run", "cover_letter", "--app", "acme", "--out", old)
        self.assertEqual((code, self.web.log), (1, []))  # said before anything is sent or paid
        self.assertIn("is there already", out)
        self.assertEqual(self.ai("run", "cover_letter", "--app", "acme", "--out", old, "--force")[0], 0, self.err)

    def test_the_length_of_a_letter(self):
        self.assertEqual(A.letter_words(LETTER), 230)
        self.web.play = claude("Dear Mei,\n\nToo short.\n\nBest regards,\nNora Byrne")
        self.assertEqual(self.ai("run", "cover_letter", "--app", "acme")[0], 0)
        self.assertIn("the letter has 2 words. Good is 220 to 300.", self.err)


if __name__ == "__main__":
    unittest.main()
