"""What the tests of config, connect and ai share: a private folder for every setting, and a web server on this computer.

Import it before any tool: it points every path to a temporary folder, so a test never reads or changes the real tracker,
settings or profile. All people and companies here are made up. No internet, standard library only.
"""
import atexit, collections, contextlib, http.server, io, json, os, shutil, socket, sys, tempfile, threading, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="applyjet_test_")
atexit.register(shutil.rmtree, TMP, True)
at = lambda *p: os.path.join(TMP, *p)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


PERSON = {"name": "Nora Byrne", "headline": "Sales Development", "targets": {"built_in_search": True}, "contact": [
    {"field": "city", "value": "Dublin, Ireland"}, {"field": "phone", "value": "+353 1 555 0100"}, {"field": "email", "value": "nora@example.com"},
    {"field": "linkedin", "value": "linkedin.com/in/example"}, {"field": "website", "value": "example.com"}]}
APPS = {
    "acme-sales-manager": {"company": "Acme Ltd", "role": "Sales Manager", "status": "applied", "date": "2026-12-10", "updated": "2026-12-10",
                           "link": "https://example.com/jobs/1", "location": "Dublin", "source": "LinkedIn", "fit": 80, "notes": "Spoke to Mei."},
    "brightco-account-executive": {"company": "Bright & Co", "role": "Account Executive", "status": "shortlisted", "created": "2026-12-18T09:00:00Z"},
    "cedar-sdr": {"company": "Cédar", "role": "SDR", "status": "rejected", "date": "2026-11-02", "email_date": "2026-11-20", "email_tone": "negative",
                  "email_summary": "They chose someone else.", "contact_name": "Omar Haddad", "contact_email": "omar@example.com"}}

os.makedirs(at("profile"))
for name, text in (("candidate.json", json.dumps(PERSON)), ("facts.md", "# Facts\n\nSold software in Dublin for 3 years.\n")):
    with open(at("profile", name), "w", encoding="utf-8") as f:
        f.write(text)
for v in [v for v in os.environ if v.startswith("APPLYJET_")]:
    del os.environ[v]
os.environ.update(APPLYJET_PROFILE=at("profile"), APPLYJET_DATA=at("applications.json"), APPLYJET_CONFIG=at("config.json"),
                  APPLYJET_CONNECT_STATE=at("connect_state.json"), APPLYJET_SCHEDULE=at("schedule.json"),
                  APPLYJET_CLOUD_CONTROL=at("cloud_control.json"), APPLYJET_JOBS=at("jobs"), APPLYJET_SCORES=at("scores.csv"),
                  APPLYJET_REPORTS=at("reports"), APPLYJET_CONFIRM_DIR=at("confirmations"), APPLYJET_DB=at("applyjet.db"), APPLYJET_CLIENTS=at("clients"), APPLYJET_TODAY="2026-12-20")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import config as C  # noqa: E402
import netcall  # noqa: E402

Request = collections.namedtuple("Request", "method path query headers body")
HANG_UP = "hang up"  # an answer: close the line without a word


class Service:
    """A web server on 127.0.0.1. `play(request)` gives the answers, `script` holds answers that go first. An answer is
    (status, data) or (status, data, headers) or HANG_UP."""

    def __init__(self, play=lambda r: (200, {"id": "1"})):
        self.log, self.script, self.play, outer = [], [], play, self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                form = (self.headers.get("Content-Type") or "").startswith("application/x-www-form-urlencoded")
                url = urllib.parse.urlsplit(self.path)
                r = Request(self.command, url.path, dict(urllib.parse.parse_qsl(url.query)), {k.lower(): v for k, v in self.headers.items()},
                            dict(urllib.parse.parse_qsl(raw.decode())) if form else json.loads(raw) if raw else None)
                outer.log.append(r)
                got = outer.script.pop(0) if outer.script else outer.play(r)
                if got == HANG_UP:
                    self.close_connection = True
                    return self.connection.shutdown(socket.SHUT_RDWR)
                status, data, heads = (*got, {})[:3]
                text = b"" if data is None else data.encode() if isinstance(data, str) else json.dumps(data).encode()
                self.send_response(status)
                for k, v in {"Content-Type": "application/json", "Content-Length": str(len(text)), **heads}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(text)
            do_GET = do_POST = do_PATCH = do_PUT = answer

            def log_message(self, *a):
                pass
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()

    def sent(self, method=None):
        return [r for r in self.log if not method or r.method == method]


class Case(unittest.TestCase):
    """Starts every test with the default settings, three applications, no memory of earlier sends and an own web server."""
    maxDiff = None

    def setUp(self):
        for f in ("config.json", "connect_state.json", "schedule.json", "cloud_control.json", "mail_read.json"):
            if os.path.exists(at(f)):
                os.remove(at(f))
        C.write_json(at("applications.json"), APPS)
        C._memo.clear()
        self.web, self.waits = Service(), []
        self.addCleanup(self.web.close)
        old, netcall.sleep = netcall.sleep, self.waits.append
        self.addCleanup(setattr, netcall, "sleep", old)

    def client(self, cid="nora", **record):
        """Work for a made-up client from here to the end of the test. Returns a function that gives the paths in the folder."""
        home = lambda *p: at("clients", cid, *p)
        shutil.copytree(os.path.join(ROOT, "clients", "demo-nora", "profile"), home("profile"))
        self.addCleanup(shutil.rmtree, at("clients"), True)
        C.write_json(home("client.json"), {"id": cid, "name": "Nora Byrne", "status": "active", "email": "nora@example.com", "phone": "+353 1 555 0100", **record})
        now = C.ws.acting(cid)
        now.__enter__()
        for clear in (C._memo.clear, lambda: now.__exit__(None, None, None)):  # the last one is done first
            self.addCleanup(clear)
        C._memo.clear()
        return home

    def env(self, **values):
        """Environment variables for this test only (None = not set)."""
        for k, v in values.items():
            old = os.environ.get(k)
            self.addCleanup(lambda k=k, old=old: os.environ.pop(k, None) if old is None else os.environ.__setitem__(k, old))
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def run_tool(self, main, *argv):
        """(exit code, what it printed). A message that stops the tool counts as printed. self.err has what went to stderr."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main([str(a) for a in argv]) or 0
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                if isinstance(e.code, str):
                    print(e.code)
        self.err = err.getvalue()
        return code, out.getvalue()
