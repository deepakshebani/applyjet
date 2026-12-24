#!/usr/bin/env python3
"""world.py: places, way of working, right to work, visa, languages and pay. Every rule about them is in this file only.

  python tools/world.py place "Hybrid, Berlin"             what ApplyJet reads in the text of a place
  python tools/world.py me                                 the settings that count: places, way, right to work, languages, lowest pay
  python tools/world.py check --id <id> [--send]           does this job fit? exit 0 = yes, 1 = no; with --send 0 only when it may be sent.
                                                           Also prints the paper (A4 or Letter) and if "Open to relocation" may be said
  python tools/world.py form --id <id> "<question>"        the answer to a question of a form about the right to work, a sponsor,
                                                           citizenship or moving; no answer means: leave it to the person
  All with --json and --client <id>.

In Python (from tools/): import world
  world.place_of("Munich, Germany")   [{cc, st, city, area, label, maybe, text}]. maybe is not empty: several places are meant (not clear);
                                      [] : no place is said. cc: country, st: state, area: EMEA and so on, without: countries taken out of it
  world.inside(a, b), touches(a, b)   places or their labels
  world.me("nora")                    all settings of one person (the owner: "me"), never a value of somebody else
  world.job_of(row)                   {title, location, text} of an application
  world.fits(job, me)                 {ok, send, why, marks, way, remote_in, works_in, step}: ok = keep it, send = a program may send it
  world.fits_place(job, me)           {ok, why, clear}: only way and place, for a search that has no posting yet
  world.form_answer(question, job, me), form_stops(fields, job, me), paper(job, me), relocates(job, me), search_at(me)
  world.settle(doc, home), old_fields(places, way, home)   the plan with places and way <-> its old fields locations and remote_ok
  world.land_code("Berlin, Germany")  "DE": the field country of an application

The list of places is config/places.json. Nothing here uses the internet. The cases of tests/fixtures/world.json hold for these
functions and for the dashboard (web/src/js/05_places.js). The note of a right to work is for the person only: only me() gives it.
"""
import argparse, contextlib, functools, html, json, os, re, sys, unicodedata

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

WAYS = ("onsite", "hybrid", "remote")                      # of a job
CHOICES = {"way": ("any", "onsite", "remote"), "visa": ("all", "may_work", "sponsor")}  # in the settings
PERIODS = {"year": 1, "month": 12, "week": 52, "day": 260, "hour": 2080}                # so many in a year
MOST = {"places": 12, "remote_from": 12, "languages": 12, "rights": 60, "note": 200}

with open(os.path.join(ROOT, "config", "places.json"), encoding="utf-8") as _f:
    LIST = json.load(_f)
LANDS, AREAS, LANGS, SAME = LIST["lands"], LIST["areas"], LIST["langs"], LIST["same"]


# ------------------------------------------------------------------ words --
_LETTERS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ı": "i", "ß": "ss", "æ": "ae", "Æ": "Ae",
                          "œ": "oe", "Œ": "Oe", "þ": "th", "Þ": "Th", "ð": "d", "Ð": "D", **{c: "" for c in "'`´’‘ʻʼ"}})
_TOKEN = re.compile(r"[^\W_]+|[;|/\n•·+]|&|[,()\[\]:.!?–—]|(?<=\s)-(?=\s)")


def _plain(text):
    """The text without accents and apostrophes. Capitals stay; U.S. is US."""
    text = unicodedata.normalize("NFKD", str(text or "").translate(_LETTERS))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\b(?:[A-Za-z]\.){2,}", lambda m: m[0].replace(".", "") + " ", text)


def fold(text):
    """The form in which names are compared: small letters, no accents, "&" is "and", without "the", "saint" is "st"."""
    return " ".join(w for w, *_ in _words(text) if w not in _SEP)


_SEP = {";", "|", "/", "\n", "•", "·", "+", ",", "(", ")", ":"}   # between pieces, and between the parts of one piece
_HARD = {";", "|", "/", "\n", "•", "·", "+"}


@functools.lru_cache(maxsize=4096)
def _words(text):
    """[(word in small letters, as written, all capitals, starts with a capital)]; signs between words are (sign, sign, False, False)."""
    out, text = [], _plain(text)
    for m in _TOKEN.finditer(text):
        w = m[0]
        if w == "&":
            w = "and"
        if not w[0].isalnum():
            if w == "." and out and len(out[-1][0]) < 4:   # St. Louis, Co. Cork
                continue
            w = {"[": "(", "]": ")"}.get(w, w if w in "();|/\n•·+:" else ",")
            out.append((w, w, False, False))
            continue
        low = w.lower()
        if low != "the":
            out.append(("st" if low == "saint" else low, w, w.isupper() and w.isalpha(), w[0].isupper()))
    return tuple(out)


# ------------------------------------------------------- the list of names --
_NAMES, _COMMA, _LOUD, _CODES = {}, set(), set(), {}      # name: [(kind, cc, st, town or area)], names with a comma, names in capitals only, codes


def _learn(name, meaning):
    toks = _words(name)
    key = " ".join(w for w, *_ in toks if w not in _SEP)
    if any(w in _SEP for w, *_ in toks):
        _COMMA.add(key)
    if len(key) < 4 and name.isupper():                    # US, UK, NYC; Zug is a town
        _LOUD.add(key)
    row = _NAMES.setdefault(key, [])
    if meaning not in row:
        row.append(meaning)


def _town(text):
    names, _, st = text.partition("@")
    return names.split("|"), st


for _cc, _l in LANDS.items():
    _CODES.setdefault(_cc, []).append(("L", _cc, "", ""))
    for _n in [_l["n"], *_l.get("a", [])]:
        _learn(_n, ("L", _cc, "", ""))
    for _st, _n in _l.get("st", {}).items():
        _CODES.setdefault(_st, []).append(("S", _cc, _st, ""))
        for _x in (_n, _n + " State", "State of " + _n):
            _learn(_x, ("S", _cc, _st, ""))
    for _t in _l.get("city", []):
        _ns, _st = _town(_t)
        for _n in _ns:
            _learn(_n, ("T", _cc, _st, _ns[0]))
for _code, _a in AREAS.items():
    for _n in [_a["n"], *_a.get("a", [])]:
        _learn(_n, ("A", "", "", _code))
_LONGEST = 5
# states whose name is a small town of another country too: behind the name of a town the state is meant
_FAR = {k for k, v in _NAMES.items() if SAME.get(k, "").count("-") and any(m[0] == "S" for m in v) and not {m[1] for m in v if m[0] == "S"} & {m[1] for m in v if m[0] == "T"}}


@functools.lru_cache(maxsize=None)
def _codes_in(area):
    """The countries of an area."""
    out = set()
    for x in AREAS[area]["in"]:
        out |= {cc for cc, l in LANDS.items() if x in ("@all", "@" + l["cont"])} if x[0] == "@" else {x}
    return frozenset(out)


# ----------------------------------------------------------------- reading --
_WAY_WORDS = {"remote": "remote", "remotely": "remote", "wfh": "remote", "work from home": "remote", "working from home": "remote",
              "home office": "remote", "home based": "remote", "homebased": "remote", "from home": "remote", "telecommute": "remote",
              "teleworking": "remote", "hybrid": "hybrid", "hybrid remote": "hybrid", "remote hybrid": "hybrid", "onsite": "onsite", "on site": "onsite",
              "in office": "onsite", "in person": "onsite", "office based": "onsite"}
_FILL = set("""office offices fully full only greater metropolitan metro area areas region regions based location locations position positions role
 job jobs hq headquarters headquarter head time timezone timezones zone zones hours part permanent temporary contract country countries city town
 work working from in at of to for within across near around we our us you it is are be must with on by a an any all team teams join home
 anywhere other others another various multiple several different nationwide countrywide flexible flexibility tbd tba tbc na not specified unspecified
 available many open preferred preferably either both or and but no candidates applicants people eligible reside live living located hub site sites
 between plus possible optional choice your this that new global international est pst cst mst edt pdt cdt mdt gmt utc bst cet cest eet""".split())
_STREET = {"road", "rd", "street", "avenue", "ave", "lane", "boulevard", "blvd", "drive", "quay", "square", "terrace"}   # Dublin Road is no place in Dublin
_OUT = {"excluding", "except", "excludes", "exclude", "excl", "without", "outside"}


class _Piece:
    """One part of the text of a place: what it says about the way of working, and its places."""

    def __init__(self, sep):
        self.sep, self.ways, self.places, self.out, self.words = sep, [], [], [], []


def _place(cc="", st="", city="", area="", text="", without=(), maybe=(), label=""):
    p = {"cc": cc, "st": st, "city": city, "area": area, "label": "", "maybe": list(maybe), "text": text}
    if without:
        p["without"] = sorted(without)
    p["label"] = label or label_of(p)
    return p


def _resolve(cands, key, said, home):
    """One of several meanings: a town goes before the state it is in, then the usual one when nothing else is said, then the home country."""
    if len(cands) > 1:
        cands = [c for c in cands if c[2] or not any(d[2] and d[:2] == c[:2] for d in cands)]
    if len(cands) > 1 and not said and SAME.get(key):
        cc, _, st = SAME[key].partition("-")
        hit = [c for c in cands if c[0] == cc and (not st or c[1] == st)]
        cands = [c for c in hit if c[2]] or hit or cands
    if len(cands) > 1 and home:
        cands = [c for c in cands if c[0] == home] or cands
    return cands


def _merge(a, b):
    """Two sayings about one place, (country, state, town) each, or None when they do not fit together."""
    out = tuple(x or y for x, y in zip(a, b))
    return out if all(not (x and y) or x == y for x, y in zip(a, b)) else None


def _join(cands, more):
    return list(dict.fromkeys(m for m in (_merge(a, b) for a in cands for b in more) if m))


@functools.lru_cache(maxsize=8192)
def _pieces(text, home="", strict=False):
    """The text of a place in its parts. home: the code of a country, for a text that a person typed. strict: a sentence of a job ad, where
    a word that is not in the list is no place by itself."""
    toks, n = _words(text), 0
    n = len(toks)
    letters = [t for t in toks if t[0] not in _SEP]
    loud = bool(letters) and not any(t[1].isalpha() and not t[2] for t in letters)   # everything in capitals: capitals say nothing
    small = not any(t[3] for t in letters)                                           # no capitals at all: typed in a hurry
    long = len(letters) > 8

    def name_at(i):
        """(how many tokens, key) of the longest name that starts here."""
        run, comma, best, j = [], False, None, i
        while j < n and len(run) < _LONGEST:
            w = toks[j][0]
            if w in _HARD or w == ":":
                break
            if w in _SEP:
                comma = True
            else:
                run.append(w)
                key = " ".join(run)
                if key in _NAMES and (not comma or key in _COMMA):
                    best = (j + 1 - i, key)
            j += 1
        if best:
            first = toks[i]
            if best[1] in _LOUD and not first[2] and len(letters) < 4 and all(t is first or t[0] in _WAY_WORDS for t in letters):
                return best                                # "remote - us": nothing else stands there
            if best[1] in _LOUD and (not first[2] or loud and len(letters) > 3 and i and toks[i - 1][0] not in _SEP | set(_WAY_WORDS) | {"in"}):
                return None                                # "us" is a word, US a country
            if long and not first[3]:
                return None                                # "nice" and "reading" in a sentence
        return best

    def way_at(i):
        for size in (3, 2, 1):
            key = " ".join(t[0] for t in toks[i:i + size])
            if key in _WAY_WORDS and not any(t[0] in _SEP for t in toks[i:i + size]):
                return size, _WAY_WORDS[key]

    out, piece = [], _Piece("")
    g = None                                               # the place that is being read
    lost = []                                              # words that are in no list, before a place
    taking, depth, before, beside = False, 0, "", False    # beside: "near Dublin" and "not Dublin", the next name is no place; taking countries out of an area; brackets; kind of the last thing read
    county = ""

    def _without(means):
        """What is taken out: "FR", and "US-TX" when only a state of the country before it is meant."""
        land = next((c[0] for r in reversed([*piece.places, *([dict(kind="P", c=g["c"])] if g and not g["area"] else [])]) if r["kind"] == "P" for c in r["c"]), "")
        states = [f"{m[0]}-{m[1]}" for m in means if m[1] and m[0] == (land or m[0])]
        return states if land and states or all(m[1] for m in means) else [m[0] for m in means if not m[1]]

    def close():
        """The place g is complete."""
        nonlocal g
        if g:
            cands, words = _resolve(g["c"], g["key"], g["said"], home), " ".join(dict.fromkeys(g["words"]))
            if g["area"]:
                piece.places.append(dict(kind="A", area=g["area"], without=set(), text=words))
            elif not g["said"] and g["own"]:               # words that no country followed
                piece.places.append(dict(kind="U", name=g["own"], text=words))
            else:
                piece.places.append(dict(kind="P", c=cands, name=g["name"], text=words, more=g["c"]))
        g = None

    def start(c=(), key="", name="", own="", area="", words=(), said=False):
        nonlocal g, lost
        close()
        g = dict(c=list(c), key=key, name=name, own=own, area=area, words=[*[w for x in lost for w in x[0].lower().split()], *words], said=said,
                 town=any(x[2] for x in c), cut=False)
        lost = []

    def end(sep):
        nonlocal piece, taking, depth, before, lost, county, beside
        close()
        if county and not any(r["kind"] != "P" or any(c[2] for c in r["c"]) for r in piece.places):   # "Co. Cork, Ireland" and no town
            hits = [m for m in _NAMES.get(fold(county), []) if m[0] == "T"]
            hits = [("T", *m) for m in _join([m[1:] for m in hits], [c for r in piece.places for c in r["c"]])] or hits
            piece.places[:] = []
            piece.places.append(dict(kind="P", c=_resolve([m[1:] for m in hits], fold(county), False, home), name=county, text=fold(county), more=[])
                                if hits else dict(kind="U", name=county, text=fold(county)))
        elif county:                                       # "Mallow, Co. Cork": the county says the country
            hits = _resolve([m[1:] for m in _NAMES.get(fold(county), []) if m[0] == "T"], fold(county), False, home)
            for r in piece.places if len(hits) == 1 else []:
                if r["kind"] == "U":
                    r.update(kind="P", c=[(*hits[0][:2], r["name"])], more=[])
        out.append(piece)
        piece, taking, depth, before, lost, county, beside = _Piece(sep), False, 0, "", [], "", False

    i = 0
    while i < n:
        w, raw, cap, up = toks[i]
        behind = before in ("town", "own", "code", "remote", "hybrid")
        prev = toks[i - 1][0] if i else ""
        if w in _HARD:
            if not (taking and depth):
                end(w)
            i += 1
            continue
        if w in _SEP:
            depth += (w == "(") - (w == ")")
            if w == ")" or taking and w == ",":
                taking = taking and w == ","
            beside = beside and w == "("
            i += 1
            continue
        found = name_at(i)
        if found and prev == "new" and toks[i - 1][3] and not any(m[0] == "T" for m in _NAMES[found[1]]):
            start([("", "", _written(text, ["New", raw]))], key="new " + found[1], name=_written(text, ["New", raw]), own=_written(text, ["New", raw]), words=["new", w])
            before, i = "own", i + found[0]                # New England is not England
            continue
        if found and i + found[0] < n and toks[i + found[0]][0] in _STREET:
            i += found[0] + 1                              # "Dublin Road, Belfast"
            continue
        if found and beside:
            piece.words += found[1].split()
            i, beside = i + found[0], False
            continue
        # a code of a state or country: only in capitals and directly behind a town, "Remote" or "Hybrid"
        state = [m for m in _CODES.get(raw, []) if m[0] == "S"] if cap else []
        far = before == "land" and g and not g["area"] and prev in _SEP and state and len(state) == len(_CODES[raw]) and not _join(g["c"], [m[1:] for m in state])
        if far:                                            # "Holland, MI" is a town in Michigan
            g.update(c=[(*m[1:3], g["name"]) for m in state], own="", said=True, town=False)
            g["words"].append(w)
            before, i = "code", i + 1
            continue
        code = (cap and raw in _CODES and (behind or taking) and (not found or raw not in ("US", "UK", "EU")) and (not loud or prev in _SEP)
                and not (before == "remote" and raw in ("PT", "MT", "CT", "ET") or w in ("or", "ok", "hi", "me", "in") and prev not in _SEP)
                and not (found and len(found[1].split()) > 1))
        if code:
            more = [m[1:] for m in _CODES[raw]]
            piece.words.append(w)
            if taking:
                piece.out += _without(more)
            elif g and _join(g["c"], more):
                g.update(c=_join(g["c"], more), said=True)
                g["words"].append(w)
            elif g and g["town"] and not g["said"]:
                later = [m[1:] for t in toks[i + 1:i + 3] if t[2] for m in _CODES.get(t[1], [])]
                if _join(more, later) or not _join(g["c"], later):   # Springfield, NV: a town of this name that is not in the list
                    g.update(c=[(*m[:2], g["name"]) for m in more], own="", said=True, town=False)
                g["words"].append(w)
            else:
                start([m for m in more], key=w, name=raw, words=[w], said=False)
            before = "code"
            i += 1
            continue
        if w in ("or", "and") and not found:
            if not taking:
                end(w)
            i += 1
            continue
        if (w == "near" or w == "not" and before not in ("area", "land", "remote")) and i + 1 < n:
            if w == "not" and toks[i + 1][0] == "remote":
                piece.ways.append("onsite")
                i += 1
            else:
                beside = True
            i += 1
            continue
        if w in _OUT or w == "not" and before in ("area", "land", "remote") or w == "other" and i + 1 < n and toks[i + 1][0] == "than":
            taking, i = True, i + 1
            continue
        if found:
            size, key = found
            name = " ".join(t[1] for t in toks[i:i + size] if t[0] not in _SEP)
            means = _NAMES[key]
            i += size
            if i + 1 < n and toks[i][0] == "(" and toks[i + 1][0] == "country" and any(m[0] == "L" for m in means):
                means, key, i = [m for m in means if m[0] == "L"], "", i + 2
            areas, near = [m[3] for m in means if m[0] == "A"], [m[1:] for m in means if m[0] in "SL"]
            towns = [m[1:] for m in means if m[0] == "T"]
            words = [t for t in key.split() or fold(name).split()]
            piece.words += words
            if taking:
                piece.out += _without(near) + [cc for a in areas for cc in _codes_in(a)]
                continue
            if areas:
                if g and g["own"] and not g["said"]:
                    lost, g = [], None
                start(area=areas[0], words=words)
                before = "area"
                continue
            before = "town" if towns else "land"
            if g and not g["area"]:
                own = g["own"] and not g["said"]
                joined = _join(g["c"], near) if near else []
                if own and towns:                          # "Ballsbridge, Dublin": a part of the town
                    lost, g = [(g["own"], 0)], None
                elif joined:
                    g.update(c=joined, said=True)
                    g["words"] += words
                    continue
                elif towns and _join(g["c"], towns):       # "Berlin, Berlin" and "Germany, Berlin"
                    g.update(c=_join(g["c"], towns), town=True, name=name, key=key)
                    g["words"] += words
                    continue
                elif near and g["town"] and not g["said"] and not g["cut"] and not (towns and (  # "Paris, Ontario" is in Canada, "Paris, New York" are two
                        key not in _FAR or {t[:2] for t in towns} & {c[:2] for c in g["c"]})):
                    later = name_at(i + 1) if i < n and toks[i][0] == "," else None
                    if not (later and _join(g["c"], [m[1:] for m in _NAMES[later[1]] if m[0] in "SL"])):
                        full = " ".join([*(x[0] for x in g["lost"]), g["name"]]) if g.get("lost") else g["name"]
                        g.update(c=[(*m[:2], full) for m in near], own="", said=True, town=False)
                    g["words"] += words
                    continue
            if towns:
                keep = lost
                start([m[1:] for m in means], key=key, name=name, words=words)
                g["lost"] = [x for x in keep if x[1] == i - size]    # directly before the name, for a town that is not in the list
            else:
                start(near, key=key, name=name, words=words)
            continue
        way = way_at(i)
        if way:
            size, kind = way
            piece.ways.append(kind)
            before, i = kind, i + size
            if g:
                g["cut"] = True
            continue
        if w in ("county", "co") and i + 1 < n and toks[i + 1][3] and (w != "co" or raw == "Co"):
            j = i + 1
            county = toks[j][1]
            if g:
                g["words"] += ["county", toks[j][0]]
            lost.append((county, j + 1))
            i = j + 1
            continue
        # words that are in no list
        j, run = i, []
        while j < n and toks[j][0] not in _SEP and toks[j][0] not in _FILL and not name_at(j) and not way_at(j):
            t = toks[j]
            if not any(c.isdigit() for c in t[0]) and (t[3] or small and not strict) and not (t[2] and len(t[0]) < 4 and not loud) \
                    and not (run and t[2] and t[1] in _CODES):
                run.append(t[1])
                j += 1
                continue
            break
        if not run:
            if any(c.isdigit() for c in w) or w in _FILL:
                before = before if w in _FILL and w not in ("in", "from", "to") else before
            piece.words.append(w)
            i += 1
            if not cap and w not in _FILL and not w[0].isdigit():
                before = ""
            continue
        words = [x.lower() for x in run]
        piece.words += words
        if g and not (g["said"] or g["area"] or g["own"]) or g and g["own"] and not g["said"]:
            g["words"] += words                            # beside a known town it stays in the text
            if g["town"] and i and toks[i - 1][0] not in _SEP:
                before = "own"
        else:
            nxt = name_at(j) if j < n else None
            if nxt and any(m[0] == "T" for m in _NAMES[nxt[1]]):
                lost.append((" ".join(run), j))
            else:
                close()
                start([("", "", _written(text, run))], key=" ".join(words), name=_written(text, run), own=_written(text, run), words=words)
                before = "own"
        i = j
    end("")
    done = []
    for p in out:
        done.append(_finish(p, strict))
    return tuple(done)


