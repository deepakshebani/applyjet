"""Places in the page must read, compare and mean the same as in tools/world.py.

  python web/test/place_parity.py             every case below, then 500 texts made from the list of places
  python web/test/place_parity.py --more 5000 --seed 3     more texts, others each time the seed changes

World (web/src/js/05_places.js) runs in the open page, tools/world.py here:
  - every case of tests/fixtures/world.json that the page can answer: places, jobs (way and place), settle, old fields, lands, inside,
    touches, paper, search. Each is compared with the file and with the tool.
  - texts made from config/places.json: a name, two names, a town with its state or country, "Remote - ...", "... (Hybrid)", small and
    capital letters, a word that is in no list. For each: the places in it, the place when it is typed at home, way and area of a job there,
    and if it fits a person
  - the languages, and the answers that become a line of the right to work
"""
import argparse, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
import world as W

with open(os.path.join(ROOT, "tests", "fixtures", "world.json"), encoding="utf-8") as f:
    DATA = json.load(f)

ASK = """list=>{const P=l=>l.map(p=>({label:p.label,cc:p.cc,st:p.st,city:p.city,area:p.area,text:p.text,without:p.without||[],maybe:p.maybe.map(m=>m.label).sort()}));
const F={place:([t,h])=>P(World.placeOf(t,h)),fits:([j,m])=>World.fitsPlace(j,m),ways:j=>World.ways(j),area:j=>{const a=World.area(j);return{in:P(a.in),not:P(a.not),said:a.said}},
 settle:([d,h])=>World.settle(d,h),old:([p,w,h])=>World.oldFields(p,w,h),land:t=>World.landOf({location:t}).code,inside:([a,b])=>World.inside(a,b),touches:([a,b])=>World.touches(a,b),
 paper:([j,m])=>World.paper(j,m),relocates:([j,m])=>World.relocates(j,m),search:([p,w])=>World.searchAt({places:p,way:w,home:""},99).map(({text,cc,li,remote})=>({text,cc,li,remote})),
 language:t=>World.language(t),rights:([r,a,h])=>World.rightsOf({rights:r},a,h),label:([cc,st,city])=>World.labelOf({cc,st,city,area:""})};
return list.map(([k,a])=>{try{return F[k](a)}catch(e){return"ERROR "+e.message}})}"""


def places(got):
    return [{"label": p["label"], "cc": p["cc"], "st": p["st"], "city": p["city"], "area": p["area"], "text": p["text"], "without": list(p.get("without") or []),
             "maybe": sorted(m["label"] for m in p["maybe"])} for p in got]


def area(job):
    a = W.remote_area(job)
    return {"in": places(a["in"]), "not": places(a["not"]), "said": a["said"]}


def search_all(at, way):
    """search_at without its limit of 3 a day"""
    out = {}
    for day in range(1, 41):
        for r in W.search_at({"places": at, "way": way, "home": ""}, day):
            out.setdefault((r["text"], r["cc"]), r)
    return sorted(out.values(), key=str)


