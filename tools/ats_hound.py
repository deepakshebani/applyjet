"""ATS Hound: offline ATS keyword scorer: how well a resume matches a job description, term by term. Gate: 85, aim 90
(settings: Customize > Resume format in the dashboard, python tools/config.py get resume.limits).

  python tools/ats_hound.py <resume.docx|.md|.txt> <jd.txt> [--json] [--client <id>]
  python tools/ats_hound_test.py          (regression test after any change here or in data/ats_hound_dict.json)

How it scores (full reference: docs/ats_hound.md):
  Technical Skills  = sum(min(cv_count, jd_count)) / sum(jd_count) over dictionary tech terms found in the JD
  Abilities         = same, over the abilities (soft-skill) dictionary
  Other Keywords    = same, over every other word of 4+ characters that appears 3+ times in the JD, minus a stoplist
  Title             = ONE title picked from the JD: the first of the list that stands in it, in upper or lower case,
                      as whole words ("Engineer" is not in "engineering"); credited when that title appears in the CV
  Degree            = credited when the CV names any degree (BSc, B.A. in History, LLB, HND...); 0 only if the JD names one and
                      the CV names none. "A high degree of care" is no degree, "no degree needed" asks for none, and only
                      English names and short forms are known
  Overall           = 20 + 65 * pooled + 5 * Title + 10 * Degree, rounded, where
                      pooled = (1.5 * tech_hits + ability_hits + 0.1 * other_hits) / (same weights x JD totals)
Counts are whole-word, case-insensitive, and phrases overlap ("inside sales" also counts "sales").
Repeating a word in the CV more often than the JD earns nothing. Contact details, word count and metrics do not change
the score. A .docx is read paragraph by paragraph (table cells are not read).

The dictionaries in data/ats_hound_dict.json are partial; a term that is missing there is treated as an Other Keyword
when it is frequent. How to add one, and what the numbers mean: docs/ats_hound.md.
"""
import json, math, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open(os.path.join(ROOT, "data", "ats_hound_dict.json"), encoding="utf-8"))

BASE, K, W_TECH, W_OTHER, W_TITLE, W_DEGREE = 20, 65, 1.5, 0.1, 5, 10  # 20 + 65 + 5 + 10 = 100, see docs/ats_hound.md
STOP = set(D["stopwords"])  # the list is short: it keeps words like work, make, best, their, required
WORD = re.compile(r"[a-z0-9][a-z0-9+#-]*[a-z0-9+#]|[a-z0-9]")  # dots split words ("twilio.com" counts as twilio)


def norm(s):
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s)


def count(term, text, end=""):
    t = re.escape(term.lower()).replace(r"\ ", r"\s+") + end
    return len(re.findall(r"(?<![a-z0-9])" + t + r"(?![a-z0-9])", text))


def read(path):
    if not os.path.isfile(path):
        raise SystemExit(f"There is no file {path}.")
    if path.endswith(".docx"):
        import docx
        # Keep bullets visible as "- " so bullet_quality and completeness see them in .docx files too
        return "\n".join(("- " if "List" in p.style.name else "") + p.text for p in docx.Document(path).paragraphs)
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        txt = f.read()
    return txt.split("## Key Optimizations Summary")[0] if path.endswith(".md") else txt


def category(terms, cv, jd):
    rows = []
    for term in terms:
        j = count(term, jd)
        if j:
            c = count(term, cv)
            rows.append((term, c, j))
    got, tot = sum(min(c, j) for _, c, j in rows), sum(j for _, _, j in rows)
    return rows, got, tot


def other_keywords(cv, jd):
    dict_words = {t.lower() for t in D["tech"] + D["abilities"] if " " not in t}
    freq = {}
    for w in WORD.findall(jd):
        w = w.strip(".")
        if len(w) < 4 or w in STOP or w.isdigit() or w in dict_words:
            continue
        freq[w] = freq.get(w, 0) + 1
    rows = [(w, count(w, cv), n) for w, n in sorted(freq.items(), key=lambda kv: -kv[1]) if n >= 3]
    return rows, sum(min(c, j) for _, c, j in rows), sum(j for _, _, j in rows)


def fill(patterns, **names):
    """one pattern of all, with the words in capitals replaced by what they stand for"""
    text = "|".join(patterns)
    for name, value in names.items():
        text = text.replace(name, value)
    return re.compile(text)