def _written(text, run):
    """The words as they stand in the text, with their accents and hyphens."""
    want = [w.lower() for w in run]
    parts = [m for m in re.finditer(r"[^\W_]+(?:['’ʻ][^\W_]+)*", unicodedata.normalize("NFC", str(text)))]
    low = [re.sub(r"[^a-z0-9]", "", _plain(m[0]).lower()) if _plain(m[0]).isascii() else _plain(m[0]).lower() for m in parts]
    for i in range(len(low) - len(want) + 1):
        if low[i:i + len(want)] == want:
            return unicodedata.normalize("NFC", str(text))[parts[i].start():parts[i + len(want) - 1].end()]
    return " ".join(run)


def _finish(p, strict):
    """The raw places of one piece as places. An area goes when a place inside it follows ("Anywhere in Spain"), or a town was before it."""
    rows = p.places
    known = any(r["kind"] != "U" for r in rows)
    keep = []
    for k, r in enumerate(rows):
        if r["kind"] == "U" and (known or strict):
            continue
        if r["kind"] == "A":
            codes = _codes_in(r["area"])
            clear = lambda x: x["kind"] == "P" and len(x["c"]) == 1 and x["c"][0][0] in codes
            if r["area"] == "ANY" and any(x["kind"] != "U" for x in rows[k + 1:]) or any(clear(x) for x in rows[k + 1:k + 2]) \
                    or any(clear(x) and x["c"][0][2] for x in rows[:k]):
                continue
        keep.append(r)
    out = []
    areas = [r for r in keep if r["kind"] == "A"]
    if areas and p.out:
        areas[-1]["without"] = set(p.out) & _codes_in(areas[-1]["area"])
    for r in keep:
        if r["kind"] == "A":
            q = _place(area=r["area"], without=r["without"], text=r["text"])
        elif r["kind"] == "U":
            q = _place(city=r["name"], text=r["text"], label=r["name"])
        elif len(r["c"]) == 1:
            q = _place(*r["c"][0], text=r["text"])
        else:
            towns = {c[2] for c in r["c"]}
            q = _place(city=towns.pop() if len(towns) == 1 else "", text=r["text"], maybe=[_place(*c) for c in r["c"]], label=r["name"])
        out.append(q)
    p.places = out
    return p


def _same(p):
    return p["cc"], p["st"], p["city"], p["area"], tuple(p.get("without", ())), "" if p["cc"] or p["area"] else p["label"]


def _home_cc(home):
    """The code of the home country, from a code, a label or a place."""
    if isinstance(home, dict):
        return home.get("cc", "")
    home = str(home or "").strip()
    if home in LANDS or not home:
        return home
    return next((p["cc"] for p in place_of(home) if p["cc"]), "")


def place_of(text, home=""):
    """The places in the text of a place, see the top of this file. home (a code, a label or a place): for a text that a person typed."""
    return _of(str(text or ""), _home_cc(home))


def _of(text, home=""):
    seen = {}
    for p in _pieces(text, home):
        for q in p.places:
            seen.setdefault(_same(q), q)
    return [json.loads(json.dumps(q)) for q in seen.values()]


def _as_place(x):
    """A place from a place or a label."""
    if isinstance(x, dict):
        return x
    got = _of(str(x or ""))
    return got[0] if got else _place(label=str(x or ""))


# ------------------------------------------------------------------ labels --
def the(cc):
    """Germany, the United States: a country inside a sentence."""
    return ("the " if LANDS.get(cc, {}).get("the") else "") + _land(cc) if cc in LANDS else _area_name(cc) if cc in AREAS else str(cc)


def _area_name(a):
    return ("the " if AREAS[a]["n"] in ("European Union", "EEA", "Nordics", "Baltics", "Americas", "GCC") else "") + AREAS[a]["n"]


def _land(cc):
    """The name of a country; "Georgia (country)" where the name has another meaning too."""
    name = LANDS[cc]["n"]
    return name + " (country)" if len({m[:3] for m in _NAMES[fold(name)]}) > 1 else name


_SHORT = {"US": "US"}


@functools.lru_cache(maxsize=None)
def _label(cc, st, city, area, without):
    if area:
        return AREAS[area]["n"] + (f" (except {', '.join(_land(x) for x in without)})" if without else "")
    if not cc:
        return city
    land, short = LANDS[cc], _SHORT.get(cc) or LANDS[cc]["n"]
    if not city and not st:
        return _land(cc)
    state = land.get("st", {}).get(st, "")
    if not city:                                           # a state: Texas, US; New York is a town, so New York State, US
        own = [m for m in _NAMES[fold(state)] if m[1] == cc]
        return state + (" State" if len(own) > 1 else "") + ", " + short
    listed = [m for m in _NAMES.get(fold(city), []) if m[0] == "T" and m[1] == cc]
    if not any(m[2:] == (st, city) for m in listed):       # not in the list
        return (f"{city}, {st}, {short}" if st and cc in ("US", "CA", "AU") else f"{city}, {state}, {land['n']}" if st
                else f"{city}, {_land(cc)}")
    if cc in ("US", "CA"):
        alone = len(_join([m[1:] for m in _NAMES[fold(city)]], [m[1:] for m in _CODES[st]])) == 1 or fold(city) == fold(state)
        return f"{city}, {st}" + ("" if alone else f", {short}")
    return f"{city}, {state}, {land['n']}" if len({m[2] for m in listed}) > 1 else f"{city}, {land['n']}"


def label_of(p):
    """The text by which a place is shown and saved. Read again, it gives the same place."""
    return _label(p["cc"], p["st"], p["city"], p["area"], tuple(sorted(p.get("without", ()))))


def _say(p):
    """A place inside a sentence: the United States, Toronto, ON."""
    if p.get("area"):
        return _area_name(p["area"]) + p["label"][len(AREAS[p["area"]]["n"]):]
    return the(p["cc"]) if p["cc"] and not p["st"] and not p["city"] else p["label"]


def _list(words, last="or"):
    words = list(dict.fromkeys(words))
    return f" {last} ".join([", ".join(words[:-1]), words[-1]]) if len(words) > 1 else "".join(words)


# -------------------------------------------------------------- comparing --
def _lands(p):
    """The countries that a place touches."""
    return _codes_in(p["area"]) - set(p.get("without", ())) if p.get("area") else {p["cc"]} - {""}


def inside(a, b):
    """Is place a in place b? A town is in its state, country and area, a country in an area, everything in Anywhere."""
    a, b = _as_place(a), _as_place(b)
    if a["maybe"] or b["maybe"] or not (a["cc"] or a.get("area")) or not (b["cc"] or b.get("area")):
        return False
    if b.get("area"):
        return _lands(a) <= _lands(b)
    if a.get("area") or a["cc"] != b["cc"]:
        return False
    if b["city"]:
        if (a["st"], a["city"]) == (b["st"], b["city"]):
            return True
        if "county " + fold(b["city"]) in a["text"]:       # Blackrock, County Dublin
            return True
        have = set(a["text"].split())
        return (not (a["st"] and b["st"]) or a["st"] == b["st"]) and not _listed(b) and bool(a["city"]) and set(fold(b["city"]).split()) <= have
    return not b["st"] or a["st"] == b["st"]


def _listed(p):
    return any(m[0] == "T" and m[1:] == (p["cc"], p["st"], p["city"]) for m in _NAMES.get(fold(p["city"]), []))


def touches(a, b):
    """One place is in the other, or two areas have a country in common."""
    a, b = _as_place(a), _as_place(b)
    return inside(a, b) or inside(b, a) or bool(a.get("area") and b.get("area") and _lands(a) & _lands(b))


def land_code(location):
    """The country of a job for lists and counts: "DE", an area such as "EMEA" when only that is said, or "". The first place counts."""
    p = next(iter(_of(str(location or ""))), None)
    return (p["cc"] or p["area"]) if p else ""


# ----------------------------------------------------------- the settings --
def settle(doc, home=""):
    """A saved plan as it counts now: with places and way, also when only the old fields locations and remote_ok are there, or when an older
    page or tool changed those after the new ones were saved. Give each saved document by itself, before it is laid over the defaults."""
    if not isinstance(doc, dict):
        return doc
    old, new = [k for k in ("locations", "remote_ok") if k in doc], [k for k in ("places", "way") if k in doc]
    if not old:
        return doc
    if not new and "locations" not in doc:                 # only remote_ok: it says nothing about the places
        return doc if doc["remote_ok"] is not False else {**doc, "way": "onsite"}
    names, remote = [str(x) for x in doc.get("locations") or [] if str(x).strip()], doc.get("remote_ok", True) is not False
    was = doc.get("old_was") if isinstance(doc.get("old_was"), dict) else None
    if was is None and not doc.get("places") and doc.get("way") in (None, "any"):
        new = []                                           # only the start values: whoever saves places saves old_was too
    key = lambda l: sorted(fold(str(x)) for x in l or [])
    same = was is None or (key(was.get("locations")) == key(names) and (was.get("remote_ok", True) is not False) == remote)
    if new and same:
        return doc if "places" in doc else {**doc, "places": _read_old(names, remote, home)[0]}
    places, way, only = _read_old(names, remote, home)
    if new:                                                # an older page changed them: what it could not show stays
        kept, cc, had = [], _home_cc(home), {fold(x) for x in was.get("locations") or []}
        there = {fold(x) for x in names}
        for p in doc.get("places") or []:
            q = _as_place(p)
            if q["cc"] != cc or not cc:
                kept.append(p)                             # abroad, or an area
            elif fold(_old_name(q)) in there:
                places.append(p)
        added = [p for p in places if not any(fold(_old_name(_as_place(p))) == h for h in had) or p in (doc.get("places") or [])]
        places = _once([*added, *kept])
        changed = (was.get("remote_ok", True) is not False) != remote
        way = way if changed or only else doc.get("way") or "any"
    return {**doc, "places": places, "way": way}


def _once(labels):
    seen = {}
    for x in labels:
        seen.setdefault(_same(_as_place(x)), x)
    return list(seen.values())


def _read_old(names, remote_ok, home):
    """(places, way, only remote entries) of the old fields."""
    places, remote, hybrid, cc = [], [], False, _home_cc(home)
    for x in names:
        w = fold(x)
        if w.startswith("remote"):
            remote.append(re.sub(r"(?i)^\s*remote\W*", "", x).strip(" ()"))
        elif w in ("hybrid", "on site", "onsite", "places abroad"):
            hybrid = hybrid or w == "hybrid"
        else:
            places.append(re.sub(r"(?i)^\s*anywhere in\s+", "", x))
    only = bool(remote) and not places and not hybrid
    out = []
    for x in remote if only else places:
        for p in _of(x, cc):
            out.append(label_of({**p, "cc": cc}) if not p["cc"] and not p["area"] and not p["maybe"] and cc else p["label"])
    return _once(out), "remote" if only else "any" if remote_ok else "onsite", only


def _old_name(p):
    """The name of a place at home in the old field locations: the town, the state, or the country itself."""
    return p["city"] or LANDS[p["cc"]].get("st", {}).get(p["st"], "") or LANDS[p["cc"]]["n"] if p["cc"] in LANDS else ""


def old_fields(places, way="any", home=""):
    """{"locations", "remote_ok"} for older pages and tools. They never see a place abroad: they would answer forms for the home country there."""
    cc, names = _home_cc(home), []
    for x in places or ([_land(cc)] if cc else []):
        p = _as_place(x)
        if p["cc"] and p["cc"] == cc:
            names.append(_old_name(p))
        elif p["area"] and cc in _lands(p):
            names.append(LANDS[cc]["n"])
    names = list(dict.fromkeys(names))
    if not names:
        return {"locations": ["Places abroad"] if places else [], "remote_ok": False if places else way != "onsite"}
    remote = f"Remote ({LANDS[cc]['n']})"
    return {"any": {"locations": [*names, remote, "Hybrid"], "remote_ok": True}, "onsite": {"locations": [*names, "Hybrid"], "remote_ok": False},
            "remote": {"locations": [remote], "remote_ok": True}}[way if way in CHOICES["way"] else "any"]


def old_with(doc, home=""):
    """The old fields that are saved in the same write as places and way: {"locations", "remote_ok", "old_was"}."""
    old = old_fields(doc.get("places") or [], doc.get("way") or "any", home)
    return {**old, "old_was": json.loads(json.dumps(old))}


def language(text):
    """The usual name of a language: Deutsch and "German (C1)" are German. "" when it is not in the list."""
    key = fold(re.split(r"[(\[,:]| - ", str(text or ""))[0])
    return _LANG_NAMES.get(key, "")


_LANG_NAMES = {fold(x): name for name, more in LANGS.items() for x in [name, *more]}


def pay_text(text):
    """"32000 EUR year" -> {"amount", "currency", "period"}. A text that is no pay is a ValueError; an empty one is None."""
    words = str(text or "").split()
    if not words:
        return None
    amount = next((_figure(m[1], m[2]) for m in (re.fullmatch(r"(\d+(?:[.,']\d+)*)(k?)", w, re.I) for w in words) if m), None)
    cur = next((w.upper() for w in words if re.fullmatch(r"[A-Za-z]{3}", w)), "EUR" if len(words) == 1 else "")
    period = next((w.lower() for w in words if w.lower() in PERIODS), "year")
    if amount is None or not cur or len(words) > 3:
        raise ValueError(f"write the lowest pay like 32000 EUR year, not '{text}'")
    return {"amount": int(amount) if amount == int(amount) else amount, "currency": cur, "period": period}


def plan_problems(s):
    """What is wrong with the seven fields of a plan that are about places, languages and pay. For schedule_problems() in tools/profile.py."""
    p = []
    for k in ("places", "remote_from", "languages"):
        v = s.get(k)
        if v is None:
            continue
        if not isinstance(v, list) or any(not isinstance(x, str) or not x.strip() or len(x) > 120 for x in v):
            p.append(f"{k} must be a list of names")
            continue
        if len(v) > MOST[k]:
            p.append(f"{k} has {len(v)} entries, {MOST[k]} is the most")
        for x in v:
            if k == "languages":
                if not language(x):
                    p.append(f"languages: {x!r} is not known. Names are like English, German, Mandarin")
                continue
            got = place_of(x)
            if len(got) != 1 or got[0]["maybe"] or not (got[0]["cc"] or got[0]["area"]):
                also = " or ".join(m["label"] for m in got[0]["maybe"][:4]) if len(got) == 1 else ""
                many = "; ".join(q["label"] for q in got) if len(got) > 1 else ""
                p.append(f"{k}: {x!r} is " + (f"more than one place. Put a semicolon between two places: {many}" if many else "not one clear place") +
                         (f" ({also}?)" if also else "" if many else ". Write it with its country, like Ennis, Ireland"))
            elif k == "remote_from" and (got[0]["city"] or got[0]["st"] or got[0]["area"]):
                p.append(f"remote_from: {x!r} is not a country")
    for k, allowed in CHOICES.items():
        if s.get(k) is not None and s[k] not in allowed:
            p.append(f"{k} {s[k]!r} (use {', '.join(allowed)})")
    v = s.get("min_pay")
    if v is not None and not (isinstance(v, dict) and isinstance(v.get("amount"), (int, float)) and not isinstance(v["amount"], bool)
                              and v["amount"] >= 0 and re.fullmatch(r"[A-Z]{3}", str(v.get("currency"))) and v.get("period") in PERIODS):
        p.append(f"min_pay {v!r} (use {{\"amount\": 32000, \"currency\": \"EUR\", \"period\": \"year\"}}, or null)")
    v = s.get("old_was")
    if v is not None and not (isinstance(v, dict) and isinstance(v.get("locations", []), list)):
        p.append("old_was is written by programs only: leave it out")
    return p


def rights_problems(rights):
    """What is wrong with the list of countries where the person may work."""
    if not isinstance(rights, list):
        return ["rights must be a list"]
    p, seen = [f"rights has {len(rights)} lines, {MOST['rights']} is the most"] if len(rights) > MOST["rights"] else [], set()
    for x in rights:
        cc = x.get("cc") if isinstance(x, dict) else None
        if not isinstance(cc, str) or cc not in LANDS and cc not in ("EU", "EEA", "*"):
            p.append(f"rights: {cc if isinstance(x, dict) else x!r} is no country code (DE, EU, EEA, or * for every other country)")
            continue
        if cc in seen:
            p.append(f"rights: {cc} is there twice")
        seen.add(cc)
        p += [f"rights {cc}: {k} must be true or false" for k in ("may", "sponsor", "citizen") if k in x and not isinstance(x[k], bool)]
        p += [f"rights {cc}: may is missing"] if "may" not in x else []
        if not isinstance(x.get("note", ""), str) or len(x.get("note", "")) > MOST["note"]:
            p.append(f"rights {cc}: the note is a text of up to {MOST['note']} letters")
    return p


