"""netcall.py: one call to a web API, JSON in and JSON out. For tools/connect.py and tools/ai.py; standard library only.

  from netcall import call, CallError
  data = call("POST", "https://api.site.com/deals", {"Authorization": "Bearer " + key}, {"name": "x"}, secrets=[key])

What it takes care of
  - only https, or http to a program on this computer (Ollama, LM Studio, n8n)
  - a redirect is never followed, so a key cannot travel to another address
  - busy (429) or broken (5xx) on the other side: it waits as long as asked (Retry-After), else 2, 4, 8, 16 seconds
  - an answer that got lost: tried again only with again=True. With again=False the caller decides, because the record may
    have been made although nobody told us
  - errors in plain words and without the key. CallError.kind is one of
      address      not an https address, or it wants to send us somewhere else
      unreachable  nothing was sent: no internet, a wrong address, not allowed from here, a program that is not running
      lost         sent, but no answer came back
      key          401 or 403: the key is missing, wrong or not allowed to do this
      missing      404 or 410: there is nothing at this address
      busy         still busy after all tries, or it asks for a longer pause than LONGEST
      broken       5xx after all tries
      refused      any other 4xx: something in the request is wrong, the text says what
"""
import datetime as dt, email.utils, http.client, json, socket, ssl, time, urllib.error, urllib.parse, urllib.request

LONGEST = 60        # seconds: the longest pause before the next try
sleep = time.sleep  # the tests put something faster here


class CallError(Exception):
    def __init__(self, kind, text, status=0, data=None):
        super().__init__(text)
        self.kind, self.status, self.data = kind, status, data


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_open = urllib.request.build_opener(_Stay).open


def host(url):
    try:
        return urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return ""


def here(url):
    """Is it a program on this computer?"""
    return host(url) in ("localhost", "127.0.0.1", "::1")


def check_address(url):
    ok = isinstance(url, str) and url.isprintable() and " " not in url and host(url)
    if not ok or not (url.startswith("https://") or (url.startswith("http://") and here(url))):
        raise CallError("address", f"'{host(url) or str(url)[:40]}' is not an address that starts with https://"
                        + (" (http:// is only for a program on this computer)" if str(url).startswith("http://") else "") + ".")


def clean(text, secrets=()):
    """The text on one line, with every key taken out."""
    text = " ".join(str(text).split())
    for s in sorted((s for s in secrets if s and len(s) > 3), key=len, reverse=True):
        text = text.replace(s, "[key]").replace(urllib.parse.quote(s, safe=""), "[key]")
    return text


def reason(data):
    """The sentence in an error answer, wherever the service puts it."""
    if isinstance(data, list):
        return next((r for r in map(reason, data) if r), "")
    if isinstance(data, str):
        return "" if data.lstrip().startswith("<") else data
    if not isinstance(data, dict):
        return ""
    for k in ("message", "error_description", "error_message", "detail", "title", "error", "errors", "data", "msg"):
        said = reason(data.get(k))
        if said:
            about = data.get("details") if isinstance(data.get("details"), dict) else {}  # Zoho: which field it means
            return said + (f" ({about['api_name']})" if about.get("api_name") else "")
    return ""


def _data(raw):
    """JSON when it is JSON, else the text itself."""
    text = raw.decode("utf-8", "replace").strip()
    try:
        return json.loads(text) if text else {}
    except ValueError:
        return text


def _asked(headers):
    """The pause the service asks for, in seconds, or None."""
    v = (headers.get("Retry-After") or "").strip() if headers else ""
    try:
        return max(0.0, float(v))
    except ValueError:
        pass
    try:
        return max(0.0, (email.utils.parsedate_to_datetime(v) - dt.datetime.now(dt.timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return None


def call(method, url, headers=None, body=None, form=None, secrets=(), timeout=60, tries=5, again=True, wait=None):
    """The answer as Python data (text when it is not JSON, {} when it is empty), or CallError.
    wait(seconds, why) is called before every pause, so the caller can tell the person."""
    check_address(url)
    who, url = host(url), urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")  # letters such as é need this
    head = {"Accept": "application/json", "User-Agent": "ApplyJet", **{k: str(v) for k, v in (headers or {}).items()}}
    data = None
    if form is not None:
        data, head["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif body is not None:
        data, head["Content-Type"] = json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json"
    for n in range(1, tries + 1):
        last, pause = n == tries, min(LONGEST, 2 ** n)
        try:
            with _open(urllib.request.Request(url, data, head, method=method), timeout=timeout) as r:
                return _data(r.read())
        except urllib.error.HTTPError as e:
            status, asked = e.code, _asked(e.headers)
            try:
                got = _data(e.read())
            except (OSError, http.client.HTTPException):
                got = {}
            said = clean(reason(got), secrets)[:400]
            tail = f": {said}" if said else "."
            if status == 504 and not again:
                raise CallError("lost", f"{who} took too long and sent no result (504).", status, got)
            if status in (429, 529) or status >= 500:
                kind, why = ("busy", f"{who} is busy ({status})") if status in (429, 529) else ("broken", f"{who} has a problem ({status})")
                if asked is not None and asked > LONGEST:
                    raise CallError(kind, f"{why} and asks to wait {round(asked / 60) or 1} minutes{tail}", status, got)
                if last:
                    raise CallError(kind, f"{why}, also after {n} tries{tail}", status, got)
                pause, note = pause if asked is None else asked, why
            elif 300 <= status < 400:
                to = host(e.headers.get("Location") or "")
                raise CallError("address", f"{who} wants to send us to {to or 'another page'} ({status}). For safety that is not followed: use the final address.", status, got)
            elif status in (401, 403):
                raise CallError("key", f"{who} does not accept the key, or the key may not do this ({status}){tail}", status, got)
            elif status in (404, 410):
                raise CallError("missing", f"{who} has nothing at this address ({status}){tail}", status, got)
            else:
                raise CallError("refused", f"{who} said no ({status}){tail}", status, got)
        except urllib.error.URLError as e:  # it could not even be sent
            why = clean(e.reason, secrets)[:200]
            if isinstance(e.reason, ConnectionRefusedError) and here(url):
                raise CallError("unreachable", f"No program answers at {urllib.parse.urlsplit(url).netloc}. Is it running?")
            if isinstance(e.reason, ssl.SSLCertVerificationError):
                raise CallError("unreachable", f"{who} has no valid certificate, so nothing was sent ({why}).")
            if n >= min(3, tries) or "Tunnel connection failed" in why:
                raise CallError("unreachable", f"{who} cannot be reached from here ({why}). No internet, a wrong address, or this computer or cloud may not call it.")
            note = f"{who} cannot be reached"
        except (socket.timeout, OSError, http.client.HTTPException) as e:  # sent, but the answer did not come
            why = "no answer in time" if isinstance(e, socket.timeout) else clean(e, secrets)[:120] or type(e).__name__
            if last or not again:
                raise CallError("lost", f"{who} did not answer ({why}).")
            note = f"{who} did not answer"
        except (ValueError, UnicodeError):  # the text of this error would show the key
            raise CallError("key", "The key has a character in it that cannot be sent. Copy it again.") from None
        if wait:
            wait(pause, note)
        sleep(pause)