# What names a degree, line for line the same in web/src/js/30_resume_const.js. "degree of" is one only before a field (not "a high degree of care").
FIELD = "arts|fine arts|liberal arts|applied (?:arts|sciences?)|sciences?|engineering|laws?|education|philosophy|commerce|medicine|surgery|nursing|pharmacy|architecture|theology|divinity|music|business|bachelor|master|doctor|associate"
SUBJECT = ("arts|sciences?|engineering|laws?|education|philosophy|business|commerce|economics|finance|accounting|accountancy|management|marketing|administration|"
           "communications?|journalism|media|psychology|sociology|history|english|irish|french|german|spanish|languages?|linguistics|literature|mathematics|maths|"
           "statistics|physics|chemistry|biology|biochemistry|computing|computer|information|technology|software|data|architecture|design|music|theatre|drama|"
           "film|photography|fashion|nursing|medicine|surgery|pharmacy|health|nutrition|dentistry|veterinary|social|public|political|politics|international|"
           "geography|anthropology|archaeology|classics|humanities|theology|divinity|criminology|teaching|counsell?ing|hospitality|tourism|agriculture|"
           "environmental|human|applied|fine|liberal|electrical|mechanical|civil|sports?|translation|logistics")
# after "master of" and "doctor of", besides FIELD: these however they are written, every SUBJECT only with capitals ("Master of Design", not "a master of design")
TOPIC = ("public (?:health|administration|policy)|social (?:work|sciences?)|computer (?:science|applications?)|information (?:technology|systems|science|management)|data (?:science|analytics)|"
         "human (?:resources?|rights)|international (?:business|relations|affairs|law|management|development)|health (?:administration|sciences?|management)|"
         "professional (?:accounting|accountancy|studies)|environmental (?:science|studies|management)|project management|(?:physical|occupational) therapy")
# "No degree needed", "a degree is desirable but not essential": these words are taken away before the search, line by line. ANY = the degree, ABOUT = its subject
KIND = r"(?:(?:an?|or|formal|university|college|third[ -]level|bachelor'?s?|master'?s?|associate'?s?|specific|relevant|related|particular|academic|advanced|traditional|undergraduate|postgraduate|graduate|4-year|four-year|previous|prior|professional|experience|qualifications?|certificates?|certifications?|SUBJECT) ){0,4}"
ANY = r"KIND(?:degrees?|(?:bachelor'?s|master'?s|[bm]\.?sc|bba|e?mba|ph\.?d|doctorate|~[bm]\.?[as])(?: degrees?)?)(?![a-z0-9])"
ABOUT = r"(?: (?:in|of)(?: (?!(?:BREAK)(?![a-z]))[a-z&][a-z/-]*){1,3}(?: (?:SUBJECT|and|or|&|an?|any|care|related|similar|relevant|other|fields?|areas?|disciplines?|subjects?|studies)){0,6})?(?:(?: or |/)(?:(?:equivalent|similar|relevant|related)(?: [a-z]+)?|diplomas?|certificates?|qualifications?))?"
BREAK = "and|or|with|but|not|no|to|for|is|are|was|be|will|would|may|can|must|you|we|they|it's|required|needed|necessary|essential|mandatory|experience|licen[cs]e"  # these end the subject: "a degree in social care | is not required"
IS = r"(?:is|are|would be|will be|may be|can be)"
NOT_ASKED = fill((
    # no degree, with or without a degree, you do not need a degree, you are not required to have a degree
    r"(?:(?<![a-z0-9])(?:no|with or without|even without|no (?:need|requirement) (?:for|to have))|(?:(?<![a-z0-9])(?:not|never)|n't) (?:necessarily |really )?(?:(?:need|require|ask for|insist on|look for|looking for)(?: to have| to hold)?|(?:necessary|required|needed|expected|have) to (?:have|hold))(?: any)?) ANY|(?<![a-z0-9])no (?:formal )?[a-z]+ degrees?(?![a-z0-9])",
    # a degree is not required, degree (preferred but not required), a degree is optional; but not "a degree, not required to travel"
    r"(?<![a-z0-9])ANYABOUT(?!(?:,| -) (?:not|no longer) [a-z-]+(?: to |:))[ ,:(-]{1,3}(?:while |though |although )?(?:IS )?(?:(?:strongly |highly |very )?(?:preferred|preferable|desirable|desired|welcome|useful|helpful|beneficial|advantageous|an advantage|an asset|a plus|a bonus|nice to have)[ ,(-]{1,3}(?:but |though |although )?)?(?:it )?(?:IS )?(?:(?:(?:(?:will |would )?(?:not|never)|(?:is|are|wo|would)n't)(?: be)?|no longer) (?:strictly |necessarily |always |formally |absolutely |a |an ){0,2}(?:must|requirement|required|prerequisite|pre-requisite|needed|necessary|essential|mandatory|compulsory|expected)|optional(?! [a-z]))(?![a-z0-9])",
    # don't have a degree? / not have a degree, apply anyway / even if you do not have a degree
    r"(?:(?<![a-z0-9])not|n't) (?:yet |currently )?have ANYABOUT(?: ?\?|[ ,.:!-]{1,3}(?:please )?(?:apply anyway|no problem|no worries|that's (?:fine|ok|okay))(?![a-z0-9]))",
    r"(?<![a-z0-9])even if [a-z]+ (?:do not|don't) (?:yet |currently )?have ANY"), IS=IS, ANY=ANY, ABOUT=ABOUT, KIND=KIND, BREAK=BREAK, SUBJECT=SUBJECT)