def _yes(v):
    """True, False or None of an own standard answer: "Yes (green card)"."""
    m = re.match(r"\W*(yes|no|true|false)\b", str(v or ""), re.I)
    return None if not m else m[1].lower() in ("yes", "true")


def rights_of(rights, answers, home=""):
    """The lines of the right to work. While there is none, two old standard answers are read as one line for the home country."""
    real = lambda v: v if isinstance(v, bool) else None    # "false" as a text is neither yes nor no
    rights = [{**x, **{k: real(x[k]) for k in ("may", "sponsor", "citizen") if k in x}} for x in rights or [] if isinstance(x, dict) and x.get("cc")]
    cc = _home_cc(home)
    if rights or not cc:
        return rights
    may = sponsor = None
    for q, a in (answers or {}).items():
        m = re.match(r"\s*authori[sz]ed to work in (.+)", str(q), re.I)
        if m and may is None and any(inside(_place(cc), p) for p in place_of(m[1])):
            may = _yes(a)
        elif re.match(r"\s*requires sponsorship", str(q), re.I) and sponsor is None:
            sponsor = _yes(a)
    return [] if may is None else [{"cc": cc, "may": may, "sponsor": sponsor, "citizen": False, "note": ""}]


def person(m):
    """The settings of a person with everything that is left out filled in, as me() gives them."""
    home = m.get("home") or ""
    cc = _home_cc(home)
    land = [_land(cc)] if cc else []
    pay = m.get("min_pay")
    return {**m, "home": home, "places": list(m.get("places") or land), "way": m.get("way") if m.get("way") in CHOICES["way"] else "any",
            "remote_from": list(m.get("remote_from") or land), "visa": m.get("visa") if m.get("visa") in CHOICES["visa"] else "all",
            "languages": list(dict.fromkeys(filter(None, map(language, m.get("languages") or [])))) or ["English"],
            "min_pay": pay if isinstance(pay, dict) and pay.get("amount") else None,
            "rights": rights_of(m.get("rights"), m.get("answers"), home), "relocate": m.get("relocate") is True, "answers": dict(m.get("answers") or {})}


@contextlib.contextmanager
def _acting(client=""):
    """Work for this person, with the profile read again before and after: it may have changed, and a server runs for days."""
    import profile as P, ws
    with ws.acting(client or ws.client()):
        P._cache.pop(P.path("candidate.json"), None)
        try:
            yield
        finally:
            P._cache.pop(P.path("candidate.json"), None)


def home_of(client=""):
    """Where the person lives: the city of the contact line, else of their record, else the first accepted place of candidate.json."""
    import ws
    cid = client or ws.client()
    if cid == ws.ME:
        with _acting(cid):
            return _home()
    import config as C                                     # read from the files of this client, so that several can be asked at the same time
    file = ws.path("profile", "candidate.json", cid=cid)
    c = {}
    with contextlib.suppress(ws.WsError):                  # a broken profile: the checks name it, and the city of the record still counts
        c = ws.read_json(file, {})
    said = C._read_docs(ws.path("data", "settings", "config.json", cid=cid)).get("profile")
    return _home(c if isinstance(c, dict) else {}, said if isinstance(said, dict) else {}, ws.record(cid))


def _home(c=None, said=None, record=None):
    import profile as P, ws
    c, said = (P.load(), _saved("profile")) if c is None else (c, said)
    line = {x.get("field"): str(x.get("value") or "").strip() for part in (c, said) for x in part.get("contact") or [] if isinstance(x, dict) and x.get("value")}
    first = ((c.get("locations") or {}).get("accept") or [""])[0] if isinstance(c.get("locations"), dict) else ""
    for x in (line.get("city"), (ws.record() if record is None else record).get("city"), re.sub(r"(?i)^\s*remote\W*", "", str(first)).strip(" ()")):
        if x and "<" not in str(x):
            got = place_of(x)
            return got[0]["label"] if got and got[0]["cc"] else str(x)
    return ""


def _saved(part):
    """What this person changed in Customize, for one part."""
    import config as C, ws
    docs = C._read_docs(C.shared_path() if ws.client() == ws.ME else ws.path("data", "settings", "config.json"))
    return docs.get(part) if isinstance(docs.get(part), dict) else {}


def plan_of():
    """The plan of the person we work for: the profile's schedule, then the one of the dashboard, each settled by itself."""
    import profile as P, run_schedule as RS
    out, home = {}, _home()
    for doc in (P.load().get("schedule"), RS.read_local()):
        if isinstance(doc, dict):
            out.update({k: v for k, v in settle(doc, home).items() if v is not None or k == "min_pay"})
    return out


def me(client="", plan=None):
    """All settings of one person, defaults filled in, read again from the files each time. A client's come only from the client's own folder.
    plan: count with this plan instead of the one in the files, for example the one in the database."""
    import config as C, profile as P, ws
    with _acting(client):
        c, plan, said = P.load(), plan_of() if plan is None else settle(plan, _home()), _saved("profile")
        wage = c.get("min_salary") if isinstance(c.get("min_salary"), dict) else {}
        usual = {"amount": wage.get("amount"), "currency": wage.get("currency") or "EUR", "period": wage.get("period") or "year"}
        own = c.get("languages") if isinstance(c.get("languages"), dict) else {}
        pick = lambda k: said[k] if said.get(k) is not None else c.get(k)
        page = (_saved("resume") or {}).get("page")
        shared = C._read_docs(C.shared_path()).get("resume") or {} if ws.client() != ws.ME else {}
        return person({"home": _home(), "places": plan.get("places"), "way": plan.get("way"), "remote_from": plan.get("remote_from"),
                       "visa": plan.get("visa"), "languages": plan.get("languages") or own.get("fluent"),
                       "min_pay": plan["min_pay"] if plan.get("min_pay") else usual if usual["amount"] else None,
                       "rights": pick("rights"), "relocate": pick("relocate"), "answers": P.form_answers(),
                       "page": page or shared.get("page") or "auto"})


LEAST = 40   # words of a posting, as in tools/jd_fetch.py: fewer are a teaser or an error page


@functools.lru_cache(maxsize=256)
def _bare(text):
    """The text as a reader sees it: without tags, entities and invisible signs."""
    for _ in range(2 if re.search(r"&lt;/?[a-z]", text, re.I) else 1):
        text = re.sub(r"(?i)<(?:br|hr|/?(?:p|li|ul|ol|div|h[1-6]|tr|table|section))\b[^>]*>", "\n", text)
        text = html.unescape(re.sub(r"<(?:[a-zA-Z][\w-]*(?:\s[^<>]*)?/?|/[a-zA-Z][\w-]*\s*|!--.*?--)>", "", text, flags=re.S))
    return re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", text).replace("\u00a0", " ").strip()