def texts(n, seed):
    """n made-up texts of the kind that stand in job ads and in boxes"""
    R, names, tails = random.Random(seed), [], []
    for cc, l in W.LANDS.items():
        names += [l["n"], *l.get("a", [])] + list(l.get("st", {}).values())
        for t in l.get("city", []):
            all_, _, st = t.partition("@")
            town = R.choice(all_.split("|"))
            names.append(town)
            tails.append(f"{town}, {l['n']}")
            if st:
                tails += [f"{town}, {st}", f"{town}, {l['st'][st]}", f"{town}, {l['st'][st]}, {l['n']}", f"{town} {st}"]
    names += [x for a in W.AREAS.values() for x in [a["n"], *a.get("a", [])]]
    regions = [x for l in W.LANDS.values() for st, n in l.get("st", {}).items() for x in (st, n)]
    odd = ["Ballygowan", "Ennis Road", "Newtown Mount Kennedy", "Business Park", "Unit 4", "HQ", "Zzyx"]
    one = lambda: R.choice(tails if R.random() < 0.5 else names)
    shapes = [lambda: one(), lambda: f"Remote - {one()}", lambda: f"Remote ({one()})", lambda: f"{one()} (Hybrid)", lambda: f"{one()} / {one()}", lambda: f"{one()}, {one()}",
              lambda: f"{one()} or remote in {one()}", lambda: f"Hybrid in {one()}, {R.choice(names)}", lambda: f"{R.choice(odd)}, {one()}", lambda: f"{one()} {R.choice(odd)}",
              lambda: f"Remote, {R.choice(names)}, {R.choice(names)}", lambda: f"Anywhere in {R.choice(names)}", lambda: f"{one()}; {one()}; Remote", lambda: f"County {R.choice(names)}, {R.choice(names)}",
              lambda: f"Remote {R.choice(list(W.AREAS.values()))['n']} except {R.choice(names)}", lambda: R.choice(odd), lambda: f"{R.choice(names)}-{R.choice(names)}", lambda: f"{one()} and {one()}",
              lambda: f"Remote | {one()} | On-site", lambda: f"{one()} {R.choice(['Road', 'Street', 'Quay'])}, {one()}", lambda: f"{R.choice(['Near', 'near', 'Not', 'not'])} {one()}, {one()}",
              lambda: f"New {R.choice(names)}", lambda: f"remote - {R.choice(['us', 'uk', 'eu', 'usa'])}", lambda: f"Not remote, {one()}", lambda: f"{one()}, {R.choice(regions)}",
              lambda: f"Remote ({R.choice(['US', 'Canada', 'EMEA', one()])}, except {R.choice(regions)} and {R.choice(regions)})", lambda: f"{one()} (near {one()})", lambda: f"{one()} not in {one()}"]
    out = []
    for _ in range(n):
        s = R.choice(shapes)()
        out.append(R.choice([s, s, s, s.lower(), s.upper()]))
    return out