# in the lower-case text
FIGURE = r"(?<!be a )(?<!become a )(?<!be the )(?<!become the )(?<!true )(?<!scrum )"  # "become a master of design" is a figure of speech
NAMED = fill((
    r"(?<![a-z0-9.@_-])(?:b(?:\. ?)?sc|bsba|bmus|mres|pharm\.?d|psy\.?d|ed\.d|m\.s\.w|mb bch|m(?:\. ?)?sc|bscn|b\.?s\.?n|m\.s\.n|bba|b\.b\.a|e?mba|m\.b\.a|b\.?eng|m\.eng|b\.?tech|m\.?tech|b\.?comm?|m\.?comm?|ll\.?b|ll\.m|ph(?:\. ?)?d|m\.?phil|d\.?phil|hnd|b\.?pharm|m\.?pharm|mbbs|mbchb|bsw|msw|b\.ed|m\.ed|b\.arch|m\.arch|hons)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:bachelors?(?! part(?:y|ies))|master's|masters(?! (?:the|it|new|any|every|all|their))|(?<!~)FIGURE~?(?:(?:master|doctor) of (?:FIELD|TOPIC)|associate of (?:FIELD))|juris doctor|master (?:in (?:[a-z&-]+ ){0,2}(?:SUBJECT)|degree|thesis)|doctorate|doctoral)(?![a-z0-9])",
    r"FIGURE~(?:master|doctor) of (?!ceremonies|social media)(?:(?!(?:in|at|for|the|to|with) )[a-z&-]+ ){0,2}(?:SUBJECT|research|library|urban|dental|physiotherapy|construction|(?:cyber ?)?security)(?![a-z0-9])(?! (?:tools?|games?|entry|automation))",
    r"(?<![a-z0-9])(?:(?<!\d )|(?<=level[ -]\d )|(?<=\d[:.]\d ))(?<!\d-)(?<!third )(?<!third-)(?<!high )(?<!some )(?<!certain )(?<!great )(?<!greater )(?<!lesser )(?<!large )(?<!small )(?<!significant )(?<!considerable )(?<!substantial )(?<!reasonable )(?<!limited )(?<!fair )(?:degrees(?= in (?:[a-z&-]+ ){0,2}(?:SUBJECT)(?![a-z0-9]))|degree(?![a-z0-9]))(?![ -]of[ -](?!(?:FIELD)(?![a-z0-9]))|[ -]of (?:FIELD) (?:acumen|sense|understanding|awareness|knowledge|judge?ment|excellence|skills?|rigou?r)|[ -](?:celsius|fahrenheit|centigrade|angles?|burns?|heat|turn|view|feedback)(?![a-z]))"), FIGURE=FIGURE, FIELD=FIELD, SUBJECT=SUBJECT, TOPIC=TOPIC)