def job_of(row):
    """{title, location, text, read} of an application. text: the file in jd_file, else the field jd, else "". read: it is a whole posting."""
    import ws
    text, name = "", str(row.get("jd_file") or "")
    if name:
        try:
            with open(name if os.path.isabs(name) else ws.path(*name.replace("\\", "/").split("/")), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except (OSError, ws.WsError):
            pass
    text = _bare(text) or _bare(str(row.get("jd") or ""))
    return {"title": _bare(str(row.get("role") or "")), "location": _bare(str(row.get("location") or "")), "text": text, "read": len(text.split()) >= LEAST}


def _job(job):
    if "title" not in job and ("role" in job or "jd_file" in job):
        return job_of(job)
    out = {k: _bare(str(job.get(k) or "")) for k in ("title", "location", "text")}
    return {**out, "read": bool(out["text"]) and job.get("read") is not False}


# ---------------------------------------------------------- way of working --
_NUM = r"(?:\d|one|two|three|four|five)"
_AT = r"(?:in|at|from|on|out of)(?:[- ](?:the|our|an|your|its|one of our))?\s+(?:[\w'.&-]+\s+){0,4}?(?:office|offices|site|onsite|on-site|hub|hq|headquarters|studio|store|campus|premises)\b"
_DAYS = re.compile(rf"\b(?!0\b){_NUM}\+?(?:\s*(?:-|–|to|or)\s*{_NUM})?\+?\s*(?:full |working |set |fixed )?days?\b(?:\s*(?:/|per|a|each|every)\s*(?:week|wk|month))?"
                   rf"[^.;\n]{{0,25}}?\b(?:{_AT}|in-office|in office|onsite|on-site|on site)"
                   rf"|\b(?:{_AT}|in-office|in office|onsite|on-site|on site)\b[^.;\n]{{0,25}}?\b(?!0\b){_NUM}\+?(?:\s*(?:-|–|to|or)\s*{_NUM})?\s*(?:full |working )?days?\s*(?:/|per|a|each|every)\s*(?:week|wk)"
                   rf"|\b{_NUM}(?:\s*(?:-|–|to|or)\s*{_NUM})?\s*days?\s*(?:(?:/|per|a|each|every)\s*(?:week|wk)\s*)?(?:from home|working from home|wfh|remote(?:ly)?\b(?!\s*(?:team|first)))"
                   rf"|\b(?:from home|remotely)\s+(?:for |up to |on )*{_NUM}(?:\s*(?:-|–|to|or)\s*{_NUM})?\s*days?\b"
                   rf"|\b(?:once|twice|{_NUM}\s?(?:x|times)) (?:per|a) week\b[^.;\n]{{0,25}}?\b(?:office|on-?site)|\boffice\b[^.;\n]{{0,40}}?\b(?:once|twice|{_NUM}\s?(?:x|times)) (?:per|a) week"
                   r"|\b(?!0\b)(?:\d|[12]\d|3[01])\+? days? (?:per|a|each|every) month\b[^.;\n]{0,25}?\b(?:office|on-?site)\b|\b(?:office|on-?site)\b[^.;\n]{0,25}?\b(?!0\b)(?:\d|[12]\d|3[01])\+? days? (?:per|a|each|every) month\b"
                   r"|\b(?!0\d?\s?%)\d{1,3}\s?% (?:of (?:the|your|their) (?:working )?(?:time|week) )?(?:in |at |from |on )?(?:the |our |an )?(?:[\w-]+ )?(?:office|on-?site)\b"
                   r"|\b(?:office|on-?site)\b[^.;\n]{0,25}?\b(?!0\d?\s?%)\d{1,3}\s?% (?:of )?(?:the |your |their )?(?:working )?(?:time|week)\b"
                   r"|\b\d\s*(?:jours?|tage?n?|d[ií]as?|giorni|dagen|dagar|dager?|dni)\b[^.;\n]{0,30}?\b(?:bureau|b[üu]ro|office|oficina|ufficio|escrit[óo]rio|kantoor|kontor\w*|biur\w+|vor ort|pr[ée]sentiel|presencial\w*)\b"
                   r"|\b(?:un|deux|trois|quatre|ein|einen|zwei|drei|vier|un|dos|tres|cuatro|due|tre|quattro|dois|duas|três|twee|drie) (?:jours?|tage?n?|d[ií]as?|giorni|dagen)\b[^.;\n]{0,30}?\b(?:bureau|b[üu]ro|office|oficina|ufficio|escrit[óo]rio|kantoor|vor ort|pr[ée]sentiel|presencial\w*)\b", re.I)
_DAY = r"(?:mon|tues|wednes|thurs|fri)days?"
_WEEKDAYS = re.compile(rf"\b(?:office|offices|hub|hq|headquarters|on-?site)\b[^.;\n]{{0,40}}?\b{_DAY}\b(?:\s*(?:-|–|to)\s*{_DAY})?|\b{_DAY}\b[^.;\n]{{0,30}}?\b(?:{_AT}|on-?site)", re.I)
_ATTEND = re.compile(r"\b(?:you|must|expect\w*|requir\w+|attend\w*|role|position|job|work|days?|on-?site)\b", re.I)
_SOCIAL = re.compile(r"\b(?:office hours|open(?:ing)? (?:hours|from|on)|is open|lunch\w*|breakfast|pizza|drinks|social|yoga|fruit)\b", re.I)
_ALL_DAYS = re.compile(r"\b(?:5|five)\+? (?:full |working )?days?\b|\bmonday\s*(?:-|–|to)\s*friday\b", re.I)
_HYBRID = re.compile(r"\bhybrid[- ](?:role|position|work\w*|job|model|schedule|environment|set-?up|arrangement|pattern|policy|basis|remote|opportunity|format)\b"
                     r"|\b(?:role|position|job|work|this|location|workplace(?: type)?)\s*(?:is|:|will be)\s*(?:a )?hybrid\b"
                     r"|\b(?:work\w*|workplace|job|employment|office|attendance|remote|location) ?(?:model|type|policy|arrangement|style|mode|set-?up|pattern|format)\s*(?:[:–—-]|is)\s*(?:a )?(?:\w+ )?hybrid\b"
                     r"|\b(?:mod[èe]le|modelo|modello|modalidad|modalit[àa]|formato|travail|trabajo|trabalho|lavoro|poste|r[ée]gimen)\s+(?:de |di )?(?:travail |trabajo |trabalho |lavoro )?(?:hybride|h[íi]brid[oa]|ibrid[oa])\b|\bhybrides? (?:arbeit\w*|werken|modell)\b|\bhybrydow\w+", re.I)
_OFFICE = re.compile(r"(?<!\bfew )(?<!\bno )\boffice[- ]based\b|\b(?:fully|100%) (?:on-?site|in[- ]office|office)\b|\bon-?site (?:role|position|job)\b|\bin[- ]person (?:role|position|job)\b"
                     r"|\bnot (?:a |an )?(?:fully )?remote\b(?! team)|\bno remote\b|\bnot (?:open to|offer(?:ing|ed)?|possible|available)[^.\n]{0,20}\bremote"
                     r"|\bremote(?: work(?:ing)?| option)?\b[^.;,\n]{0,15}\b(?:not|never|isn't|cannot be)\s+(?:\w+\s+)?(?:possible|available|an option|offered|allowed|permitted|supported|considered)\b(?! (?:from|outside|in|if|when|on)\b)"
                     r"|\b(?:role|position|job|vacancy|post|you)(?:'ll| will| would| is| are| be)*\s+(?:primarily |mainly |fully |permanently )?(?:based|located)\s+(?:in|at|from|out of|on)\s+(?:our|the)\s+(?:[\w'.&-]+\s+){0,4}?(?:office|offices|hq|headquarters|site|hub|premises|campus|showroom|store)\b"
                     r"|\b(?:must|able to|need to|required to|expected to|have to|within)\b[^.;\n]{0,25}?\bcommut\w+\b(?! (?:scheme|ticket|benefit|allowance|costs?))"
                     r"|\b(?:performed|done|carried out|delivered|work|role|job|position)\s+(?:is |are )?(?:\w+ ){0,2}?in[- ]person\b(?! (?:meet|event|interview|visit|training))|\bin[- ]person (?:at|from) (?:our|the)\b"
                     r"|\b(?:afterwards?|thereafter|after (?:that|which)|and then)\b[^.;\n]{0,20}?\b(?:on-?site|in (?:the|our) (?:\w+ )?office|office[- ]based)\b"
                     r"|\b(?:work\w*|workplace|job|employment|office|attendance|location) ?(?:model|type|policy|arrangement|style|mode|set-?up|pattern|format)\s*[:–—-]\s*(?:\w+ )?(?:on-?site|in[- ]office|in[- ]person|office)\b", re.I)
_REMOTE = re.compile(r"\b(?:fully|100%|completely|entirely|permanently)[- ]remote\b|\bremote (?:role|position|job|opportunity|contract|vacancy)\b|\bwork from anywhere\b"
                     r"|\b(?:role|position|job|this)\s*(?:is|will be|can be done)\s*(?:a )?(?:fully )?remote(?:ly)?\b|\blocation\s*:\s*remote\b|\bwork(?:ing)? (?:fully )?remotely from\b", re.I)
# the person has the choice between office and home: said about the job itself, or in the sentence with the office days
_EITHER = re.compile(r"\bremote(?:ly)?\s*(?:or|/)\s*(?:a |in |at |from |our |the |fully )*(?:hybrid|office|on-?site|in[- ]office)|\b(?:hybrid|office|on-?site|in[- ]office)\s*(?:or|/)\s*(?:fully |100% |completely )?remote(?:ly)?\b(?! (?:team|first))", re.I)
_CHOICE = re.compile(r"\b(?:or|/)\s*(?:fully |100% |completely )?(?:remote(?:ly)?|from home)\b(?! (?:team|first))|\b(?:up to you|your choice|if you (?:like|want|prefer|wish)|whenever you (?:like|want)|come in when|welcome to|no obligation)\b"
                     r"|\byou (?:can |may )?(?:choose|decide)\b(?! (?:which|what|your|the|when|\w+ days))|\b(?:office|on-?site|attendance|hybrid)\b[^.;\n]{0,30}\b(?:optional|voluntary)\b|\b(?:optional|voluntary)\b[^.;,\n]{0,20}\b(?:office|on-?site|attendance|hybrid)\b", re.I)
_SELDOM = re.compile(r"\bquarter(?:ly|s)?\b|\b(?:a|per|each|every) year\b|\bannual\w*\b|\byearly\b", re.I)
_AT_FIRST = re.compile(r"\b(?:first|initial) (?:\w+ )?(?:days?|weeks?|months?)\b|\b(?:onboarding|induction|training)\b", re.I)
_OFTEN = re.compile(r"\b(?:a|per|each|every)\s*(?:week|month)\b|/\s*(?:week|wk)\b|\bweekly\b|\bafterwards?\b|\bthen\b", re.I)
_NOT_THERE = re.compile(r"(?:\b(?:no|not|never|without)\b|n't\b)(?! (?:only|just|a |an ))[^.:;,\n]{0,40}$", re.I)
_OTHERS = re.compile(r"\b(?:we (?:sell|build|make|develop|help|enable|provide|offer|support)|(?:our|their|for) (?:customers?|clients?|users?|products?|platform|software|solutions?|app)|customers?|clients?)\b", re.I)   # not about this job
_THIS_JOB = re.compile(r"\b(?:role|position|job|vacancy|you|you'll|your|candidates?|applicants?|work(?:ing)? model)\b", re.I)
_NO_SITE = re.compile(r"\bon-?site (?:gym|parking|canteen|restaurant|caf\w+|support|visits?|customers?|clients?|interviews?|creche|nursery)\b|\b(?:ms|microsoft|back|front|home|head) office\b|\boffice (?:365|suite|software|skills|package|tools|manag\w+|admin\w*|equipment|products?|supplies|budget|furniture|applications?)\b", re.I)
_UNSURE = re.compile(r"\b(?:(?:required|expected|asked|need|needs|have|has) to|must)\b[^.;\n]{0,60}?\b(?:office|offices|on-?site|in[- ]person|hq|headquarters)\b|\b(?:au bureau|im büro|en la oficina|in ufficio|op kantoor|no escritório|w biurze|(?:en )?présentiel|presencial\w*|vor ort)\b", re.I)
_NO_OFFER = re.compile(r"\bremote[- ](?:teams?|first|monitoring|sensing|support|management|patient|access|desktop|control|site|sites|infrastructure|diagnos\w*|learning|deposit|areas?|locations?|communit\w*)\b", re.I)


def _ordered(ways):
    return [w for w in WAYS if w in ways]


def _title_ways(title):
    t = _NO_OFFER.sub(" ", title)
    ways = {w for rx, w in ((r"\bremote(?:ly)?\b|\bwork from home\b|\bwfh\b|\bhome[- ]office\b|\bhome[- ]based\b", "remote"), (r"\bhybrid\b(?! (?:cloud|infrastructure|events?|vehicles?|cars?|it)\b)", "hybrid"),
                            (r"\bon-?site\b|\bin the office\b|\boffice[- ]based\b", "onsite")) if re.search(rx, t, re.I)}
    return ways - {"remote"} if "hybrid" in ways and not re.search(r"\bremote\s*(?:or|/)\s*hybrid|hybrid\s*(?:or|/)\s*remote", t, re.I) else ways


_JOINS = {"/", "|", "\n", "·", "•"}


def _location_ways(location):
    """[(way or "", places)] of the location, one for each piece that says something."""
    rows = []
    for p in _pieces(_NO_OFFER.sub(" ", location)):
        ways = set(p.ways)
        if "hybrid" in ways or "onsite" in ways:           # "Remote (hybrid)" is hybrid
            ways -= {"remote"}
        if not ways and not p.places:
            continue
        way = _ordered(ways)[0] if len(ways) == 1 else "hybrid" if ways else ""
        last = rows[-1] if rows else None
        if last and p.sep in _JOINS and (last[0] and not last[1] and p.places and not way):
            last[1] += p.places                            # "Remote / Dublin, Ireland" is one thing
            last[2] += p.out
        elif last and last[0] == "remote" and last[1] and p.places and not way and not any(q["city"] for q in [*last[1], *p.places]):
            last[1] += p.places                            # "Remote (US or Canada)"
            last[2] += p.out
        elif last and way in ("hybrid", "onsite") and not p.places and last[1]:
            rows.append([way, list(last[1]), list(p.out)])  # "Cork, remote or hybrid"
        elif last and p.sep in _JOINS and way and not p.places and last[1] and not last[0]:
            last[0] = way                                  # "Dublin, Ireland | Hybrid"
        else:
            rows.append([way, list(p.places), list(p.out)])
    return rows


def _office_days(text):
    """What a posting says about days in the office: (days, hybrid, office, choice, unsure). choice: all of it leaves the choice to stay at home;
    unsure: attendance is asked for, and how often is not clear."""
    days = hybrid = office = unsure = free = False
    either = any(_EITHER.search(s) and not _OTHERS.search(s) for s in _sentences(text))
    for s in _sentences(text):
        s = _NO_SITE.sub(" ", s.replace("’", "'"))
        if _OTHERS.search(s) and not _THIS_JOB.search(s):
            continue
        d = next((m for m in _DAYS.finditer(s) if not _NOT_THERE.search(s[:m.start()])), None)
        if not d and _ATTEND.search(s) and not _SOCIAL.search(s):
            d = next((m for m in _WEEKDAYS.finditer(s) if not _NOT_THERE.search(s[:m.start()])), None)
        h, o, u = _HYBRID.search(s), _OFFICE.search(s), _UNSURE.search(s)
        if (d or u or o) and not _OFTEN.search(s) and (_SELDOM.search(s) or d and _AT_FIRST.search(s)):
            continue                                       # once a quarter, or the first weeks
        if d and not h and _ALL_DAYS.search(d[0]):
            d, o = None, d                                 # five days in the office
        if not (d or h or o):
            unsure = unsure or bool(u) and not _CHOICE.search(s) and not _NOT_THERE.search(s[:u.end() - 1])
        elif either or _CHOICE.search(s):
            free = True
            days, hybrid, office = days or bool(d), hybrid or bool(h), office or bool(o)
        else:
            return bool(d), bool(h), bool(o), False, False
    return days, hybrid, office, free or either, unsure


def way_of_working(job):
    """{"ways": ["hybrid"], "said": True}: on-site, hybrid, remote, or several when the person has the choice. said False: nothing is said,
    so it is taken as on-site. unsure (only when it is so): remote, and the text asks for the office without saying how often."""
    job = _job(job)
    text, rows, title = _NO_OFFER.sub(" ", job["text"]), _location_ways(job["location"]), _title_ways(job["title"])
    ways = {w for w, *_ in rows if w}
    if ways and any(not w and places for w, places, _ in rows):
        ways.add("onsite")                                 # "Vancouver, BC or remote in Canada"
    ways |= title
    if "hybrid" in title and not any(w == "remote" for w, *_ in rows):
        ways -= {"onsite"}
    days, hybrid, office, choice, unsure = _office_days(text)
    if ways:
        if "remote" in ways and (days or hybrid or office) and not choice:
            ways = ways - {"remote"} | ({"hybrid"} if days or hybrid else {"onsite"})
        return {"ways": _ordered(ways), "said": True, **({"unsure": True} if unsure and "remote" in ways and not choice else {})}
    remote = _REMOTE.search(text) and not re.search(r"\bnot (?:a |an )?(?:fully )?remote\b", text, re.I)
    if days or hybrid or office:
        ways = {"hybrid"} if days or hybrid else {"onsite"}
        if remote and choice:
            ways.add("remote")
    elif remote:
        ways = {"remote"}
        if unsure and not choice:
            return {"ways": ["remote"], "said": True, "unsure": True}
    return {"ways": _ordered(ways) or ["onsite"], "said": bool(ways)}


# ----------------------------------------------------------- remote, where --
_WHO = r"(?:people|candidates?|applicants?|applications?|residents?|those|talent|employees|someone|anyone|individuals|contractors|team members)"
_LIVE = r"(?:live|living|reside|residing|resident|be based|based|be located|located|be living|be residing|be resident|be domiciled|work from|be physically (?:located|present)|be|remain)"
_THESE = r"(?:one of )?(?:(?:the following|these|our|the) (?:approved |eligible |supported )?(?:countries|locations|places|states|regions)\s*:?\s*)?"
_IN = re.compile(rf"\b(?:must|need to|needs to|should|have to|has to|required to|requires? you to)\s+(?:[\w-]+\s+){{0,3}}?{_LIVE}\s+(?:[\w-]+\s+){{0,2}}?(?:in|within|from)\s+"
                 rf"|\b(?:{_WHO}|you|role|position|job)\s+(?:who |that )?(?:must be |should be |need to be |are |is |can be |has to be |to be |be )?(?:currently |already |permanently |ideally )?(?:based|located|living|residing|resident)\s+(?:anywhere )?(?:in|within)\s+"
                 rf"|\b(?:only )?(?:open|available|offered|limited|restricted)\s+(?:only )?(?:to|for|in)\s+(?:only )?(?:(?:remote )?{_WHO}\s+)?(?:(?:who are |currently )?(?:based |located |living |residing )?(?:anywhere )?(?:in|within|from|of)\s+)?"
                 rf"|\b(?:only|exclusively)\s+(?:hire|hiring|employ|accept\w*|consider\w*|recruit\w*)?\s*(?:{_WHO}\s+)?(?:(?:based|located|living|residing)\s+)?(?:in|within|from)\s+"
                 rf"|\b(?:hire|hiring|employ|recruit)\w*\s+(?:{_WHO}\s+)?only\s+(?:in|within|from)\s+"
                 rf"|\bremote(?:ly)?,?\s+(?:from |but |anywhere )?(?:within|in|across|from)\s+"
                 rf"|\bwork (?:remotely |from home )?from anywhere (?:in|within)\s+|\banywhere (?:in|within)\s+"
                 rf"|\b{_WHO}\s+who (?:currently |already |permanently )?(?:live|reside|are based|are located|are resident)\s+in\s+"
                 rf"|\blocation\s*:\s*(?:fully )?remote\b\W{{0,4}}(?:in |from |within )?", re.I)
_PERSON = re.compile(rf"(?!customer|client){_WHO}\b", re.I)
def _names_rx():
    """The names of countries, areas and the states of the US and Canada as a posting writes them."""
    names = [x for l in LANDS.values() for x in (l["n"], *l.get("a", []))] + [x for k, a in AREAS.items() if k != "ANY" for x in (a["n"], *a.get("a", []))]
    names += [x for cc in ("US", "CA") for x in LANDS[cc]["st"].values()]
    return "(?:" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + ")"


_LN = _names_rx()
_LNS = rf"(?:the )?{_LN}(?:\s*(?:,|/|&|\bor\b|\band\b)\s*(?:the )?{_LN})*"
_ONE = r"(?:candidates?|applicants?|residents?|talent|individuals|contractors?|roles?|positions?|job)"
# "US only", "UK-based remote role", "US remote" and "Remote (US)": in the text and in the title
_LAND_ONLY = re.compile(rf"(?<![\w-])({_LNS})(?:[\s-]+(?i:only)\b(?=\s*(?:$|[^\w\s]|(?i:{_ONE}|remote|based|please|for|at)\b))|[\s-]+(?i:based)\s+(?:\w+\s+)?(?i:{_ONE}|remote(?! team)|only)\b|[\s-]+(?i:remote)(?=\s*(?:$|[)\]])|\s+(?i:{_ONE}|only)\b))")
_REMOTE_LAND = re.compile(rf"\b(?i:remote)\s*(?:[(\[,:/]|[-–—])\s*(?i:within |in |from )?({_LNS})\s*(?i:only)?\s*(?=$|[)\].,;:|])")
_AT_LAND = re.compile(rf"^\W*(?i:(?:job |work |role |position |candidate |your )?locations?)\s*[:–—-]\s*({_LNS})\s*(?=$|[(.;|,])")
_IN_TOO = re.compile(r"\b(?:only|just)\s+(?:be\s+)?(?:able to|can|currently|allowed to|permitted to|looking to|set up to)\s+(?:currently\s+)?(?:hire|hiring|employ|recruit|accept|consider|engage|onboard)\b[^.;\n]{0,40}?\b(?:in|within|from)\s+"
                     r"|\b(?:hiring|recruiting)\s+(?:\w+\s+){0,2}?(?:in|within|from)\s+(?=[^.;\n]{2,40}?\bfor (?:this|the) (?:role|position|job|opening|vacancy)\b)"
                     r"|\bhome[- ]based\s+(?:\w+\s+){0,2}?(?:in|within)\s+|\b(?:performed|done|carried out|worked)\s+(?:\w+\s+){0,2}?(?:from|within)\s+(?:any(?:where)?\s+(?:in\s+)?)?"
                     r"|\b(?:wohnsitz|wohnhaft|ansässig)\b[^.;\n]{0,15}?\bin\s+|\b(?:residir|residencia|residente|vivir)\s+(?:\w+\s+)?en\s+|\b(?:résider|résidence|résidant|résidez|habiter|vivre|domicilié\w*)\s+(?:\w+\s+)?(?:en|au|aux|à|dans)\s+", re.I)
# sentences about pay, benefits, data or the product: the country in them is not the one of the job, unless they say must
_ASIDE = re.compile(r"\b(?:compensation|salar(?:y|ies)|pay|ranges?|bonus|insurance|benefits?|perks?|401\(?k\)?|pension|holidays?|leave|privacy|notice|disclosures?|e-?verify|equal opportunit\w+|products?|platform|software|app|services?|customers?|clients?|sell|selling)\b", re.I)
_BINDING = re.compile(r"\b(?:must|cannot|can't|need(?:s|ed)? to|required|has to|have to|restricted|limited to|only (?:open|hire|hiring|consider\w*|accept\w*|for|to|in|candidates?|applicants?))\b", re.I)
_NOT_IN = re.compile(rf"\b(?:cannot|can ?not|can'?t|can’t|unable to|not able to|do not|don'?t|don’t|will not|won'?t|won’t|not currently|currently not|not)\s+(?:currently |yet |be able to |able to )?(?:hire|hiring|employ|employing|recruit|recruiting|accept\w*|consider\w*|support|engage)\b[^.;\n]{{0,40}}?\b(?:in|from|within|of)\s+"
                     rf"|\bnot (?:open|available)\s+(?:to|for|in)\s+(?:{_WHO}\s+)?(?:(?:based |located |living |residing )?(?:in|within|from|of)\s+)?"
                     rf"|\b{_WHO}\s+(?:of|from|in|(?:based|living|located|residing)\s+(?:in|within))\s+(?=[^.;\n]{{2,60}}?\b(?:(?:are|is|will|can)(?: \w+)? ?not (?:be )?(?:accepted|considered|able|hired|allowed|permitted|supported|eligible(?! for (?!this|the (?:role|position|job))))|ineligible|excluded|cannot (?:apply|be (?:considered|hired|accepted|employed))))"
                     r"|\b(?:no|not|don't|don’t|without)\s+(?:currently\s+|yet\s+)?(?:have\s+|having\s+)?(?:an?\s+|any\s+|our\s+own\s+)?(?:legal\s+|local\s+|registered\s+)*(?:entity|entities|payroll|presence|establishment)\s+in\s+"
                     rf"|\b(?:excluding|with the exception of|except(?: for)?|other than)\s+", re.I)
_COMPANY = re.compile(r"\b(?:we|we're|we’re|our (?:company|team|head ?office|offices?|headquarters|founders?|customers?|clients?|investors?|parent)|company|headquarter\w*|hq|offices? (?:in|are)|founded|start-?up|customers?|clients?|investors?)\b", re.I)
_STRICT = re.compile(r"\b(?:must|only|cannot|need to|required?|have to|applicants?|candidates?)\b", re.I)
_STOP_AT = re.compile(r"[.;:!?\n]|\b(?:who|whose|with|where|because|since|as|but(?! not)|while|due|unless|so|if|so that|to (?!be)|for|we|you|and (?:be|have|must|able|you|we|work|speak|are|hold|can|will|our|a|an|fluent)|in order|during|at least|without)\b", re.I)


def _dots(text):
    """U.S. is US."""
    return re.sub(r"\b((?:[A-Za-z]\.){2,})", lambda m: m[1].replace(".", "") + (" " if text[m.end():m.end() + 1].isalnum() else ""), text)


@functools.lru_cache(maxsize=64)
def _sentences(text):
    """The text in sentences. U.S. and St. are not the end of one."""
    text = _dots(text)
    text = re.sub(r"\b(St|Co|Inc|Ltd|No|approx|incl|excl|e\.g|i\.e)\.(?=\s)", r"\1", text)
    return tuple(s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\"“•*-])|[\n•]+", text) if s.strip())


def _named(text, end=140):
    """The places at the start of a text, up to where something else begins: (places, what is taken out)."""
    text = re.sub(rf"(?i)^{_THESE}", "", text[:end])
    codes = re.match(r"(?:the (?:states? of )?)?([A-Z]{2}(?:(?:\s*,\s*(?:or |and )?|\s*/\s*|\s*&\s*|\s+(?:or|and)\s+)[A-Z]{2})*)\b", text)
    codes = re.findall("[A-Z]{2}", codes[1]) if codes else []
    if codes and all(x in LANDS["US"]["st"] for x in codes) and any(x not in LANDS for x in codes):    # "TX, CA or NY"
        return [_place("US", x) for x in codes], []
    m = _STOP_AT.search(text)
    text = text[:m.start()] if m else text
    return [q for p in _pieces(text, "", True) for q in p.places], [x for p in _pieces(text, "", True) for x in p.out]


def _whole(p):
    """The area that a place means for remote work: a town stands for its country, a US or Canadian state stays."""
    if p["maybe"]:
        return {**p, "maybe": [_whole(m) for m in p["maybe"]]}
    if p["city"] and p["cc"]:
        return _place(p["cc"], text=p["text"])
    return p


def remote_area(job):
    """{"in": [places], "not": [places], "said": True}: from where a remote job can be done."""
    job = _job(job)
    rows = _location_ways(job["location"])
    said = [r for r in rows if r[0] == "remote"] or [r for r in rows if not r[0]]
    here, out = [_whole(p) for r in said for p in r[1]], [cc for r in said for cc in r[2] if "-" not in cc and not any(p["area"] for p in r[1])]
    there, states = [], [_place(*x.split("-")) for r in said for x in r[2] if "-" in x]
    named = lambda text: [_whole(p) for p in _of(text) if p["cc"] or p["area"]]
    for rx in (_LAND_ONLY, _REMOTE_LAND):
        there += [p for m in rx.finditer(_dots(job["title"])) for p in named(m[1])]
    for s in _sentences(job["text"]):
        taken, aside = [], _ASIDE.search(s) and not _BINDING.search(s)
        if not aside:
            there += [p for rx in (_LAND_ONLY, _REMOTE_LAND) for m in rx.finditer(s) for p in named(m[1])]
            at = _AT_LAND.search(s)
            there += named(at[1]) if at and not re.search(r"\b(?:remote|hybrid|anywhere|worldwide)\b", s, re.I) else []
        for m in _NOT_IN.finditer(s):
            places, _ = _named(s[m.end():])
            states += [p for p in places if p["cc"] and p["st"] and not p["city"]]
            out += [cc for p in places if not p["maybe"] and not p["city"] and not p["st"] for cc in _lands(p)]
            taken.append(m.span())
        for m in [] if aside else _IN_TOO.finditer(s):
            if not any(a <= m.start() < b for a, b in taken):
                there += [_whole(p) for p in _named(s[m.end():])[0] if p["cc"] or p["area"]]
        for m in [] if aside else _IN.finditer(s):
            if any(a <= m.start() < b for a, b in taken) or re.search(r"\b(?:not|never|don'?t|no need to)\s+(?:\w+\s+)?$", s[max(0, m.start() - 40):m.start()], re.I):
                continue
            if not _PERSON.match(m[0]) and _COMPANY.search(s[max(0, m.start() - 40):m.end()]) and not _STRICT.search(s[max(0, m.start() - 60):m.end()]):
                continue
            places, more = _named(s[m.end():])
            there += [_whole(p) for p in places if p["cc"] or p["area"]]
            out += [cc for cc in more if "-" not in cc] if not any(p["area"] for p in places) else []
    if there and here:                                     # the narrower one counts
        clear, both = [p for p in here if not p["maybe"]], []
        for a in there:
            for b in clear:
                both += [a] if inside(a, b) else [b] if inside(b, a) else \
                    [min((a, b), key=lambda p: len(_lands(p)))] if a["area"] and b["area"] and touches(a, b) else []
        here = both or there
    if not here and not there:                             # a remote job that asks for the right to work in one country is a job there
        there = [_place(area=x) if x in AREAS else _place(x) for x in sponsor_words(job["text"])["must"]]
    here = list({_same(p): p for p in here or there}.values())
    out = [_place(cc) for cc in dict.fromkeys(out) if not any(p.get("without") and cc in p["without"] for p in here)]
    return {"in": here, "not": out + list({_same(p): p for p in states}.values()), "said": bool(here or out)}