def cases(n, seed):
    """(what, question for the page, the right answer)"""
    people, out = DATA["people"], []
    add = lambda name, kind, arg, want: out.append((name, [kind, arg], want))
    for c in DATA["places"]:
        add("place", "place", [c["text"], c.get("home", "")], places(W.place_of(c["text"], c.get("home", ""))))
        if "is" in c:
            assert [p["label"] for p in out[-1][2]] == c["is"], c
    for c in DATA["jobs"]:
        job, who = {"title": c["title"], "location": c["location"], "text": ""}, {**people[c["who"]], **c.get("changes", {})}
        if "page" in c:
            r = W.fits_place(job, who)
            assert {k: r[k] for k in c["page"]} == c["page"], c
        add("job", "fits", [job, who], W.fits_place(job, who))
        add("way", "ways", job, W.way_of_working(job))
        add("area", "area", job, area(job))
    for c in DATA["settle"]:
        want = W.settle(c["saved"], c["home"])
        assert want == c["saved"] if c.get("same") else (want.get("places"), want.get("way")) == (c["places"], c["way"]), c
        add("settle", "settle", [c["saved"], c["home"]], want)
        add("settle again", "settle", [{**want, **W.old_with(want, c["home"])}, c["home"]], W.settle({**want, **W.old_with(want, c["home"])}, c["home"]))
    for c in DATA["old_fields"]:
        want = W.old_fields(c["places"], c["way"], c["home"])
        assert want == {k: c[k] for k in ("locations", "remote_ok")}, c
        add("old fields", "old", [c["places"], c["way"], c["home"]], want)
    for text, code in DATA["lands"]:
        add("land", "land", text, code)
    for a, b, yes in DATA["inside"]:
        add("inside", "inside", [a, b], yes)
    for a, b, yes in DATA["touches"]:
        add("touches", "touches", [a, b], yes)
    for who, at, paper, moves in DATA["paper"]:
        job = {"title": "", "location": at, "text": ""}
        add("paper", "paper", [job, people[who]], paper)
        add("moves", "relocates", [job, people[who]], moves)
    for at, way, rows in DATA["search"]:
        add("search", "search", [at, way], [dict(zip(("text", "cc", "li", "remote"), r)) for r in rows])
    for name, more in W.LANGS.items():
        for x in [name, *more, name + " (C1)", name.lower()]:
            add("language", "language", x, W.language(x))
    for text in ("English (C1 / professional)", "German: B2", "Klingon", ""):
        add("language", "language", text, W.language(text))
    old = {"Authorized to work in Ireland": "Yes, on a visa", "Requires sponsorship now or in the future": "No"}
    for r, a, h in (([], old, "Dublin, Ireland"), ([], old, "Berlin, Germany"), ([], {}, "Dublin, Ireland"), ([{"cc": "DE", "may": True}], old, "Dublin, Ireland"), ([], old, "")):
        add("rights", "rights", [r, a, h], W.rights_of(r, a, h))
    for cc, l in W.LANDS.items():
        for st in ["", *l.get("st", {})]:
            for town in ["", "Ballygowan"]:
                add("label", "label", [cc, st, town], W._label(cc, st, town, "", ()))
        for t in l.get("city", []):
            names, _, st = t.partition("@")
            town = names.split("|")[0]
            add("label", "label", [cc, st, town], W._label(cc, st, town, "", ()))
    R = random.Random(seed + 1)
    who = list(people)
    lands = [x for l in W.LANDS.values() for x in (l["n"], *l.get("a", []))] + [x for a in W.AREAS.values() for x in (a["n"], *a.get("a", []))] + list(W.LANDS["US"]["st"].values())
    pick = lambda: R.choice([*lands, "US", "U.S.", "UK", "EMEA", "Europe"])
    titles = lambda: [f"Sales Lead ({pick()} only)", f"Sales Lead - {pick()} Remote", f"{pick()}-based remote role", f"Sales Lead (Remote, {pick()})", f"Sales Lead, REMOTE - {pick()} or {pick()}", f"Sales Lead {pick()}/{pick()} Only"]
    for text in texts(n, seed):
        home, m = R.choice(["", "Dublin, Ireland", "Toronto, ON", "Austin, TX", "Berlin, Germany"]), people[R.choice(who)]
        job = {"title": R.choice(["Account Executive", "Account Executive (Remote)", "Hybrid Sales Lead", "Remote or hybrid Sales Lead", *titles()]), "location": text, "text": ""}
        add("made up", "place", [text, home], places(W.place_of(text, home)))
        add("made up, way", "ways", job, W.way_of_working(job))
        add("made up, area", "area", job, area(job))
        add("made up, job", "fits", [job, {**m, "way": R.choice(["any", "onsite", "remote"])}], None)
        out[-1] = (out[-1][0], out[-1][1], W.fits_place(job, out[-1][1][1][1]))
        labels = [p["label"] for p in W.place_of(text, home)]
        saved = {"places": labels, "way": R.choice(["any", "onsite", "remote"])}
        saved.update(W.old_with(saved, home))
        add("made up, old fields", "old", [labels, saved["way"], home], W.old_fields(labels, saved["way"], home))
        changed = {**saved, "locations": R.choice([saved["locations"][1:], [*saved["locations"], "Cork"], saved["locations"]]), "remote_ok": R.random() < 0.5}
        add("made up, settle", "settle", [changed, home], W.settle(changed, home))
        add("made up, paper", "paper", [job, {**m, "page": "auto"}], W.paper(job, {**m, "page": "auto"}))
        add("made up, moves", "relocates", [job, m], W.relocates(job, m))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--more", type=int, default=500)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    from harness import session
    todo, bad, count = cases(a.more, a.seed), [], {}
    with session() as t:
        got = []
        for i in range(0, len(todo), 400):
            got += t.js(ASK, [q for _, q, _ in todo[i:i + 400]])
        errors = t.errors()
    norm = lambda x: json.loads(json.dumps(x))
    for (name, q, want), g in zip(todo, got):
        n = count.setdefault(name, [0, 0])
        n[0] += 1
        if norm(want) != g:
            n[1] += 1
            bad.append((name, q, want, g))
    for name, (n, wrong) in count.items():
        print(f"{'ok  ' if not wrong else 'FAIL'} {name}: {n - wrong} of {n}")
    for name, q, want, g in bad[:12]:
        print(f"\n{name}: {json.dumps(q, ensure_ascii=False)[:300]}\n  tool {json.dumps(want, ensure_ascii=False)[:500]}\n  page {json.dumps(g, ensure_ascii=False)[:500]}")
    if errors:
        print("errors on the page:", errors)
    print(f"\n{len(todo) - len(bad)} of {len(todo)} the same")
    return 1 if bad or errors else 0


if __name__ == "__main__":
    sys.exit(main())