DIPLOMA = re.compile(r"(?<![a-z0-9])(?<!school )(?<!secondary )diploma(?![a-z0-9])")
# Short forms that mean other things too (MA is a state, MD a managing director, MS Office a program, BA a business analyst). They get a ~ where
# they stand in capitals, and count only where the words around them are the ones of a degree: a subject, a university, another degree.
CAPITALS = re.compile(r"(?<![A-Za-z0-9.@&_])(?:BA|B\.A|MA|M\.A|MD|M\.D|BS|B\.S|MS|M\.S|BE|B\.E|M\.E|BFA|B\.F\.A|MFA|M\.F\.A|BBS|MSN|LLM|BEd|B\.Ed|MEd|M\.Ed|BArch|MArch|MEng|MPH|BCA|B\.C\.A|MCA|M\.C\.A|JD|J\.D|M\.P\.H|EdD|BDS|DVM|DNP|[BM]\.? (?:Tech|Comm?)|(?:Master|Doctor)(?=[ \n]of[ \n][A-Z])|(?:MASTER|DOCTOR)(?=[ \n]OF[ \n]))(?!\.?[A-Za-z0-9])")
START = r"(?:^|\n|[|(:;/&•*-] ?|(?<![a-z0-9])(?:and|or|an?|with|university,|college,|institute,|(?:19|20)[0-9][0-9]:?) )"
YEAR = r"(?:19[89][0-9]|20[0-3][0-9])"
END = r"(?=$|[\n,.;:|()/]| -| YEAR)"
UNI = r"university|college|institute|polytechnic|law school|medical school|business school|[dtu]c[cdu]|nuig|tud"
SCHOOL = r"(?:(?!(?:the|our|your|a|an|and|or|for|at|in|on|with|to|is|by|see|please|training) )[a-z'&.-]+ ){0,3}(?:UNI)(?![a-z0-9])"  # "Eastwall University"
SHUT = r"(?: ?\((?!large|job|gpt|boycott)[^()\n]{1,30}\))?(?:,? \(?YEAR\)?)?"  # a subject in brackets, a year
ENG = r"civil|mechanical|electrical|electronics?|chemical|structural|computer|production|software|biomedical|industrial"
NOVERB = r"(?<!to |it |we )(?<!can |may |not |you )(?<!must |will |they )(?<!shall |could |would |might )(?<!should )(?<!also |only |soon )(?<!always )(?<!normally )(?:(?<!, )|(?<=university, )|(?<=college, )|(?!~be(?:,| -| \|)))"  # "MUST BE" is the verb, "Ghent, BE - Mechanical" is Belgium
LETTER = r"(?<![a-z0-9.])[a-z]"  # "Block A, B Tech Park"
MCA = r"~[bm]\.?c\.?a\.?"
ALONE = r"NAME[ ,(|:-]{1,3}YEAR(?![0-9])|(?<![0-9])YEAR[ ,)|:-]{1,3}NAMEEND|(?:^|\n)(?:[*•·-] ?)?NAME(?=$|\n)"  # with a year, or alone on a line
SHORT = fill((
    r"~(?:bed|med|edd|b\.ed|m\.ed|barch|march|meng)(?![a-z0-9])",
    r"(?<![a-z0-9.@_~-])(?:(?<![a-z], )|(?<=university, )|(?<=college, ))~?(?:b\.?a|m\.?a|b\.?s|m\.?s|b\.e|m\.e|b\.?f\.?a|m\.?f\.?a|bbs|msn|meng)\.? in (?!(?:the|our|a|an|my|your|their|this) )(?:[a-z&-]+ ){0,2}(?:SUBJECT|creative writing|[a-z-]+ studies)(?![a-z0-9])(?! (?:team|unit|department|sector|industry|role))",
    r"(?<![a-z0-9.@_~-])~?llm in (?:[a-z&-]+ ){0,3}laws?(?![a-z0-9])",
    r"~(?:b\.?a|b\.?f\.?a|m\.?f\.?a|b\.e|m\.e|bbs)\.?(?:[,:]| -| \|)? \(?(?:[a-z&-]+ )?(?:SUBJECT)(?![a-z0-9])(?! (?:analy[a-z]+|development|team|unit|partners?|owners?|managers?|department|stakeholders?))",
    r"START~(?:m\.?a|m\.?s|b\.?s)\.?(?:[,:]| -| \|)? \(?(?:SUBJECT)(?![a-z0-9])(?! (?:analy[a-z]+|development|team|unit|partners?|owners?|managers?|department|stakeholders?))",
    r"START~(?:b\.?a|m\.?a|b\.?s|m\.?s|m\.?d|b\.e|m\.e|b\.?f\.?a|m\.?f\.?a)\.?(?: in|[,:]| -| \|| \()[^\n.;]{0,60}(?<![a-z0-9])(?:university|college|institute|polytechnic|medical school|[dtu]c[cdu]|nuig|tud|ucl|lse|mit|iit|nit)(?![a-z0-9])",
    r"~b\.?[as]\.?(?:/| or |, | and )(?:~(?:b\.?[as]|m\.?[as]|m\.?d)(?![a-z0-9])|equivalent|higher|above)",
    r"~m\.?d\.?(?:(?:/| or )d\.?o(?![a-z0-9])|,? (?:in )?(?:medicine|surgery|cardiology|neurology|oncology|radiology|psychiatry|pa?ediatrics)(?![a-z0-9]))",
    r"~msn, rn(?![a-z0-9])",
    r"NOVERB~be(?: in|[,:]| -| \|)? (?:ENG)(?: (?:and|&) [a-z]+)? (?:engineering|science)(?![a-z0-9])",
    r"NOVERB~be(?: in|,| -| \|)? (?:mechanical|electrical|electronics?|chemical|biomedical|engineering|electronics (?:and|&) communications?)(?:END| from )",
    r"NOVERB~be(?: in|[,:]| -| \|)? (?:ENG)(?:,| -| \|)? \(?YEAR",
    r"NOVERB~be ?\((?:ENG|engineering|ece|eee|cse)(?![a-z0-9])",
    r"(?<![0-9] )~m\.?p\.?h(?![a-z0-9])",
    r"(?:START|, )(?<!LETTER, )(?<!LETTER/)(?<!LETTER and )~[bm]\.? (?:tech|comm?)(?![a-z0-9])(?! (?:park|teams?))",
    r"START(?:(?<!/)(?<!/ )|(?!~llm))~(?:be|llm|bbs|msn|bds|dvm|dnp)(?: (?:ENG))?SHUT(?:,| -| \|| from|(?<=[0-9)])) SCHOOL",
    r"(?<![a-z0-9])(?:UNI)(?: [a-z]+){0,3}(?:,| -| \||:) (?:YEAR,? )?~(?:be|llm|bbs|msn|bds|dvm|dnp|[bm]ca)\.?(?=$|[\n.;|)]| \(| -|,? YEAR)",
    r"~j\.?d\.?(?:(?: degree)? from|,) [^\n.;]{0,40}law school(?![a-z0-9])",
    r"MCASHUT(?:,| -| \|| from)? SCHOOL",
    r"MCA(?:, ?| ?[/&] ?| or | and )(?:MCA|~b\.?eEND)(?![a-z0-9])",
    r"~b\.?e(?:, ?| ?[/&] ?| or | and )MCA(?![a-z0-9])",
    r"MCA(?: in|[,:(]| -| \()? ?computer (?:applications?|science)(?![a-z0-9])",
    "ALONE"), SHUT=SHUT, SCHOOL=SCHOOL, START=START, NOVERB=NOVERB, MCA=MCA, LETTER=LETTER, ALONE=ALONE, NAME=r"~b\.?c\.?a\.?", END=END, UNI=UNI, YEAR=YEAR, ENG=ENG, SUBJECT=SUBJECT)