# ---------------------------------------------------- right to work, sponsor --
def _line(rights, *ccs):
    return next((x for cc in ccs for x in rights if x.get("cc") == cc), None)


def may_work(cc, me):
    """The line of the right to work that counts for a country, or None = not noted. The country's own, then EU or EEA, then "*"."""
    if not cc:
        return None
    unions = [u for u in ("EU", "EEA") if cc == u or cc in LANDS and cc in _codes_in(u)]
    line = _line(me.get("rights") or [], cc, *unions, "*")
    return line if line and isinstance(line.get("may"), bool) else None


def _citizen(cc, me):
    """Is the person noted as a citizen of this country? For the EU: on the line of the EU or of any of its countries."""
    rights = me.get("rights") or []
    if cc in AREAS:
        return any(x.get("citizen") and (x["cc"] == cc or cc in ("EU", "EEA") and x["cc"] in ("EU", "EEA") or x["cc"] in _codes_in(cc)) for x in rights)
    return bool((may_work(cc, me) or {}).get("citizen"))


_PEOPLE = {k: v.split("/") for k, _, v in (x.strip().partition(" ") for x in """US American, GB British/UK, IE Irish, CA Canadian, AU Australian, IN Indian, DE German, FR French, NZ New Zealand, SG Singaporean,
 CH Swiss, NL Dutch, ES Spanish, IT Italian, AE Emirati/UAE, SA Saudi Arabian/Saudi, ZA South African, PL Polish, PT Portuguese, SE Swedish, NO Norwegian, DK Danish, FI Finnish, BE Belgian, AT Austrian,
 JP Japanese, IL Israeli, AF Afghan, AL Albanian, DZ Algerian, AR Argentinian/Argentine, AM Armenian, AZ Azerbaijani, BH Bahraini, BD Bangladeshi, BY Belarusian, BO Bolivian, BA Bosnian, BR Brazilian, BG Bulgarian,
 KH Cambodian, CM Cameroonian, CL Chilean, CN Chinese, CO Colombian, CR Costa Rican, HR Croatian, CU Cuban, CY Cypriot, CZ Czech, EC Ecuadorian, EG Egyptian, EE Estonian, ET Ethiopian, GE Georgian, GH Ghanaian,
 GR Greek, HU Hungarian, IS Icelandic, ID Indonesian, IR Iranian, IQ Iraqi, JM Jamaican, JO Jordanian, KZ Kazakh, KE Kenyan, KR South Korean/Korean, KW Kuwaiti, LV Latvian, LB Lebanese, LT Lithuanian,
 LU Luxembourgish, MY Malaysian, MT Maltese, MX Mexican, MA Moroccan, NP Nepali/Nepalese, NG Nigerian, OM Omani, PK Pakistani, PE Peruvian, PH Filipino/Philippine, QA Qatari, RO Romanian, RU Russian,
 SN Senegalese, RS Serbian, SK Slovak/Slovakian, SI Slovenian, LK Sri Lankan, SY Syrian, TW Taiwanese, TZ Tanzanian, TH Thai, TN Tunisian, TR Turkish, UG Ugandan, UA Ukrainian, UY Uruguayan, VE Venezuelan,
 VN Vietnamese, ZM Zambian, ZW Zimbabwean, EU European Union/European/EEA/EU, GCC GCC/Gulf""".replace("\n", " ").split(","))}
_OF = {n.lower(): cc for cc, l in LANDS.items() for n in (l["n"], *l.get("a", [])) if n != "Georgia"}   # german, uk, usa, gcc: the country or area
_OF.update({n.lower(): cc for cc, v in _PEOPLE.items() for n in v})
_ADJ = "(?:" + "|".join(sorted(map(re.escape, _OF), key=len, reverse=True)) + ")"
_ADJS = rf"{_ADJ}(?:\s*(?:,|/|&|\bor\b|\band\b)\s*(?:an? |the )?{_ADJ})*"
# "Irish or EU citizens", "UK passport", "German national" (not "national accounts"), "citizens of Singapore", "Citizenship: United States", "US persons"
_CITIZENS = re.compile(rf"(?<![\w-])({_ADJS})[\s-]+(?:citizens?(?:hip)?\b|nationals\b|national\b(?=\s*(?:$|[^\w\s]|(?:or|and|with|who|only|living|based|is|can|may|will)\b))|passports?\b)"
                       rf"|\bcitizens?(?:hip)?\s*(?:(?:of|in)\s+(?:the )?|[:–-]\s*)({_ADJS})(?!\w)|\bpassport (?:of|from) (?:the )?({_ADJS})(?!\w)", re.I)
_NOUNS = {**{v[0].lower() + "s": cc for cc, v in _PEOPLE.items() if len(cc) == 2 and " " not in v[0] and v[0][-1] in "ino"}, "saudis": "SA", "emiratis": "AE", "sri lankans": "LK", "south africans": "ZA",
          "new zealanders": "NZ", "kiwis": "NZ", "danes": "DK", "swedes": "SE", "finns": "FI", "poles": "PL", "spaniards": "ES", "britons": "GB", "czechs": "CZ", "slovaks": "SK", "greeks": "GR", "thais": "TH"}
_NOUNS.pop("european unions", None)
_NOUN = "(" + "|".join(sorted(_NOUNS, key=len, reverse=True)) + ")"
_FOLK = re.compile(rf"\b{_NOUN}\b(?:\s*(?:and|or|&|/)\s*PRs?)?\s+only\b|\bonly\s+(?:for |open to |to )?{_NOUN}\b|\b(?:role|position|job|vacancy|opening)\b[^.;\n]{{0,20}}?\b(?:for|to)\s+{_NOUN}\b", re.I)
_WITH_THEM = re.compile(rf"\b(?:with|serv\w+|help\w*|support\w*|assist\w*|advis\w+|among|sell\w* to)\s+(?:\w+\s+)?(?={_ADJS}\s+(?:citizens|nationals)\b)[^,.;]*", re.I)   # customers


def _lands_in(text):
    """The countries (or EU, GCC) of "Irish or EU"."""
    return list(dict.fromkeys(_OF[m[0].lower()] for m in re.finditer(rf"(?<!\w){_ADJ}(?!\w)", text or "", re.I)))


def _citizens_of(text):
    """The countries whose citizens a text names: "Irish or EU citizens", "Emiratis only", "Citizenship: United States"."""
    text = _dots(text)
    out = [cc for m in _CITIZENS.finditer(text) for cc in _lands_in(m[1] or m[2] or m[3])]
    return list(dict.fromkeys(out + [_NOUNS[(m[1] or m[2] or m[3]).lower()] for m in _FOLK.finditer(text)]))


def _whose(before):
    """The country of an adjective at the end of a text, in front of "work permit". us in small letters is a word."""
    m = re.search(rf"(?<![\w-])({_ADJS})[\s-]+(?:(?!(?:and|or|with|in|to|have|has|a|an|for|your|the)\b)[a-z]\w*\s+){{0,2}}$", before, re.I)
    return [] if not m or len(m[1]) < 4 and m[1].islower() else _lands_in(m[1])


_HARD_WORD = re.compile(r"\b(?:only|must|required?|requires|requirement|mandatory|restricted|limited to|exclusively|need to be|has to be|have to be|needed|necessary|essential)\b|\bcitizenship\s*[:–-]|\b(?:reserved|open) (?:for|to)\b|\b(?:role|position|job|vacancy|opening) is for\b", re.I)
_OR_PERMIT = re.compile(r"\b(?:or|and|/)\b[^.;]{0,60}\b(?:permit|visa|right to work|authori[sz]\w*|eligib\w*|stamp|settled|green card|permanent residen\w*|(?<!permanent )residence permit\w*)", re.I)
_CLEAR = re.compile(r"\b(?:security|active|secret|government|vetting|sc|dv|nato|ts/sci|ts|public trust)\s+(?:\w+\s+)?clear(?:ance|ed)\b|\bclearance\s+(?:is )?(?:required|level|needed)|\b(?:hold|obtain|have|possess|maintain|get)\s+(?:an?\s+)?(?:active\s+|valid\s+)?clearance\b|\bTS/SCI\b", re.I)
# a permit counts in its own country: (name, country, words); "" = the country named beside it, else the one of the job
_PERMITS = (("Stamp 4", "IE", re.compile(r"\bstamp\s*(?:4|four)\b", re.I)),
            ("a green card", "US", re.compile(r"\b(?i:green[- ]cards?)\b|\bGC\b(?=[^.\n]{0,12}(?i:only|holders?))|\b(?i:only)\s+(?:USC|GC)\b|\bUSC\b[^.\n]{0,20}\b(?i:only)\b")),
            ("the status of a US person", "US", re.compile(r"\bUS persons?\b", re.I)),
            ("settled status", "GB", re.compile(r"\b(?:settled status|indefinite leave to remain|ILR)\b", re.I)),
            ("permanent residence", "", re.compile(r"\b(?i:permanent residen(?:ts?|ce|cy))\b|\b(?i:citizens?)\s*(?i:or|and|&|/)\s*(?:PRs?\b|(?i:(?:lawful |legal )?residents?)\b)|\bPRs?\s*(?i:or|and|&|/)\s*(?i:citizens?)\b|\bPRs? (?i:only|holders?)\b")))
_ALSO_OK = re.compile(r"\bstamp\s*(?:1|2|3|5)|\b(?:any|other|valid|appropriate|existing|current)\s+(?:\w+\s+)?(?:visa|work permit|permit|work authori[sz]ation)|\bor (?:a |an )?(?:\w+\s+)?(?:visa|work permit|work authori[sz]ation|right to work)|\bor (?:be |are )?(?:\w+\s+)?(?:authori[sz]ed|eligible|entitled|permitted)\b", re.I)
_SOFT = re.compile(r"\b(?:a plus|advantage|preference|priorit\w+|encouraged|nice to have|not (?:required|needed|necessary)|desirable|preferred|preferable|bonus|no [\w ]{0,20}(?:required|needed)|welcome)\b", re.I)
_NO_NEG = r"(?:not|unable|cannot|can'?t|can’t|won'?t|won’t|don'?t|don’t|doesn'?t|doesn’t|never|no longer|neither|isn'?t|isn’t|unfortunately)"
_SPONSOR_NO = re.compile(rf"\bno (?:\w+\s+){{0,3}}sponsor(?:ship|ing)?\b|\b{_NO_NEG}\b[^.;\n]{{0,70}}?\bsponsor(?:ship|ing)?\b(?! (?:team|event|deal|package))|\bwithout (?:the )?(?:need(?:ing)? (?:for |of )?|requir\w+ |any )?(?:an? )?(?:\w+\s+){{0,3}}sponsor(?:ship)?\b"
                         r"|\bsponsorship (?:is |will )?(?:not|n't|unavailable|isn'?t|cannot|can'?t)\b", re.I)
_HELP = r"(?:visa|immigration|work permit|permit)s?\s+(?:support|assistance|help)"
_SPONSOR_NOT = re.compile(rf"\b(?:sponsor(?:ship|ed)?|{_HELP})\b(?:\s+(?:is|available|offered|provided|possible|support))*\s*[:?–—-]+\s*(?:no\b|none\b|not\b|n/?a\b|unavailable)|\b(?:no|{_NO_NEG})\b[^.;\n]{{0,60}}?\b{_HELP}\b|\bno h-?1-?b\b"
                          r"|\b(?:need|requir)\w*\s+(?:\w+\s+){0,3}?sponsor\w*[^.\n]{0,60}?\b(?:should not|cannot|can'?t|will not|won'?t|are not|do not|don'?t)\s+(?:be |to )?(?:appl\w+|considered|eligible|accepted|proceed\w*|hired)", re.I)
_IF_NOT = re.compile(r"\bif (?:you|they|candidates|applicants)\b[^,.;]*\b(?:not|n't|n’t|no|need|require)\b[^,.;]*,", re.I)       # "If you have no permit, we sponsor one"
_VISA = re.compile(r"\b(?:visas?|work permits?|permits?|immigration|work authori[sz]ation|h-?1b|skilled worker|relocation|employment pass|right to work|critical skills|blue card)\b", re.I)
_SPONSOR_YES = re.compile(r"\bsponsor(?:ship|s|ing|ed)?\b|\b(?:visa|immigration|work permit) (?:support|assistance|help)\b|\b(?:help|support|assist)\w*(?: you)? with (?:your |the |a )?(?:visa|work permit|immigration|blue card)", re.I)
_NOT_VISA = re.compile(r"\bsponsored (?:products?|brands?|display|ads?|content|posts?|links?|listings?|search|placements?|by|events?|articles?|messag\w*|tv)\b|\bsponsor(?:ing|s)? (?:local|events?|teams?|the|a|an|conferences?|sports?|charit\w*|communit\w*)\b"
                       r"|\b(?:event|sports?|executive|brand|corporate|clinical|trade show|conference|media|study|project|commercial|podcast|festival|stadium)s? sponsor(?:ship|s|ing)?\b"
                       r"|\bsponsorships? (?:sales|deals?|packages?|partners?\w*|revenue|inventory|manager|executive|activation|opportunit\w*|agreements?|proposals?|assets?|budgets?|rights|experience|background|skills)\b", re.I)
_MUST_WORK = re.compile(r"\b(?:right|eligib\w+|entitle\w+|permission|authori[sz]\w+|permitted|allowed) (?:to (?:live and )?work|for employment)\b|\bwork authori[sz]ation\b|\bvalid (?:\w+\s+){0,2}(?:work permit|work visa|visa)\b|\bright[- ]to[- ]work\b"
                        r"|\b(?:full |unrestricted |existing |valid )*work(?:ing)? rights\b|\bwork permits?\b(?=[^.;\n]{0,25}\b(?:must|required|mandatory|needed|necessary|essential)\b)"
                        r"|\b(?:arbeitserlaubnis|arbeitsgenehmigung)\b(?=[^.;\n]{0,60}\b(?:erforderlich|notwendig|voraussetzung|zwingend|benötigt|nötig)\b)|\bgültige (?:arbeitserlaubnis|arbeitsgenehmigung)\b"
                        r"|\bpermis de travail\b(?=[^.;\n]{0,40}\b(?:valide|valable|obligatoire|requis|exigé|nécessaire)\b)|\bpermiso de trabajo\b(?=[^.;\n]{0,40}\b(?:vigente|válido|necesario|obligatorio|imprescindible|requerido)\b)", re.I)
_CHECK_ONLY = re.compile(r"\bregardless\b|\bright[- ]to[- ]work (?:checks?|documents?)\b|\bwe (?:will |can )?(?:help|support|assist)", re.I)


def sponsor_words(text, cc=""):
    """{"offer": "yes", "no" or "", "must": ["GB"], "hard": [["citizen", "US"], ["clearance", ""], ["permit", "Stamp 4"]]}. cc: the country of the
    job, for sentences that name none. "IE|EU": a citizen of one of them is enough. A permit has a third word when the text names its country."""
    offer, must, hard = set(), [], []
    text = re.sub(r"(?i)\b(sponsorship|visa support)( [^.\n?:]{0,30})?\s*(?:\?|:|:?\s*\n)\s*(?=(?:no|not|none|yes)\b)", r"\1\2: ", str(text or ""))   # a table: "Visa sponsorship" and below it "No"
    for s in _sentences(text):
        clean = _IF_NOT.sub(" ", _NOT_VISA.sub(" ", s))
        if _SPONSOR_NO.search(clean) or _SPONSOR_NOT.search(clean):
            offer.add("no")
        elif any(_SPONSOR_YES.search(x) and not re.search(rf"\b(?:no|{_NO_NEG})\b", x, re.I) for x in re.split("[,;]", clean)) and _VISA.search(clean) and not re.search(r"\b(?:will|do|would) you\b[^?]*\?", clean, re.I):
            offer.add("yes")
        soft = _SOFT.search(s)
        if _CLEAR.search(s) and not soft and not (_OTHERS.search(s) and not _BINDING.search(s) and not _THIS_JOB.search(s)):
            hard.append(["clearance", ""])
        people, permits = _citizens_of(_WITH_THEM.sub(" ", s)), [(name, land) for name, land, rx in _PERMITS if rx.search(s)]
        if permits and not _ALSO_OK.search(s) and not soft:
            name, land = permits[0]
            hard.append(["permit", name, *([] if land or not people else people[:1])])
        elif people and not permits and _HARD_WORD.search(s) and not _OR_PERMIT.search(s) and not soft:
            hard.append(["citizen", "|".join(people)])
        for m in _MUST_WORK.finditer(s):
            if _CHECK_ONLY.search(s):
                break
            places, _ = _named(re.sub(r"^\s*(?:legally |permanently )?(?:in|within|for|für|en|au|para|pour)\s+", "", s[m.end():m.end() + 80]))
            named = [p["cc"] or p["area"] for p in places if p["cc"] or p["area"]]
            if not named:                                  # "US work authorization"
                named = _whose(s[max(0, m.start() - 60):m.start()]) or next((_whose(m[0][:k.start()]) for k in re.finditer(r"\b(?:work|permit|visa)", m[0], re.I) if k.start()), [])
            must += named or [cc] if named or cc else []
    order = {"citizen": 0, "clearance": 1, "permit": 2}
    hard = sorted([list(x) for x in dict.fromkeys(map(tuple, hard))], key=lambda x: order[x[0]])
    return {"offer": "no" if "no" in offer else "yes" if offer else "", "must": list(dict.fromkeys(must)), "hard": hard}


# --------------------------------------------------------------- languages --
_TONGUE = "|".join(sorted((re.escape(x) for x in LANGS for x in [x, *LANGS[x]]), key=len, reverse=True))
_LANG_BY = {x.lower(): name for name, more in LANGS.items() for x in [name, *more]}
_LANG_BY.update({"jlpt": "Japanese", "hsk": "Mandarin", "topik": "Korean", "nordic": "Nordic", "scandinavian": "Nordic", "englisch": "English", "französisch": "French", "spanisch": "Spanish",
                 "italienisch": "Italian", "niederländisch": "Dutch", "polnisch": "Polish"})
_NORDIC = ["Danish", "Finnish", "Norwegian", "Swedish"]    # "Nordic speaking": one of them
_LANG = re.compile(rf"(?<![\w-])(?:{_TONGUE})(?!\w)(?! (?:your|the|our|up)\b)|\b(?:{_TONGUE}|Englisch|Französisch|Spanisch|Italienisch|Niederländisch|Polnisch)(?=(?:sprach)?kenntnis|sprachig)"
                   r"|\bJLPT(?= ?N[1-3]\b)|\bHSK(?= ?[4-6]\b)|\bTOPIK\b|\b(?:Nordic|Scandinavian)(?=[- ](?:speak|language\b|languages\b(?!\s*[:(–-])))")
# in capitals or small letters it counts only beside a word for the level: "FLUENT GERMAN", "german native speaker"
_LANG_ANY = re.compile(rf"(?<![\w-])(?:{_TONGUE})(?!\w)", re.I)
_LEVEL_LEFT = re.compile(r"\b(?:fluent|fluency|native|bilingual|business[- ]level|proficien\w+|speaks?)\s+(?:in\s+)?$", re.I)
_LEVEL_RIGHT = re.compile(r"\s+(?:native|fluent|speak(?:er|ing)|language|skills|c1|c2|b2|(?:is |are )?(?:required|mandatory|essential|a must))\b", re.I)
_LEVEL_ANY = re.compile(r"\b(?:fluen\w+|native|bilingual|level|proficien\w+|speak\w*|language|skills|c1|c2|b2|required|mandatory|essential|must)\b", re.I)