MCA_ALONE = fill((r"(?!~mca[ (]{1,2}2005)(?:ALONE)",), ALONE=ALONE, NAME=r"~m\.?c\.?a\.?", END=END, YEAR=YEAR)  # "MCA 2005" is the Mental Capacity Act
# with these words MCA is the Mental Capacity Act, the Maritime and Coastguard Agency or a cash advance: never a degree in the same line,
# and with only a year or alone on a line it is none in the whole text (a list of certificates has one entry per line)
MCA_OTHER = re.compile(r"mental capacity|mental health|maritime|coastguard|dols|safeguarding|stcw|merchant cash|manual handling|moving and handling|first aid|medication|support worker|care (?:assistant|worker|home)")


def names_degree(text):
    # a line break separates, only NAMED reads across it ("Master of\nBusiness Administration")
    t = re.sub(r" ?\n ?", "\n", re.sub(r"[^\S\n]+", " ", text.replace("~", " ").replace("’", "'").replace("–", "-").replace("—", "-")))
    t = NOT_ASKED.sub(" . ", CAPITALS.sub(r"~\g<0>", t).lower())
    lines = t.split("\n")
    if NAMED.search(t.replace("\n", " ")) or SHORT.search("\n".join(re.sub(MCA, "mca", x) if MCA_OTHER.search(x) else x for x in lines)):
        return True
    return not MCA_OTHER.search(t) and any(MCA_ALONE.search(x) and "train" not in x for x in lines)


def degree_ok(cv, jd):
    # both texts as they were written: capitals matter here. A diploma counts on the resume; a posting that asks only for a diploma asks for no degree
    if names_degree(cv) or DIPLOMA.search(norm(cv)):
        return 1.0, "degree found in CV"
    return (0.0, "JD asks for a degree and the CV names none") if names_degree(jd) else (1.0, "no degree requirement found")


# ONE job title is picked from the JD: the first of "titles" in data/ats_hound_dict.json, where exact titles stand first.
# Titles count as whole words, in upper or lower case, so "Engineer" is not found in "engineering".
TITLE_PRIORITY = D["titles"]
TITLE_GENERIC = ["Lead", "Professional", "Executive", "Head", "Manager", "Leader", "Managers"]


# words that look like a title and are none: a driver licence, a driver of change, a new joiner, joiners and leavers, Cook Medical, the tool Chef
NO_TITLE = re.compile(r"(?<![a-z0-9])(?:driver(?=(?:'s|s'?)? licen[cs]e|s? of )|new joiners?(?![a-z0-9])|joiners?(?=(?:(?:,? (?:and|or|&) | ?[,/&] ?)| )(?:movers?|leavers?)(?![a-z0-9]))|cook(?= medical)|baker(?= (?:tilly|hughes|mckenzie))|courier(?= (?:services?|compan|firms?|industry))|chef(?=(?:,? (?:and|or|&) | ?[,/&] ?)(?:salt(?:,? (?:and|or|&) | ?[,/&] ?))?(?:puppet|ansible|terraform|jenkins|docker|kubernetes)(?![a-z0-9]))|(?:puppet|ansible|terraform|jenkins|docker|kubernetes)(?:,? (?:and|or|&) | ?[,/&] ?)(?:salt(?:,? (?:and|or|&) | ?[,/&] ?))?chef(?![a-z0-9]))")
# a title in the plural with a hiring word beside it, or as the first word of the text: "Welders wanted", "we are looking for experienced nurses"
FEW = r"(?:(?!(?:of|our|the|with|for) )[a-z0-9-]+,? ){0,2}"
HIRING = (r"(?:^ ?|(?:(?:^ ?|(?<![a-z0-9])(?:is|are|now|currently|always) |'re )(?:(?:hiring|recruiting)(?: for)?|looking for)|[.!?:] looking for|(?<![a-z0-9])we need):? FEW)TITLEe?s(?![a-z0-9])"
          r"|(?<![a-z0-9])(?<!the )(?<!of )TITLEe?s (?:wanted|needed|required)(?![a-z0-9])").replace("FEW", FEW)
# a plural counts as the one that is hired only before the first of these words: "HR Manager. We are hiring nurses" looks for a manager
BOSS = re.compile(r"(?<![a-z0-9])(?:manager|(?:executive|head)(?! (?:office|chef|assistant)))(?![a-z0-9])")
ONLY_HIRED = ("Driver", "Joiner", "Mechanic", "Recruiter")  # their plural is an everyday word too: business drivers, body mechanics


def job_title(jd, given=None):
    if given:
        return given
    low = jd.lower()
    low = NO_TITLE.sub("-", norm(jd))
    # 1. a title in the singular, 2. one in the plural with a hiring word (and no BOSS before it), 3. a general word, 4. any other plural: "Fleet Manager. You manage software engineers"
    many = [t for t in TITLE_PRIORITY if count(t, low, "e?s")]
    before = BOSS.split(low, maxsplit=1)[0]
    found = next((t for t in TITLE_PRIORITY if count(t, low)), None) or next((t for t in many if re.search(HIRING.replace("TITLE", t.lower()), before)), None)
    if found:
        return found
    counts = [(count(g, low), -i, g) for i, g in enumerate(TITLE_GENERIC) if count(g, low)]
    if not counts:
        return next((t for t in many if t not in ONLY_HIRED), None)
    return max(counts)[2] if counts else None


def title_in_cv(title, cv):
    return bool(title) and count(title, NO_TITLE.sub("-", norm(cv))) > 0


def score(cv_text, jd_text, title=None):
    cv, jd = norm(cv_text), norm(jd_text)
    t_rows, t_got, t_tot = category(D["tech"], cv, jd)
    a_rows, a_got, a_tot = category(D["abilities"], cv, jd)
    o_rows, o_got, o_tot = other_keywords(cv, jd)
    T = t_got / t_tot if t_tot else 1.0
    A = a_got / a_tot if a_tot else 1.0
    O = o_got / o_tot if o_tot else 1.0
    jt = job_title(jd, title)
    title_hit = 1.0 if title_in_cv(jt, cv) else 0.0
    deg, deg_msg = degree_ok(cv_text, jd_text)
    # Pooled keyword score: every matched keyword counts, weighted by category (see docs/ats_hound.md)
    num = W_TECH * t_got + a_got + W_OTHER * o_got
    den = W_TECH * t_tot + a_tot + W_OTHER * o_tot
    pooled = num / den if den else 1.0
    overall = BASE + K * pooled + W_TITLE * title_hit + W_DEGREE * deg
    return {
        "overall": max(0, min(100, round(overall))),
        "technical": {"pct": math.floor(100 * T), "got": t_got, "total": t_tot, "rows": t_rows},
        "abilities": {"pct": math.floor(100 * A), "got": a_got, "total": a_tot, "rows": a_rows},
        "other": {"pct": math.floor(100 * O), "got": o_got, "total": o_tot, "rows": o_rows},
        "title": {"detected": jt, "in_cv": bool(title_hit)},
        "degree": {"ok": bool(deg), "note": deg_msg},
    }