def _tongues(text):
    """The languages that a text names: [(start, end, name)]."""
    out = [(m.start(), m.end(), _LANG_BY[m[0].lower()]) for m in _LANG.finditer(text)]
    if _LEVEL_ANY.search(text):
        have = {a for a, *_ in out}
        out += [(m.start(), m.end(), _LANG_BY[m[0].lower()]) for m in _LANG_ANY.finditer(text)
                if m.start() not in have and (_LEVEL_LEFT.search(text[:m.start()]) or _LEVEL_RIGHT.match(text[m.end():]))]
    return sorted(out)


_NO_LANG = re.compile(r"\s*(?:[-–]?\s*speaking\s+|and [A-Z]\w+\s+|/\s*[A-Z]\w+\s+)?(?:(?:employment|labou?r|tax|corporate|commercial|consumer|data protection|privacy|local|public|private|financial|banking|insurance|property|healthcare|B2B|enterprise)\s+)?(?:legislation|rules|standards|GAAP|VAT|markets?|regions?|territor\w+|offices?|teams?|customers?|clients?|compan\w+|companion|laws?|tax\w*|government|economy|public|banks?|start-?ups?|retail\w*|history|culture"
                      r"|food|cuisine|nationals?|accounts?|holidays?|brands?|partners?|regulat\w+|payroll|sector|citizens?|users?|audiences?|countr\w+|business(?:es)? (?!level|proficien|fluen)|labou?r|privacy|entity|subsidiary|site|website|cities|states?|users|consumers?|passport|industry|firms?|SMEs?|universit\w+"
                      r"|work (?:permits?|visas?|authori[sz]ation)|visas?|residen\w+|driv\w+|licen[cs]es?|leaving cert\w*|(?:or|and|/) \w+ (?:citizens?\w*|nationals?|passport))\b", re.I)
_LANG_MUST = re.compile(r"\b(?:fluen\w*|native|mother[- ]tongue|[bc][12]\b|business[- ]level|professional(?:ly)? (?:level|proficien\w+|working|fluen\w+)|full professional|proficien\w*|required?|requires|requirements?|must|mandatory|essential|necessary|needed|need to|bilingual|speakers?|speaking|speaks?|spoken|"
                        r"excellent|strong|advanced|perfect|very good|good (?:command|knowledge|level)|command of|written and|verbal|verhandlungssicher\w*|flie(?:ß|ss)end\w*|muttersprach\w*|courant|(?:sprach)?kenntnis\w*|sprachig\w*|vloeiende?|uitstekende?|maîtrise|nativo|nativa|fluid[oa]|erforderlich|n[123])\b", re.I)
_LANG_NICE = re.compile(r"\b(?:plus|advantage(?:ous)?|nice[- ]to[- ]haves?|bonus|beneficial|desirable|desired|preferred|preferabl[ey]|asset|welcome|ideally|optional|would be great|helpful|a benefit|appreciated|good to have|(?:willing\w*|eager|ready|happy|open) to learn|von vorteil|wünschenswert|un plus|un atout|souhaité\w*|deseable|valorable|een pré)\b", re.I)
_LANG_NICE_NEXT = re.compile(r"\s*(?:skills? )?[,(–:-]\s*(?:is |would be |as )?(?:an? )?(?:\w+ )?(?:plus|advantage|bonus|asset|nice)\b", re.I)
_LANG_LIST = re.compile(r"\W*(?:required |working )?languages?(?: skills| required| requirements?)?\s*[:–-]\s*", re.I)
_LANG_NONE = re.compile(r"(?:\b(?:no|not|never|without)|\b(?:do|does|is|are|need|wo|ca)n['’]?t)\s+(?!only\b)(?:(?!fluen|native|strong|excellent|good|only)\w+\s+){0,4}$", re.I)
_LANG_NONE_AFTER = re.compile(r"^\s*(?:skills? |language |is |are )*(?:not (?:required|needed|necessary|a must|essential)|isn'?t (?:required|needed|necessary))", re.I)
_ONE_OF = re.compile(r"\b(?:one of|at least one|either|any of|one or more|(?:one|an|any) ?(?:other|additional|more|further|second|extra))\b", re.I)
_LANG_GAP = re.compile(r"\s*(?:\([^)]*\))?\s*(?:,|/|&|and/or|or|and|,\s*(?:or|and)|\+)?\s*(?:fluent |native |also )?", re.I)
_COMMON = {  # small words that only one language has so often: they tell in which language a whole ad is written
    "English": "the and of to in for with you our we is are your will as on be have this or an at by from that",
    "German": "und der die das mit für den ist sie wir ein eine von zu auf im bei deine dein du unsere ihre als werden oder sowie dich nicht",
    "French": "et les des une vous nous dans pour avec sur est votre notre au aux du le la en vos nos qui par être",
    "Spanish": "y los las una para con del por que en el la tu nuestro nuestra es más como se al su experiencia",
    "Italian": "e il di che per con una della nel sono alla gli delle dei del le si nostro nostra è in ti",
    "Portuguese": "e os as uma para com do da em você nossa nosso não que dos das no na é por ao mais seu",
    "Dutch": "en het de een van je voor met wij ons onze op zijn is aan bij jij naar als ook niet te jouw dat",
    "Polish": "i w z na do się że oraz jest dla nie pracy od o nas ze po to twoje naszym lub",
    "Swedish": "och att du som är en för med på av vi till det din ett oss har våra eller kan i",
    "Danish": "og at du som er en for med på af vi til det din et os har vores eller kan dig",
    "Norwegian": "og å du som er en for med på av vi til det din et oss har våre eller kan deg vil",
    "Finnish": "ja on ei että se me olet sinulla sekä tai kanssa myös työ meillä sinun ovat joka",
    "Czech": "a v na je se pro že s do nebo jsme práce máš nabízíme naše tě k si jako",
    "Romanian": "și de la în cu pe o un pentru care este sau din să nostru noastră ai tău",
    "Hungarian": "és a az hogy egy is nem vagy van ha meg munka nálunk csapat számára mint",
    "Turkish": "ve bir için ile bu olarak da de olan çalışma en veya ekip daha gibi iş"}
_COMMON = {k: set(v.split()) for k, v in _COMMON.items()}
_SCRIPTS = (("Japanese", r"[\u3040-\u30ff]", 20), ("Korean", r"[\uac00-\ud7af]", 60), ("Mandarin", r"[\u4e00-\u9fff]", 90), ("Greek", r"[\u0370-\u03ff]", 200),
            ("Russian", r"[\u0400-\u04ff]", 200), ("Arabic", r"[\u0600-\u06ff]", 200), ("Hebrew", r"[\u0590-\u05ff]", 200), ("Thai", r"[\u0e00-\u0e7f]", 200), ("Hindi", r"[\u0900-\u097f]", 200))


def _written_in(text):
    """The language of a posting of 60 words or more, when it is not English."""
    for name, rx, least in _SCRIPTS:
        hits = len(re.findall(rx, text))
        if hits >= least and hits > len(re.findall(r"[A-Za-z]", text)) / 3:
            return "Ukrainian" if name == "Russian" and re.search("[їєґ]", text) else name
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < 60:
        return ""
    share = {k: sum(w in v for w in words) for k, v in _COMMON.items()}
    best = max(share, key=share.get)
    return best if best != "English" and share[best] >= len(words) * .12 and share[best] > 2 * share["English"] else ""


def language_asked(job):
    """{"must": [["German", "Dutch"]], "nice": ["French"]}. One of each inner list is enough."""
    job = _job(job)
    must, nice, title = [], [], job["title"]
    named = _tongues(title)
    for a, b, name in named:
        left, rest = title[:a], title[b:]
        if re.match(r"[-– ]*(?:language |native )?(?:speak(?:ing|ers?)|fluent)\b|\s+languages?\b|\s+(?:(?:customer|client|technical|tech) )?(?:support|service|care)\b", rest, re.I) and not re.match(r"[-– ]*speaking\s+(?:markets?|regions?|countr)", rest, re.I) \
                or re.search(r"\b(?:fluent(?: in)?|native|with|bilingual)\s*$|\blanguages?\s*[:(–-]\s*$", left, re.I) and not _NO_LANG.match(rest):
            must.append([name])
        elif re.search(r"(?:^|[-–(,/|])\s*$", left) and re.match(r"\s*(?:$|[),/|–-])", rest):
            must.append([name])                            # "Customer Support (Danish)"
    if len(must) > 1 and not re.search(r"\band\b|&|\+", title):   # "German or Dutch speaking" names the first one without the word
        must = [sorted({x for g in must for x in g})]
    if re.search(r"\bbilingual\b", title, re.I):
        must = [[name] for *_, name in named]
    elif len(must) == 1:
        k = next((k for k, x in enumerate(named) if x[2] == must[0][0]), 0)
        if k and re.fullmatch(r"\s*(?:or|/)\s*", title[named[k - 1][1]:named[k][0]]):
            must[0].insert(0, named[k - 1][2])
    for sentence in _sentences(job["text"]):
        for s in re.split(r";|\s[-–—]\s", sentence):
            hits, listed = [x for x in _tongues(s) if not _NO_LANG.match(s[x[1]:])], _LANG_LIST.match(s)
            groups = []
            for x in hits:
                note = re.match(r"\s*\(([^)]*)\)", s[x[1]:])   # "German (C1), Spanish (nice to have)"
                if note and (_LANG_NICE.search(note[1]) or _LANG_MUST.search(note[1])):
                    (nice.append if _LANG_NICE.search(note[1]) else lambda n: must.append([n]))(x[2])
                    continue
                gap = s[groups[-1][-1][1]:x[0]] if groups else ""
                if gap.strip() and _LANG_GAP.fullmatch(gap):    # "French, German or Dutch" is one group
                    groups[-1].append(x)
                else:
                    groups.append([x])
            for k, g in enumerate(groups):
                left, right = s[groups[k - 1][-1][1] if k else 0:g[0][0]], s[g[-1][1]:groups[k + 1][0][0] if k + 1 < len(groups) else len(s)]
                if k:                                      # what is between two groups belongs to one of them
                    cut = re.search(r",|\band\b|\bbut\b|\(|\)", left)
                    left = left[cut.end():] if cut else left
                after = right
                if k + 1 < len(groups):
                    cut = re.search(r",|\band\b|\bbut\b|\)", right)
                    right = right[:cut.start()] if cut else right
                inner, near = s[g[0][0]:g[-1][1]], right.split(",")[0]
                names = list(dict.fromkeys(name for *_, name in g))
                if _LANG_NONE.search(left) or _LANG_NONE_AFTER.search(right):
                    continue
                needed = listed or _LANG_MUST.search(left[-60:]) or _LANG_MUST.search(near[:60]) or _LANG_MUST.search(_LANG.sub("", inner))
                if _LANG_NICE.search(left[-60:]) or _LANG_NICE.search(near[:70]) or _LANG_NICE_NEXT.match(after) or not needed and _LANG_NICE.search(right[:70]):
                    nice += names
                elif needed or _LANG_MUST.search(right[:60]):
                    either = (re.search(r"\bor\b|/", inner) or _ONE_OF.search(left)) and not re.search(r"\bbilingual\b", s, re.I)
                    must += [names] if either else [[x] for x in names]
    must = [[y for x in g for y in (_NORDIC if x == "Nordic" else [x])] for g in must]
    other = _written_in(job["text"])
    if other:
        must.append([other])
    must = [list(g) for g in dict.fromkeys(tuple(g) for g in must)]
    return {"must": must, "nice": [x for x in dict.fromkeys(nice) if [x] not in must]}


# --------------------------------------------------------------------- pay --
_SIGNS = {"€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR", "₪": "ILS", "₩": "KRW", "₺": "TRY", "₫": "VND", "₱": "PHP", "฿": "THB", "₦": "NGN", "zł": "PLN", "US$": "USD", "CA$": "CAD",
          "C$": "CAD", "CAD$": "CAD", "A$": "AUD", "AU$": "AUD", "S$": "SGD", "SG$": "SGD", "HK$": "HKD", "NZ$": "NZD", "R$": "BRL", "Rs": "INR", "Fr.": "CHF"}
_CURS = {l["cur"] for l in LANDS.values() if l.get("cur")}
_CUR = "|".join([*sorted((re.escape(x) for x in _SIGNS), key=len, reverse=True), r"\$", r"\bkr\b", rf"\b(?:{'|'.join(sorted(_CURS - {'ALL', 'TOP', 'TRY', 'MOP', 'GEL', 'LAK', 'MAD', 'CUP', 'ANG', 'BAM'}))})\b", r"\beuros?\b"])
_AMOUNT = r"\d{1,2}(?:,\d{2})+,\d{3}(?!\d)|\d{1,3}(?:[.,' \u00a0\u202f]\d{3})+(?!\d)(?:[.,]\d{1,2}(?!\d))?|\d+(?:[.,]\d{1,2}(?!\d))?"
_MONEY = re.compile(rf"(?P<c1>{_CUR})?\s?(?P<a>{_AMOUNT})\s?(?P<k1>k\b|K\b|m\b|M\b|mn\b|bn\b|million\b|billion\b|LPA\b|lakhs?\b)?\s?(?P<c2>{_CUR})?"
                    rf"(?:\s?(?:-|–|—|to|and|up to|à|bis)\s?(?P<c3>{_CUR})?\s?(?P<b>{_AMOUNT})\s?(?P<k2>k\b|K\b|m\b|M\b|mn\b|bn\b|million\b|billion\b|LPA\b|lakhs?\b)?\s?(?P<c4>{_CUR})?)?", re.I)
_PER = (("hour", r"(?:/|\b(?:per|an?|each)\b)\s*(?:hour|hr|h)\b|\bhourly\b|\bp\.?h\.?\b"), ("day", r"(?:/|\b(?:per|a|each)\b)\s*day\b|\bdaily\b|\bday rate\b"), ("week", r"(?:/|\b(?:per|a|each)\b)\s*(?:week|wk)\b|\bweekly\b|\bp\.?w\.?\b"),
        ("month", r"(?:/|\b(?:per|a|each)\b)\s*(?:month|mth|mo)\b|\bmonthly\b|\bp\.?c\.?m\.?\b|\bpro monat\b"), ("year", r"(?:/|\b(?:per|a|each)\b)\s*(?:year|yr|annum)\b|\bannual(?:ly)?\b|\byearly\b|\bp\.?a\.?\b|\bLPA\b|\bpro jahr\b"))
_NO_PAY = re.compile(r"\b(?:rais(?:ed|ing)|fund(?:s|ed|ing)?|revenues?|budgets?|quotas?|ARR|MRR|valu(?:ed|ation)|series [a-e]|invest\w*|turnover|GMV|targets?|deals?|ACV|TCV|pipelines?|portfolio|spend|saved|savings|allowance|stipend|vouchers?|referral|sign[- ]on|"
                     r"signing|equity|insurance|cover|equipment|learning|wellness|per diem|grants?|book of|worth|save[sd]?|saving|gym|memberships?|phone|internet|broadband|meals?|lunch\w*|childcare|commut\w+|software|hardware|market cap|AUM|assets|sales of|sold|generated|managing|accounts?|discount|fees?|training|relocation (?:budget|package|allowance)|donat\w+|customers?|contracts?|price[sd]?|costs?)\b", re.I)
_PERK = re.compile(r"\b(?:gym|memberships?|phone|internet|broadband|meals?|lunch\w*|childcare|commut\w+|allowance|stipend|vouchers?|wellness|learning|training|insurance|equipment)\b", re.I)
_BONUS = re.compile(r"\b(?:bonus(?:es)?|commissions?)\s*(?:of|:|up to|worth|is|\s)*$", re.I)   # a bonus alone is no pay
_PAY_WORD = re.compile(r"\b(?:base|basic|salary|salaries|pay|wages?|compensation|remuneration|package|rate|earn(?:ings)?|gehalt)\b", re.I)
_TOP = re.compile(r"\b(?:OTE|on[- ]target|bonus(?:es)?|commissions?|variable|total comp\w*|total earnings|uncapped)\b", re.I)


def _figure(text, k):
    text = re.sub(r"[ \u00a0\u202f']", "", text)
    if re.fullmatch(r"\d{1,2}(?:,\d{2})+,\d{3}", text):   # 12,00,000 rupees
        text = text.replace(",", "")
    if re.search(r"[.,]\d{3}(?:$|[.,])", text):
        text = re.sub(r"[.,](?=\d{3})", "", text)
    n = float(text.replace(",", "."))
    k = (k or "").lower()
    return n * (1000 if k == "k" else 100000 if k in ("lpa", "lakh", "lakhs") else 1e6 if k in ("m", "mn", "million") else 1e9 if k else 1)


def pay_of(text, cc="", least=None):
    """{"low", "high", "currency", "period"}, or None when no pay is stated. high None: "from 30,000". cc: the country of the job; its dollar is "$".
    least: the lowest pay of the person. A number far below it that no word calls pay is something else."""
    own, found = LANDS.get(cc, {}).get("cur", ""), []
    for s in _sentences(str(text or "")):
        if not re.search(r"\d", s):
            continue
        rows = [m for m in _MONEY.finditer(s) if any(m[g] for g in ("c1", "c2", "c3", "c4"))]
        for n, m in enumerate(rows):
            sign = min((m[g] for g in ("c1", "c2", "c3", "c4") if m[g]), key=lambda x: x == "$")   # "$90,000 CAD" says it
            cur = (own if own in _DOLLARS else "USD") if sign == "$" else (own if own in ("SEK", "NOK", "DKK", "ISK") else "SEK") if sign.lower() == "kr" else \
                "EUR" if sign.lower().startswith("euro") else _SIGNS.get(sign) or next((v for x, v in _SIGNS.items() if x.lower() == sign.lower()), sign.upper())
            k2 = m["k2"] or ""
            k1 = m["k1"] or (k2 if m["b"] and float(re.sub(r"[^\d]", "", m["a"]) or 0) < 1000 else "")
            if (k1 or k2).lower() in ("m", "mn", "bn", "million", "billion"):
                continue
            low = _figure(m["a"], k1)
            high = _figure(m["b"], k2 or (k1 if float(re.sub(r"[^\d]", "", m["b"]) or 0) < 1000 else "")) if m["b"] else low
            if high < low:
                high = low
            left, right = s[rows[n - 1].end() if n else 0:m.start()][-60:], s[m.end():rows[n + 1].start() if n + 1 < len(rows) else len(s)][:50]
            near = re.split(r"[,;(]|\band\b|\bplus\b", left)[-1]
            paid, top = _PAY_WORD.search(left), _TOP.search(near) or re.match(r"\W*(?:gross |per year |a year |p\.?a\.? )?(?:OTE|on[- ]target|bonus|commission|variable|sign)", right, re.I)
            if _BONUS.search(left) or left.rstrip().endswith("(") and _PERK.search(re.split("[,;]", left.rstrip()[:-1])[-1]) or _NO_PAY.search(near) or _NO_PAY.search(re.split(r"[,;.(+]|\bplus\b|\band\b|\bwith\b", right)[0]):
                continue
            after = re.split(r"[,;]", right)[0][:28]
            period = next((p for p, rx in _PER if re.search(rx, after, re.I)), "") or ("year" if (k1 or k2).lower() == "lpa" else "") \
                or next((p for p, rx in _PER if re.search(rx, near, re.I)), "")
            if not period and high >= 10000:
                period = "year"
            if not period:
                continue
            if not m["b"] and (re.search(r"\b(?:from|starting(?: at)?|starts? at|minimum(?: of)?|at least|min\.?|over)\s*$", left, re.I) or re.match(r"\+(?!\s*(?:commission|bonus|OTE|variable|equity|benefits|uncapped))", s[m.end():], re.I)):
                high = None
            if least and not (paid or top or re.search(r"\bbase\b", right, re.I)) and cur == least["currency"] and _a_year(high or low, period) < _a_year(least["amount"], least["period"]) / 4:
                continue
            whole = lambda v: v if v is None else int(v) if v == int(v) else round(v, 2)
            found.append((bool(top), not (paid or re.search(r"\bbase\b", right, re.I)), cur != own, len(found), {"low": whole(low), "high": whole(high), "currency": cur, "period": period}))
    return min(found, key=lambda x: x[:4])[4] if found else None