def completeness(cv_text, home=None):
    """Resume health checks (like resume.io's 'completeness' score). Independent of the JD. home = where the person lives."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import guard, world
    t = cv_text; lo = t.lower(); checks = []
    home = [world.fold(x) for x in (world.home_of() if home is None else home).split(",")]
    def c(name, ok, tip): checks.append((name, bool(ok), tip))
    c("Email", re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), "Add an email address")
    c("Phone", re.search(r"\+?\d[\d ()-]{7,}", t), "Add a phone number")
    c("LinkedIn", "linkedin.com/" in lo, "Add your LinkedIn URL")
    c("Location", any(x and f" {x} " in f" {world.fold(t)} " for x in home), "Add your city")
    for sec in ("summary", "skills", "experience", "education"):
        c(f"{sec.title()} section", sec in lo, f"Add a {sec.title()} section")
    dates = re.findall(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{4}", lo)
    c("Dates on every role", len(dates) >= 6, "Add month + year to each role")
    nums = re.findall(r"\d[\d,.]*\s*(%|k\b|m\b|\+)|€\s?\d|\$\s?\d", t, re.I)
    c("5+ measurable results", len(nums) >= 5, "Add numbers to more bullets (%, EUR, counts)")
    words = len(re.findall(r"\w+", t))
    c("Length 450-950 words", 450 <= words <= 950, f"Now {words} words: aim for 450-950 (2 pages)")
    # Skill-group lines ("- **Tools:** a, b, c") are lists, not bullets
    bullets = [l for l in t.splitlines() if l.strip().startswith(("-", "•")) and not re.match(r"\s*[-•]\s*(\*\*)?[A-Z][^:.]{2,45}:(\*\*)?\s", l)]
    longb = [b for b in bullets if len(b.split()) > 38]
    c("Bullets under 38 words", not longb, f"{len(longb)} bullet(s) too long")
    c("No first person", not re.search(r"\b(i|my|me)\b", lo.split("experience")[0] if "experience" in lo else lo), "Remove I/my/me from the summary")
    c("No visa mention", not guard.permission_in(t), "Remove visa, permit and citizenship from the resume")
    ok = sum(1 for _, o, _ in checks if o)
    return round(100 * ok / len(checks)), checks


DUTY = re.compile(r"^(responsible for|assisted (in|with)|helped( to)?|worked on|participated in|involved in|tasked with)\b", re.I)
NOT_METRIC = re.compile(r"(?:python|java|node|v)\s*\d+(?:\.\d+)+|\b(?:iso\s*\d{4,5}|soc\s*[123])\b|\b(?:19|20)\d{2}\b", re.I)
METRIC = re.compile(r"\d[\d,.]*\s*(?:%|x\b|k\b|m\b|\+)|[€$£]\s?\d|\b\d{2,}\b|\b(?:doubled|tripled|halved|first-ever|from scratch|top \w+ (?:rep|seller))\b", re.I)
METHOD = re.compile(r"\b(by|using|through|via|with|across)\b", re.I)


def bullet_quality(cv_text):
    """X-Y-Z bullet score (0-100): 0.25*action/scope + 0.45*measured result + 0.30*method, minus penalties.
    Penalties: duty phrasing -40, over 35 words -25, same opening verb in 3 bullets in a row -15."""
    # Only the Experience section counts (Markdown "## Professional Experience" or the plain heading in a .docx)
    parts = re.split(r"(?im)^\s*#*\s*(?:professional |work )?experience\s*$", cv_text, maxsplit=1)
    exp = parts[1] if len(parts) > 1 else cv_text
    exp = re.split(r"(?im)^\s*#*\s*(?:projects|education|certifications|key optimizations)\b.*$", exp)[0]
    # Skip label lines such as "- **Tools:** a, b" or "- Tools: a, b" (skill groups, not bullets)
    bullets = [re.sub(r"^\s*[-•]\s*", "", l).replace("**", "").strip() for l in exp.splitlines()
               if re.match(r"\s*[-•]\s", l) and not re.match(r"\s*[-•]\s*(\*\*)?[A-Z][^:.]{2,45}:(\*\*)?\s", l)]
    rows, verbs = [], []
    for b in bullets:
        words = b.split(); verb = words[0].lower() if words else ""
        x = 0 if DUTY.match(b) else 100
        y = 100 if METRIC.search(NOT_METRIC.sub("", b)) else 0
        z = 100 if METHOD.search(b) else 40
        pen = (40 if DUTY.match(b) else 0) + (25 if len(words) > 35 else 0)
        verbs.append(verb)
        if len(verbs) >= 3 and len(set(verbs[-3:])) == 1:
            pen += 15
        s = max(0, round(0.25 * x + 0.45 * y + 0.30 * z - pen))
        tip = "; ".join(t for t, bad in (("add a measured result", not y), ("say how (by/using...)", z < 100),
                                         ("drop duty phrasing", not x), ("cut to 35 words", len(words) > 35)) if bad)
        rows.append((s, b, tip))
    avg = round(sum(s for s, _, _ in rows) / len(rows)) if rows else 0
    return avg, rows


def gate():
    """The lowest score of a resume that may be sent: 85, or what the person set in the dashboard."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import config
    return config.limits()["ats"]