_DOLLARS = {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "TWD", "JMD", "TTD", "BSD", "BBD", "BZD", "BMD", "KYD", "XCD", "FJD", "NAD", "LRD", "GYD", "SRD", "BND", "SBD"}


def _a_year(n, period):
    return n * PERIODS[period]


# -------------------------------------------------------------------- fits --
_OUT_OF, _KEPT, _OK = 0, 1, 2


def _where_it_fits(job, m):
    """The ways and places of a job against the settings, steps 1 and 2 of fits():
    [{state, why, marks, way, cc, area}], the best first. cc: the country whose right to work counts."""
    said, text = way_of_working(job), job["read"]
    ways, rows, out = said["ways"], _location_ways(job["location"]), []
    want = {"any": set(WAYS), "onsite": {"onsite", "hybrid"}, "remote": {"remote"}}[m["way"]]
    places = [p for _, ps, _ in rows for p in ps]
    unsure = []
    if not want & set(ways):
        if m["way"] == "onsite":
            return [dict(state=_OUT_OF, step=1, why="Fully remote, not on-site or hybrid", marks=[], way="remote", cc="", area=None)]
        if not said["said"]:
            if text:
                return [dict(state=_OUT_OF, step=1, why="It does not say that it is remote", marks=[], way="", cc="", area=None)]
            unsure, ways = ["not known yet if it is remote"], ["remote"]
        else:
            at = _list([_say(p) for p in places][:3])
            return [dict(state=_OUT_OF, step=1, why="Not remote: " + {"onsite": "on-site", "hybrid": "hybrid"}[ways[0]] + (f" in {at}" if at else ""), marks=[], way=ways[0], cc="", area=None)]
    chosen = [_as_place(x) for x in m["places"]]
    for way in [w for w in ways if w in want]:
        if way == "remote":
            r = _remote_fits(job, m, chosen)
            if said.get("unsure") and r["state"] != _OUT_OF:
                r = {**r, "state": _KEPT, "why": r["why"] or _HOW_OFTEN, "kept": [*r["kept"], _HOW_OFTEN]}
            if unsure:                                     # nobody has read yet if it is remote at all
                r = {**r, "step": 1, "why": "It does not say that it is remote"} if r["state"] == _OUT_OF else {**r, "state": _KEPT, "why": unsure[0], "kept": unsure + r["kept"], "marks": []}
            out.append({**r, "way": "" if unsure else way})
            continue
        own = [p for w, ps, _ in rows for p in ps if w == way or not w or (w == "remote" and len(rows) == 1)] or (places if way in ("hybrid", "onsite") else [])
        if not own:
            out.append(dict(state=_KEPT, why="place not stated", marks=[], way=way, cc="", area=None, kept=["place not stated"]))
        for p in own:
            out.append({**_place_fits(p, chosen), "way": way if said["said"] else "", "place": p})
    return sorted(out, key=lambda x: -x["state"])


_HOW_OFTEN = "not clear how often it asks for the office"


def _place_fits(p, chosen):
    row = dict(state=_OK, why="", marks=[], cc=p["cc"], area=None, kept=[])
    if not chosen:
        return {**row, "state": _KEPT, "why": "home not noted", "kept": ["home not noted"]}
    if p["maybe"] or not (p["cc"] or p["area"]):
        if p["maybe"] and not any(touches(x, c) for x in p["maybe"] for c in chosen):
            return {**row, "state": _OUT_OF, "why": f"{p['label']} is not a chosen place"}
        return {**row, "cc": "", "state": _KEPT, "why": f"place not clear: {p['label']}", "kept": [f"place not clear: {p['label']}"]}
    if any(inside(p, c) for c in chosen) and not p["area"]:
        return row
    if any(touches(p, c) for c in chosen):                 # of an area nobody can say if the person may work there
        why = f"says only {_say(p)}, not the {'country' if p['area'] else 'town'}"
        return {**row, "state": _KEPT, "why": why, "kept": [why]}
    return {**row, "state": _OUT_OF, "why": f"{_say(p)[:1].upper() + _say(p)[1:]} is not a chosen place"}


def _holds(area, cc, home):
    """Can a person who works from this country take a job that is open in the area? In a single state only when their home is there."""
    return _place(area["cc"]) == _place(cc) and inside(home, area) if area["st"] else inside(_place(cc), area)


def _remote_fits(job, m, chosen):
    r = remote_area(job)
    row = dict(state=_OK, why="", marks=[], cc="", area=r, kept=[])
    from_ = [_as_place(x)["cc"] for x in m["remote_from"]]
    from_ = [cc for cc in from_ if cc]
    if not from_:
        return {**row, "state": _KEPT, "why": "home not noted", "kept": ["home not noted"]}
    home = _as_place(m["home"]) if m["home"] else _place(from_[0])
    shut = {p["cc"] for p in r["not"] if not p["st"] or inside(home, p)}
    left = [cc for cc in from_ if cc not in shut]
    best = lambda ccs: max(ccs, key=lambda cc: (bool((may_work(cc, m) or {}).get("may")), -from_.index(cc)))
    row["cc"] = best(left or from_)
    if not left:
        states = [p["label"] for p in r["not"] if p["st"] and inside(home, p)]
        return {**row, "state": _OUT_OF, "why": f"Remote, but not for people in {_list(states or [the(cc) for cc in from_])}"}
    clear, unclear = [p for p in r["in"] if p["cc"] or p["area"]], [p for p in r["in"] if not (p["cc"] or p["area"])]
    held = [cc for cc in left if any(_holds(p, cc, home) for p in clear)]
    if clear and not held:
        gone = [cc for cc in left if any(cc in p.get("without", ()) for p in clear)]
        if gone:
            return {**row, "state": _OUT_OF, "why": f"Remote, but not for people in {_list([the(cc) for cc in gone])}"}
        if not any(_holds(x, cc, home) for p in unclear for x in p["maybe"] for cc in left):
            return {**row, "state": _OUT_OF, "why": f"Remote, but only for people in {_list([_say(p) for p in clear][:4])}"}
    if held:
        row["cc"] = best(held)
        if chosen and not any(touches(p, c) for p in clear for c in chosen):
            name = _say(clear[0])
            return {**row, "state": _OUT_OF, "why": f"{name[:1].upper() + name[1:]} is not a chosen place"}
        return row
    if unclear:
        p = unclear[0]
        if p["maybe"] and not any(_holds(x, cc, home) for x in p["maybe"] for cc in left):
            return {**row, "state": _OUT_OF, "why": f"Remote, but only for people in {p['label']}"}
        return {**row, "cc": "", "state": _KEPT, "why": f"place not clear: {p['label']}", "kept": [f"place not clear: {p['label']}"]}
    return {**row, "marks": [] if r["said"] else ["remote area not stated"]}


def _asks_citizen(cc):
    if "|" in cc:
        return _list([_asks_citizen(x) for x in cc.split("|")])
    return {"US": "US", "GB": "UK", "EU": "EU", "GCC": "GCC"}[cc] + " citizenship" if cc in ("US", "GB", "EU", "GCC") else f"citizenship of {the(cc)}"


def _rights_fit(row, words, m, text):
    """Steps 3 and 4 for one place: (why it is left out or "", kept reasons, marks)."""
    cc, line = row["cc"], may_work(row["cc"], m)
    for kind, what, *at in words["hard"]:
        if kind == "citizen" and not any(_citizen(x, m) for x in what.split("|")):
            return f"Asks for {_asks_citizen(what)}", [], []
        if kind == "clearance":
            return "Asks for a security clearance", [], []
        if kind == "permit":
            its = may_work(next((land for name, land, _ in _PERMITS if name == what), "") or (at or [cc])[0], m)
            if not (its and its.get("may") and its.get("sponsor") is False):
                return f"Asks for {what}", [], []
    if not cc:
        return "", [], []
    if line is None:
        return "", [f"right to work in {the(cc)} not noted"], []
    offer = words["offer"]
    if not line.get("may"):
        if offer == "no":
            return f"No right to work in {the(cc)} yet, and it offers no sponsor", [], []
        named = [x for x in words["must"] if x == cc or x in AREAS and cc in _codes_in(x)]
        if named and offer != "yes":
            return f"Asks for the right to work in {the(named[0])}", [], []
        if m["visa"] == "may_work":
            return f"No right to work in {the(cc)} yet", [], []
    need = not line.get("may") or line.get("sponsor") is not False
    if m["visa"] == "sponsor" and need and offer != "yes" and text:
        return "It does not offer a sponsor", [], []
    if not line.get("may"):
        return "", [], [f"needs a sponsor in {the(cc)}"] if offer != "yes" else []
    return "", [], ["no sponsor offered"] if offer == "no" and need else []


def fits(job, me):
    """Is this a job for this person? {ok, send, why, marks, way, remote_in, works_in, step}. ok False: left out, why says it. ok True and send False:
    only the person may send it, why says it too. marks: short texts for the page, also with why in them. way: onsite, hybrid, remote or "";
    remote_in: "EMEA"; works_in: the country whose right to work counts; step: what left it out: 1 way, 2 place,
    3 hard rule, 4 right to work, 5 language, 6 pay, else 0."""
    job, m = _job(job), person(me)
    text = job["read"]
    rows = _where_it_fits(job, m)
    best = None
    for n, row in enumerate(rows):
        state, why, kept, marks, step = row["state"], row["why"], list(row.get("kept", [])), list(row["marks"]), row.get("step", 2)
        if state != _OUT_OF:
            no, more, notes = _rights_fit(row, sponsor_words(job["text"], row["cc"]), m, text)
            if no:
                state, why, step = _OUT_OF, no, 3 if no.startswith("Asks for") and not no.startswith("Asks for the right") else 4
            kept += more
            marks += notes
            if state == _OK and kept:
                state, why = _KEPT, kept[0]
        line = may_work(row["cc"], m) if row["cc"] else None
        # what may be sent goes first, then a right to work, then the first in the text; what failed only later says more than a wrong place
        rank = (state, state != _OUT_OF and bool(line and line.get("may")), row["state"], -n)
        if best is None or rank > best[0]:
            best = (rank, state, why, kept, marks, step, row)
    _, state, why, kept, marks, step, row = best
    if state != _OUT_OF:
        wrong = next((g for g in language_asked(job)["must"] if not set(g) & set(m["languages"])), None)
        least = m["min_pay"]
        pay = pay_of(job["text"], (row.get("place") or {}).get("cc") or _job_land(row, m), least)
        if wrong:
            state, why, step = _OUT_OF, f"Asks for {_list(wrong)}", 5
        elif pay and least and pay["currency"] != least["currency"]:
            marks.append(f"pay in {pay['currency']}, not compared")
        elif pay and least and pay["high"] is not None and _a_year(pay["high"], pay["period"]) < _a_year(least["amount"], least["period"]) - .005:
            state, step = _OUT_OF, 6
            why = f"Pays up to {pay['currency']} {_a_year(pay['high'], pay['period']):,.0f} a year, the lowest is {least['currency']} {_a_year(least['amount'], least['period']):,.0f}"
        if state != _OUT_OF and not text:
            kept.append("posting not read yet")
            state, why = _KEPT, why or kept[0]
    area = row.get("area")
    remote_in = ", ".join([p["label"] for p in area["in"]] or ([f"Anywhere (except {', '.join(p['label'] for p in area['not'])})"] if area["not"] else [])) if area else ""
    return {"ok": state != _OUT_OF, "send": state == _OK, "why": why, "marks": list(dict.fromkeys([*([why] if state == _OUT_OF else []), *kept, *marks])),
            "way": row["way"], "remote_in": remote_in[:200], "works_in": row["cc"], "step": step if state == _OUT_OF else 0}


def fits_place(job, me):
    """Only way of working and place, steps 1 and 2 of fits(): {ok, why, clear}. clear False: kept, but only a person can say it. For searches,
    which have just the short text of a job, and for the page."""
    row = _where_it_fits(_job(job), person(me))[0]
    return {"ok": row["state"] != _OUT_OF, "why": row["why"], "clear": row["state"] == _OK}


def _job_land(row, m):
    """The country of a remote job for its "$": the United States when it is open there too, else the one it is open in or where the person works."""
    named = {cc for p in (row.get("area") or {}).get("in", []) for cc in _lands(p)}
    return "US" if "US" in named else named.pop() if len(named) == 1 else row["cc"]


# ------------------------------------------------------------------- forms --
_ASK_MAY = re.compile(r"\b(?:authori[sz]ed|authori[sz]ation|eligib\w+|entitle\w+|permi(?:t|tted|ssion)|allowed|right|legally)\s+(?:\w+\s+){0,3}?(?:to|for)\s+(?:\w+\s+){0,3}?(?:work\w*|employment|be employed)\b(?! (?:with|on|under|from|at|nights?|weekends?|shifts?|overtime|flexib\w+|full(?![- ]?time)|part(?![- ]?time))\b)|\bright[- ]to[- ]work\b|\b(?:work|employment) (?:authori[sz]ation|permit|visa|eligibility|permission|rights?)\b|\bworking rights?\b"
                      r"|\bvalid (?:\w+\s+){0,2}(?:visa|permit)\b|\b(?:visa|immigration|residency) (?:status|type)\b|\b(?:may|can|able to) (?:you |i )?(?:legally|lawfully) (?:work|accept|take)\b", re.I)
_ASK_FULL = re.compile(r"\bfull (?:working|work) rights?\b|\bfull right\b|\b(?:full|part)[- ]?time\b", re.I)   # for certain only when no sponsor is needed
_ASK_CAN = re.compile(r"\b(?:may|can|able to) (?:you |i )?work (?:in|for)\b", re.I)              # permission only when a country is named, and no office
_ASK_PLACE = re.compile(r"\b(?:days?|office|hybrid|on-?site|shifts?|hours|week|weekends?|remote\w*|commut\w+|team|environment)\b", re.I)
_ASK_NO_VISA = re.compile(r"\bwithout (?:needing |requiring |the need for )?(?:an? |any )?(?:\w+ )?(?:visa|(?:work )?permit)\b(?! sponsor)", re.I)
_ASK_SPONSOR = re.compile(r"\bsponsor(?:ship|ed|ing)?\b", re.I)
_ASK_WITHOUT = re.compile(r"\bwithout (?:the need (?:for|of) |needing |requiring |any )?(?:an? )?(?:\w+\s+){0,3}sponsor\w*", re.I)
_ASK_PERMANENT = re.compile(r"\b(?:permanent|unrestricted|unlimited|indefinite|without (?:any )?(?:time )?(?:restrictions?|limits?|limitations?))\b", re.I)
_ASK_PERMISSION = re.compile(r"\b(?:right|permission|authori[sz]\w+|residen\w+|leave to remain|visa|permit|status|to work in|work in)\b", re.I)
_ASK_CITIZEN = re.compile(r"\bcitizen(?:s|ship)?\b|\bU\.?S\.? person\b", re.I)
_ASK_NEEDS_VISA = re.compile(r"\b(?:need|requir)\w*\s+(?:\w+\s+){0,4}?(?:visa|permit)\b", re.I)  # nobody noted a visa itself: always for the person
_ASK_HAS_VISA = re.compile(r"\b(?:have|hold|holding|possess|on)\s+(?:\w+\s+){0,3}?(?:visa|permit|stamp [1-6]\w?)\b(?! (?:card|payment))", re.I)
_ASK_MOVE = re.compile(r"\brelocat\w*\b", re.I)
# about permission too, but the profile does not note it: always for the person
_ASK_LIMIT = re.compile(r"\b(?:restrict\w*|time[- ]?limit\w*|limited|limits?|limitations?|expir\w*|conditions?|subject to|end date|valid (?:until|till)|how long)\b", re.I)
_ASK_MORE = re.compile(r"\bgreen[- ]cards?\b|\bsettled status\b|\bleave to (?:remain|enter)\b|\bimmigration (?:control|permission)\b|\b(?:security|government|sc|dv) clearance\b|\bblue card\b|\b(?:lawful |legal |tax )?residents? (?:of|in)\b"
                       r"|\bunable to (?:legally |lawfully )?work (?:in|for)\b", re.I)
_ASK_ABROAD = re.compile(r"arbeitserlaubnis|arbeitsgenehmigung|arbeitsvisum|aufenthalts(?:titel|erlaubnis|genehmigung|status)|berechtigt[^.?]{0,40}\barbeiten|arbeiten durfen|staatsburger|staatsangehorig|\bvisum\b"
                         r"|permis de (?:travail|sejour)|titre de sejour|autorise\w*[^.?]{0,12}\btravailler|droit de travailler|autorisation de travail|nationalite|permiso de (?:trabajo|residencia)|autorizad\w+ (?:a|para) (?:trabajar|trabalhar)"
                         r"|derecho a trabajar|nacionalidad|permesso di (?:soggiorno|lavoro)|autorizzat\w+ a lavorare|cittadinanza|autorizacao de trabalho|visto de trabalho|cidadania|werkvergunning|verblijfsvergunning|pozwolenie na prac"
                         r"|arbetstillstand|uppehallstillstand|arbejdstilladelse|arbeidstillatelse|tyolupa")
_ASK_NOT = re.compile(r"\b(?:not|never|cannot|lack(?:s|ing)?|unable|no (?=(?:\w+ ){0,3}(?:right|permission|permit|visa|authori|citizen)))\b|n't\b", re.I)
_ASIDES = re.compile(r"\bor not\b|\bnot only\b|\bif (?:not|no|you (?:do not|don't|are not|aren't|cannot|can't))\b[^.?!,;]*|\b(?:we|the company|this (?:role|position|job)|unfortunately)\b[^.?!;]*?(?:\bnot\b|\bcannot\b|\bunable\b|n't\b)[^.?!;]*", re.I)   # not the person
_NO_SPONSOR = re.compile(r"\b(?:i|you)\b(?: (?!not\b)\w+){0,3}(?: (?:not|never)\b|n't\b)[^.?!;]{0,50}?\b(?:need|requir\w+|sponsor\w*)|^\W*(?:no|not)\b[^.?!;]{0,30}\bsponsor|\bno (?:visa |work )?sponsorship (?:is )?(?:needed|required|necessary)"
                         r"|\bsponsor\w* (?:is |will be )?not (?:needed|required|necessary)", re.I)
_TURNED = re.compile(r"\b(?:do|does|will|would) (?:you|i) not\b|n't (?:you|i)\b|\b(?:but|except|unless)\b", re.I)          # "Do you not need ...?" has no clear answer
_SAYS_NO = re.compile(r"\b(?:do not|don'?t|don’t|no|not|never|won'?t|will not)\b(?=[^.]*\b(?:sponsor|require|need|authori|right|permi|eligib|citizen|work|visa))", re.I)


def _ask_about(q, plain=False):
    """may, full (may, without any limit), without (may, without a sponsor), free (may, without a visa), sponsor, no sponsor (the opposite), both,
    permanent, citizen, visa, more (permission too, and not noted), relocate, or "" for another question. plain: a sentence that a person ticked,
    "I do not need a sponsor" is read without its not: _held() has seen it."""
    q = q.replace("’", "'")
    may, sponsor = _ASK_MAY.search(q) or (None if _ASK_PLACE.search(q) or not _asked_lands(q) else _ASK_CAN.search(q)), _ASK_SPONSOR.search(q)
    own = _ASIDES.sub(" ", q)
    turned = _ASK_NOT.search(_SAYS_NO.sub(" ", own, count=1) if plain else own)
    if _ASK_CITIZEN.search(q) or _citizens_of(q):
        return "more" if turned or re.search(r"\bdual\b", q, re.I) else "citizen"
    if sponsor and _ASK_WITHOUT.search(q):
        return "more" if _ASK_NOT.search(own) else "without"
    if _ASK_LIMIT.search(_ASK_PERMANENT.sub(" ", q)) and (may or _ASK_PERMISSION.search(q)) and re.search(r"\b(?:right|permission|visa|permit|leave to remain|authori[sz]ation|(?:immigration|residency) status)\b", q, re.I):
        return "more"
    if may and not sponsor and _ASK_NO_VISA.search(q):
        return "more" if turned else "free"
    if sponsor and may:
        between = q[min(may.end(), sponsor.end()):max(may.start(), sponsor.start())]
        kind = "sponsor" if sponsor.start() < may.start() and not re.search(r"\b(?:or|and)\b|[?.;]", between) \
            or re.fullmatch(r"\s*(?:\(.*|status.*)?", between) and re.search(r"\b(?:require|need)\w*\b", q[:sponsor.start()], re.I) else "both"
        return kind if kind == "both" else _which(own, plain)
    if sponsor:
        return _which(own, plain) if re.search(r"\b(?:visa|employ\w*|work\w*|immigration|permit|requir\w+|need\w*|sponsorship)\b", q, re.I) and not _NOT_VISA.search(q) else ""
    if _ASK_MORE.search(q) or _ASK_ABROAD.search(_plain(q).lower()):
        return "more"
    if _ASK_PERMANENT.search(q) and _ASK_PERMISSION.search(q) and not re.search(r"\bpermanent (?:role|position|job|contract|employment|address)\b", q, re.I):
        return "more" if turned else "permanent"
    if _ASK_NEEDS_VISA.search(q) and not re.search(r"\bwithout\b", q, re.I) or not may and _ASK_HAS_VISA.search(q):
        return "visa"
    if may:
        return "more" if turned else "full" if _ASK_FULL.search(q) else "may"
    return "relocate" if _ASK_MOVE.search(q) else ""


def _which(q, plain):
    """sponsor, no sponsor for "I will not need a sponsor", or more when it is not clear which of them is asked."""
    if plain or not _ASK_NOT.search(q) and not re.search(r"\bno\b", q, re.I):
        return "sponsor"
    return "no sponsor" if _NO_SPONSOR.search(q) and not _TURNED.search(q) else "more"


def _asked_lands(q):
    """The countries (or EU, EEA) that a question names."""
    found = _citizens_of(q)
    for m in re.finditer(r"\b(?:work(?:ing)? (?:permit|visa|authori[sz]ation|rights?)|(?:residence|residency|employment) (?:permit|card|visa)|visa|permit|right to work)\b", q, re.I):
        found += _whose(q[:m.start()])
        word = re.search(r"\b([A-Z][a-z]+(?:an|ish|ese|i|ic|ch|ss))\s+(?:valid |current )?$", q[:m.start()])
        if word and not _whose(q[:m.start()]):
            return None                                    # the people of a country that is not in the list
    if re.search(r"\b(?:outside|other than|except|apart from)\b", q, re.I):
        return None                                        # not the country that is named
    text = re.sub(r"\([^)]*\b(?:e\.?g\.?|i\.?e\.?|H-?1B)[^)]*\)", " ", q)
    for p in (x for part in _pieces(re.sub(r"[?!]|\b(?:not|cannot|never)\b", " ", text, flags=re.I), "", True) for x in part.places):
        if p["maybe"]:
            return None
        found += [p["cc"]] if p["cc"] else [p["area"]] if p["area"] in ("EU", "EEA") else sorted(_lands(p)) if len(_lands(p)) < 6 else [""]
    return list(dict.fromkeys(found))


def _lands_of(job, m):
    """The countries whose right to work counts for this job: [] = not known. For remote work it is where the person works from."""
    rows = [r for r in _where_it_fits(job, m)]
    good = [r for r in rows if r["state"] != _OUT_OF]
    if any(r["way"] == "remote" for r in good) and not any(r["way"] != "remote" and r["state"] == _OK for r in good):
        r = next(r for r in good if r["way"] == "remote")
        held = [cc for cc in (_as_place(x)["cc"] for x in m["remote_from"]) if any(_holds(p, cc, _as_place(m["home"])) for p in r["area"]["in"] if p["cc"] or p["area"])]
        return held if r["area"]["in"] else []
    if good and good[0].get("place"):
        places = [r["place"] for r in good if r.get("place")]
    elif way_of_working(job)["ways"] == ["remote"]:
        return []
    else:
        places = [p for _, ps, _ in _location_ways(job["location"]) for p in ps]
    return [] if any(not p["cc"] for p in places) else list(dict.fromkeys(p["cc"] for p in places))


def _answer(about, cc, q, m):
    """(Yes, No or None, why) for one country."""
    line, land = may_work(cc, m), the(cc)
    if about == "no sponsor":
        said, why = _answer("sponsor", cc, q, m)
        return {"Yes": "No", "No": "Yes"}.get(said), why
    if about == "citizen":
        yes = _citizen(cc, m)
        other = _ASK_MAY.search(q) and re.search(r"\bor\b", q) and line is not None
        return ("Yes" if yes or other and line.get("may") else "No" if other else None), f"{land}: {'a citizen' if yes else 'not noted as a citizen'}"
    if line is None:
        return None, f"The right to work in {land} is not noted"
    may, sponsor = bool(line.get("may")), line.get("sponsor")
    note = f"{land}: may {'' if may else 'not '}work there" + (", needs a sponsor" if sponsor else "" if may and sponsor is None else ", no sponsor needed" if may else "")
    if cc == _home_cc(m["home"]) and may and about in ("permanent", "free", "without"):
        for name, a in m["answers"].items():
            if (re.match(r"\s*permanent", name, re.I) if about != "without" else re.search(r"without sponsorship", name, re.I)) and _yes(a) is not None:
                return "Yes" if _yes(a) else "No", f"The own answer \"{name}\""
    if about == "may":
        return "Yes" if may else "No", note
    if about == "full":
        return ("No" if not may else "Yes" if sponsor is False else None), note
    if about == "without":
        return ("No" if not may or sponsor else None if sponsor is None else "Yes"), note
    if about == "sponsor":
        today = re.search(r"\b(?:currently|now|at present|today|at this time|presently)\b", q, re.I) and not re.search(r"\b(?:future|later|will you|ever|at any (?:time|point)|eventually|going forward)\b", q, re.I)
        if may and sponsor and today:
            return None, note + ": not today, but later"
        return ("Yes" if sponsor or not may else None if sponsor is None else "No"), note
    if about in ("permanent", "free"):
        return ("Yes" if line.get("citizen") else "No" if not may or sponsor else None), note
    return None, note


def form_answer(question, job, me):
    """{about, country, answer: "Yes", "No" or None, why} for a question about the right to work, a sponsor, citizenship or moving; None for
    every other question. answer None: leave it empty for the person. The country is the one in the question, else the job's."""
    return _form(question, job, me)


def _form(question, job, me, plain=False):
    q = " ".join(str(question or "").split())
    about = _ask_about(q, plain)
    if not about:
        return None
    m = person(me)
    kind = {"without": "may", "free": "may", "both": "may", "full": "may", "more": "may", "no sponsor": "sponsor"}.get(about, about)
    say = lambda answer, why, cc="": {"about": kind, "country": cc, "answer": answer, "why": why}
    if about == "relocate":
        asks = re.search(r"\b(?:willing|open|able|prepared|happy|consider|ready|would you|can you|do you want)\b", q, re.I) and not re.search(r"\b(?:assistance|support|package|budget|help)\b", q, re.I)
        return say("Yes" if m["relocate"] and asks and not _ASK_NOT.search(_ASIDES.sub(" ", q)) else None, "Open to relocation is switched on in the profile" if m["relocate"] else "Moving is not noted in the profile")
    if about == "more":
        return say(None, "It asks for something about the right to work that is not noted")
    if about == "visa":
        return say(None, "It asks for a visa or a permit itself, and that is not noted")
    if about == "both":
        return say(None, "It asks for the right to work and for a sponsor in one question")
    lands = _asked_lands(q)
    if lands is None:
        return say(None, "The country in the question is not clear")
    lands = lands or _lands_of(_job(job), m)
    if not lands or "" in lands:
        return say(None, "The country of the job is not known")
    got = [_answer(about, cc, q, m) for cc in lands]
    if len({a for a, _ in got}) > 1:
        return say(None, f"{_list([the(cc) for cc in lands], 'and')} have different answers")
    return say(got[0][0], got[0][1], lands[0] if len(lands) == 1 else "")


def _held(f):
    """What a field of a form says now: (question, "Yes", "No", another text, or "" for nothing)."""
    label, group, kind, v = str(f.get("label") or f.get("name") or ""), str(f.get("group") or ""), f.get("type"), f.get("value")
    if kind == "checkbox":
        on = f.get("chosen") if "chosen" in f else v
        if not on or str(on).lower() in ("false", "off", "0"):
            return label, ""
        word = _yes(label) if len(label) < 12 else None
        if word is not None:
            return group or label, "Yes" if word else "No"
        no = _SAYS_NO.search(label) and not _ASK_WITHOUT.search(label)
        return label, "No" if no else "Yes"
    if kind == "radio":
        v = f.get("chosen") if "chosen" in f else ((f.get("options") or [label])[0] if v is True else "" if v in (False, None) else v)
        label = group or label
    v = str(v or "").strip()
    if not v or re.match(r"(?:select|choose|please|--)", v, re.I):
        return label, ""
    word = _yes(v)
    return label, v if word is None else "Yes" if word else "No"


def _agrees(text, said, job, me):
    """Does what stands behind Yes or No fit too: "Yes, without sponsorship" is more than "Yes"."""
    rest = re.sub(r"^\W*(?:yes|no|true|false)\b\W*", "", str(text or ""), flags=re.I)
    if not _ask_about(rest):
        return True
    word = _held({"type": "checkbox", "label": rest, "value": True})[1]
    more = _form(rest if _asked_lands(rest) or not said["country"] else f"{rest} in {the(said['country'])}", job, me, True)
    return not more or more["answer"] == word


def form_stops(fields, job, me):
    """Reasons not to send this form: a field about the right to work, a sponsor, citizenship or moving that says something else than the
    profile, no matter who filled it in. fields: as tools/apply_form.py reads them; "chosen" = the text of the ticked radio button."""
    out = []
    for f in fields or []:
        if f.get("type") in ("file", "password"):
            continue
        q, holds = _held(f)
        said = _form(q, job, me, f.get("type") == "checkbox" and holds in ("Yes", "No")) if holds else None
        if not said:
            continue
        full = f.get("chosen") if "chosen" in f else f.get("value")
        if said["answer"] == holds:
            if f.get("type") == "checkbox" or not isinstance(full, str) or _agrees(full, said, job, me):
                continue
            holds = " ".join(full.split())[:120]
        out.append(f"The form says {holds} to \"{q[:200]}\", the profile " + (f"says {said['answer']}" if said["answer"] else "does not say it"))
    return list(dict.fromkeys(out))


# --------------------------------------------------------- paper and search --
def _at(job, m):
    """(is it remote, the countries it is in) for the way that counts."""
    rows = _where_it_fits(job, m)
    row = next((r for r in rows if r["state"] != _OUT_OF), None)
    remote = row["way"] == "remote" if row else way_of_working(job)["ways"] == ["remote"]
    if remote:
        named = [p["cc"] for p in remote_area(job)["in"]]
        return True, named if named and all(named) else [_home_cc(m["home"])] if not named else []
    return False, [row["cc"]] if row and row["cc"] else [p["cc"] for _, ps, _ in _location_ways(job["location"]) for p in ps][:1]


def paper(job, me):
    """"Letter" for a job in the US or Canada, else "A4". Paper that the person picked by hand counts for every job."""
    m = person(me)
    if m.get("page") in ("A4", "Letter"):
        return m["page"]
    lands = _at(_job(job), m)[1]
    return "Letter" if lands and all(cc in ("US", "CA") for cc in lands) else "A4"


def relocates(job, me):
    """May the resume for this job say "Open to relocation"? Only when it is switched on, and the job is at a place in another country."""
    m = person(me)
    if not m["relocate"] or not m["home"]:
        return False
    remote, lands = _at(_job(job), m)
    return not remote and bool(lands and lands[0]) and lands[0] != _home_cc(m["home"])


def search_at(me, day=None):
    """Up to 3 places to search in now: [{text, cc, li, remote}]. text: the place in full words, li: the start of the country's LinkedIn
    address. An area is searched in its main countries; more than 3 take turns by the day of the year (day)."""
    m, rows = person(me), {}
    for x in m["places"]:
        p = _as_place(x)
        for q in [_place(cc) for cc in AREAS[p["area"]]["top"] if cc in _lands(p)] if p["area"] else [p] if p["cc"] else []:
            land = LANDS[q["cc"]]
            state = land.get("st", {}).get(q["st"], "") if q["cc"] in ("US", "CA", "AU") or not q["city"] else ""
            rows.setdefault(_same(q), {"text": ", ".join(filter(None, (q["city"], state, land["n"]))), "cc": q["cc"], "li": land.get("li", ""), "remote": m["way"] == "remote"})
    rows = list(rows.values())
    if len(rows) > 3:
        import run_schedule
        day = run_schedule.today().timetuple().tm_yday if day is None else day
        rows = [rows[(day * 3 + k) % len(rows)] for k in range(3)]
    return rows


def show_rights(line):
    """One line of the right to work in words, without its note."""
    where = "Every other country" if line["cc"] == "*" else _area_name(line["cc"]) if line["cc"] in AREAS else _land(line["cc"])
    may, sponsor = line.get("may"), line.get("sponsor")
    return f"{where}: " + ("may work there" + (", needs a sponsor later" if sponsor else "") if may else "may not work there" + (" yet, needs a sponsor" if sponsor else "")) \
        + (", citizen" if line.get("citizen") else "")


# ------------------------------------------------------------ command line --
def _row(id):
    import tracker, ws
    rows = tracker.load()
    if id not in rows:
        raise ws.WsError(f"There is no application '{id}'.")
    return rows[id]


def main(argv=None):
    import ws
    ap = argparse.ArgumentParser(description="Places, way of working, right to work, visa, languages and pay: what counts for a job.", allow_abbrev=False)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, note in (("place", "what is read in the text of a place"), ("me", "the settings that count"), ("check", "does this job fit? exit 0 = yes"),
                       ("form", "the answer to a question about permission")):
        p = sub.add_parser(name, help=note, allow_abbrev=False)
        p.add_argument("--json", action="store_true")
        ws.add_arg(p)
        if name in ("check", "form"):
            p.add_argument("--id", required=True, help="the application")
        if name in ("place", "form"):
            p.add_argument("text")
        if name == "check":
            p.add_argument("--send", action="store_true", help="exit 0 only when it may be sent without the person")
    a = ap.parse_args(argv)
    if a.cmd == "place":
        got = place_of(a.text)
        data, code = {"places": got}, 0
        lines = [("not clear: " + " or ".join(m["label"] for m in p["maybe"]) if p["maybe"] else p["label"] if p["cc"] or p["area"] else f"not known: {p['label']}")
                 for p in got] or ["no place is stated"]
    elif a.cmd == "me":
        data, code = me(), 0
        pay = data["min_pay"]
        lines = [f"Home: {data['home'] or 'not noted'}", f"Places: {'; '.join(data['places']) or 'none'}",
                 f"Way of working: { {'any': 'any', 'onsite': 'on-site or hybrid', 'remote': 'remote only'}[data['way']] }", f"Remote from: {'; '.join(data['remote_from']) or 'not noted'}",
                 f"Visa: { {'all': 'show all', 'may_work': 'only with a right to work', 'sponsor': 'only with a sponsor'}[data['visa']] }", f"Languages: {', '.join(data['languages'])}",
                 "Lowest pay: " + (f"{pay['currency']} {pay['amount']:,} a {pay['period']}" if pay else "none"),
                 "Right to work: " + ("; ".join(map(show_rights, data["rights"])) or "not noted"), f"Open to relocation: {'yes' if data['relocate'] else 'no'}"]
        data = {**data, "rights": [{k: v for k, v in x.items() if k != "note"} for x in data["rights"]]}   # an AI reads this
    else:
        job, who = job_of(_row(a.id)), me()
        if a.cmd == "form":
            data, code = form_answer(a.text, job, who) or {"about": "", "country": "", "answer": None, "why": "This question is about something else"}, 0
            lines = [(data["answer"] or "Leave it to the person") + f" ({data['why']})"]
        else:
            data = {**fits(job, who), "paper": paper(job, who), "relocation": relocates(job, who)}
            code = 0 if (data["send"] if a.send else data["ok"]) else 1
            head = "LEFT OUT" if not data["ok"] else "FITS" if data["send"] else "FOR THE PERSON"
            lines = [head + (f": {data['why']}" if data["why"] else ""), *[f"  note: {x}" for x in data["marks"] if x != data["why"]],
                     f"Paper: {data['paper']}. " + ("The contact line may say \"Open to relocation\"." if data["relocation"] else "Nothing about moving on the resume.")]
    print(json.dumps(data, ensure_ascii=False, indent=1) if a.json else "\n".join(lines))
    return code


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    import ws
    try:
        sys.exit(main())
    except ws.WsError as e:
        sys.exit(str(e))