def report(r):
    low = gate()
    out = [f"ATS Hound score: {r['overall']}%  GATE {low:g}: {'PASS' if r['overall'] >= low else 'FAIL'}",
           f"  Technical Skills {r['technical']['pct']}% ({r['technical']['got']}/{r['technical']['total']})",
           f"  Abilities        {r['abilities']['pct']}% ({r['abilities']['got']}/{r['abilities']['total']})",
           f"  Other Keywords   {r['other']['pct']}% ({r['other']['got']}/{r['other']['total']})",
           f"  Title '{r['title']['detected']}' in CV: {r['title']['in_cv']}   Degree: {r['degree']['note']}", "",
           "Biggest gains (JD count minus CV count; check each is true before adding):"]
    gaps = []
    den = W_TECH * r["technical"]["total"] + r["abilities"]["total"] + W_OTHER * r["other"]["total"] or 1
    for cat, w in (("technical", W_TECH), ("abilities", 1.0), ("other", W_OTHER)):
        for term, c, j in r[cat]["rows"]:
            if c < j:
                gaps.append((K * w * (j - c) / den, cat, term, c, j))
    for gain, cat, term, c, j in sorted(gaps, reverse=True)[:25]:
        out.append(f"  +{gain:4.1f}  {term:28} CV {c} / JD {j}  ({cat})")
    return "\n".join(out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    low = gate()  # first: it puts tools/ on the path and chooses the client's files
    import config as C
    names = [a for a in C.args() if a != "--json"]
    if "-h" in names or "--help" in names:
        print(__doc__)
        sys.exit(0)
    if len(names) < 2:
        raise SystemExit(__doc__)
    cvt, jdt = (read(C.find(n)) for n in names[:2])
    if len(WORD.findall(jdt.lower())) < 20:
        raise SystemExit(f"The job description in {names[1]} is empty or too short to score. Save the full JD text first.")
    r = score(cvt, jdt)
    if names[0].endswith(".md") and "@" not in cvt:  # the builder adds the contact line when it makes the .docx
        cvt = C.contact_line() + "\n" + cvt
    bq, brows = bullet_quality(cvt); r["bullets"] = {"avg": bq, "rows": [{"score": s, "bullet": b, "tip": t} for s, b, t in brows]}
    cp, checks = completeness(cvt); r["completeness"] = {"pct": cp, "checks": [{"check": n, "ok": o, "tip": tp} for n, o, tp in checks]}
    r["gate"] = {"min": low, "pass": r["overall"] >= low}
    if "--json" in sys.argv:
        print(json.dumps(r, indent=1))
    else:
        print(report(r)); print(f"\nCompleteness: {cp}%")
        for n, o, tp in checks:
            if not o: print(f"  - {n}: {tp}")
        print(f"\nBullet quality (X-Y-Z): {bq}/100 over {len(brows)} bullets")
        for s, b, t in sorted(brows)[:5]:
            if s < 80: print(f"  {s:3}  {b[:70]}...  -> {t}")
