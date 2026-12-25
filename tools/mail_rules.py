"""What an employer's mail says, and which job in the tracker it is about. Used by tools/gmail_scan.py, which reads the mails and writes the result.

read_mail(subject, body) gives one of: offer, rejection, interview, assessment, action, acknowledgement, unclear, other.
match_app(sender, subject, body, apps) gives the id of a job, or None.
Both are suggestions. No list of rules knows how every employer writes ("The committee went for a colleague of ours"), and from "rejected" there is no way back.
So nothing is written because of them: the one who runs the scan reads each mail and says what it is and which job it means.
"""
import functools, re, unicodedata


def title_of(role):
    """A job title to look for in an email: its words (C++ and C# too), without what stands in brackets."""
    return " ".join(re.findall(r"[^\W_][^\W_+#]*[+#]*", re.sub(r"\(.*?\)|\[.*?\]", " ", role or "").lower()))


# What a mail seems to say: a no or a yes when it says so in plain words and nothing in it speaks against that. A mail with both, with a hint only
# ("unfortunately", "other candidates") or with words that no rule here knows is "unclear". Every rule reads one sentence at a time, in small letters, with short forms written out
# ("won't" = "will not"). In a rule "~" is any word but "not", and a comma may stand before every word.
def rule(*ways, commas=True):
    text = "|".join(ways).replace("~", r"(?: (?!not\b)[\w'&/.+-]+)")
    return re.compile(rf"\b(?:{text.replace(' ', ',? ') if commas else text})(?!\w)")


SHORT = (("won't", "will not"), ("can't", "cannot"), ("can not", "cannot"), ("shan't", "shall not"), ("n't", " not"), ("'ve", " have"), ("'re", " are"),
         ("'ll", " will"), ("'d", " would"), ("i'm", "i am"), ("it's", "it is"), ("that's", "that is"), ("there's", "there is"), ("here's", "here is"),
         ("what's", "what is"), ("cannot wait", "look forward"), (" on this occasion", ""), (" at this time", ""), (" at this stage", ""), (" at this moment", ""))
JOBWORD = r"(?:position|role|vacancy|job|post|opening|requisition|opportunity|competition)"
MINE = r"(?:you|yours|it|your (?:recent |job )?(?:application|candidacy|profile|cv|resume|background|experience|skills|skillset|qualifications|submission|interview|details))"
NOT = r"(?<!please\x20do\x20)(?:not|cannot|unable|against)(?: (?:be|been|able|to|going|in|a|position|currently|therefore|now|wish|like|want|actually|feel|it|taking|any|longer|further))"
OTHERS = r"(?: (?!not\b|interview|meet|see|speak|review|talk|screen|consider|receiv|you\b|your\b)[\w'&/.-]+)"
NO = rule(
    # we do not go on with you
    NOT + r"{0,6}? (?:mov(?:e|ing)|progress(?:ing)?|proceed(?:ing)?|continu(?:e|ing)|pursu(?:e|ing)|consider(?:ing)?|advanc(?:e|ing)|invit(?:e|ing)|shortlist(?:ing)?|select(?:ing)?|hir(?:e|ing)|appoint(?:ing)?|accept(?:ing)?)"
          r"~{0,4}? (?:you|yours|your (?:application|candidacy|profile|cv|resume|submission|interest)|(?:this|the|your) (?:application|candidacy)|with an offer|forward|ahead|further(?! (?:applica|candida|submission|question))"
          r"|to (?:the |an? )?(?:next|second|final|interview|shortlist))",
    NOT + r"{0,6}? (?:tak(?:e|ing)|bring(?:ing)?|put(?:ting)?|go(?:ing)?|carry(?:ing)?)~{0,4}? (?:yours|your (?:application|candidacy|profile|cv|resume|submission)|(?:this|the) (?:application|candidacy)|forward|ahead"
          r"|further(?! (?:applica|candida|submission|question))|to (?:the |an? )?(?:next|second|final|interview|shortlist))",
    r"not(?: now)? be (?:proceeding|progressing|moving forward|going ahead|continuing)", r"unable to (?:proceed|progress)",
    NOT + r"{0,6}? (?:offer|make|give|extend)(?: you)?(?: (?!not\b|feedback|advice|alternative|another|different|later|new|visa|sponsorship|relocation|details?|information|dates?|times?|exact|updates?|answers?)[\w-]+){0,3}?"
          r" (?:role|position|job|job offer|offer|place|post|anything|employment|interview|contract)",
    # you are not the one
    MINE + r"~{0,5}? not~{0,4}? (?:shortlisted|short-listed|successful|progressed|proceed|among|match|suitable|considered|taken forward|under consideration|move forward|moved forward|make (?:it|the)|made (?:it|the)|progress)",
    MINE + r"~{0,5}? (?:(?:was|were|are|is|be) not|not (?:be|been))~{0,4}? (?:selected|chosen|invited|accepted|picked)",
    MINE + r"~{0,5}? not~{0,3}? (?:meet|met|fulfil|satisfy|have)~{0,5}? (?:requirements?|criteria|standard|threshold|(?:experience|skills|qualifications) (?:we|that|needed|required))",
    r"(?:you|yours|it|application|candidacy|interview)~{0,5}? unsuccessful", r"unsuccessful application(?!s)", r"your (?:application|candidacy)~{0,4}? (?:rejected|declined|turned down)", r"(?:rejected|declined|turned down) your (?:application|candidacy)",
    r"not (?:feel|think|believe|see|a|the|quite|what|be)~{0,10}? (?:match|fit)", r"(?:do|does|did) not (?:currently )?have (?:a|any)(?: [\w-]+){0,2}? (?:role|position|opening|vacancy|vacancies|openings|opportunities)",
    # somebody else is
    r"(?:decided|chosen|chose|elected|opted|going|gone|went|go|proceed\w*|moving|moved|move|pursu\w+|continu\w+|progress\w*|select\w*|hired|hire|appointed|offered|advanc\w+|favou?r\w*|prefer\w*|found|identified|accepted)" + OTHERS
    + r"{0,6}? (?:other|another|different|stronger|better|internal|more (?:suitable|experienced|qualified))(?: [\w-]+)? (?:candidates?|applicants?|person|people|individuals?|applications?)",
    r"(?:decided|chosen|chose|elected|opted|going|gone|went|go|proceed\w*|moving|moved|move|continu\w+|progress\w*|advanc\w+)" + OTHERS + r"{0,5}? with" + OTHERS + r"{0,4}? (?:candidates?|applicants?|someone|somebody|individuals?|person|people|others)",
    r"(?:other|another|stronger) (?:candidate|applicant|application|profile)s?~{0,6}? (?:match|matched|matches|closer|closely|better|stronger|suited|suitable|fit|fits|fitted|more)",
    r"(?:offered|given|gave|awarded)(?: [\w-]+)? " + JOBWORD + r"(?: [\w-]+){0,2}? to (?!you\b)[\w-]+", JOBWORD + r"~{0,3}? (?:gone|went|goes) to (?!you\b|the next)[\w-]+", r"offer(?: [\w-]+){0,2}? to (?:another|someone|somebody|other)",
    r"(?:someone|somebody|another (?:person|candidate|applicant)|other (?:candidate|applicant)s?)(?: else)?~{0,3}? (?:got|gets|accepted|took|joined|(?:been|was|were) (?:selected|chosen|appointed|hired|offered))",
    r"(?:hired|appointed|filled|promoted|recruited)~{0,4}? (?:internally|someone|somebody|another|from within)", r"hiring internally", r"(?:with|by|to|hired|appointed|chosen|selected) an internal (?:candidate|applicant|hire)",
    r"(?:go|going|gone|went|move|moving|take|taking)(?: in)?(?: a)? different (?:direction|way|route|approach)", r"(?:selected|chosen|chose|hired|appointed|picked|found) (?:a|another|the) (?:[\w-]+ )?(?:candidate|applicant|person)",
    r"(?:selected|chosen|chose|picked|shortlisted)(?: only)? (?:people|those|candidates|applicants|others) (?:who|whose|with)", r"(?:preferred|chosen|successful) (?:candidate|applicant) (?:has|have)(?: [\w-]+){0,2}? (?:accepted|signed|started)",
    r"(?:just |simply |narrowly )?pipped (?:by|to|at)", r"(?:choose|chose|pick|picked|take|took|hire|hired|prefer|preferred) (?:the |an |a )?other (?:candidate|applicant|person)",
    # there is no job any more
    JOBWORD + r"(?: (?!not\b|may\b|might\b|will\b|can\b|could\b)[\w'&/.-]+){0,8}? (?:has|is|was|been|were)(?: (?!not\b)[\w-]+){0,3}? (?:filled(?! with)|closed(?! (?:to|for) (?:new|appl))|cancelled|canceled|withdrawn|gone|on hold|paused|frozen|no longer (?:available|open|active))",
    r"(?:giving|gave|given|give|offered|offering|awarded) (?:it|this one) to (?!you\b|your\b|the next|the team|our)[\w-]+", r"(?:it|this|that) (?:has|have|is|was)(?: (?:now|since|already|just|recently|unfortunately|sadly|actually))*(?: been)? filled", r"status~{0,14}? (?:not selected|not successful|not progressing|not considered|unsuccessful|rejected|declined)", r"(?:changed|updated|moved|set|now)(?: from [\w-]+)?(?: to)? (?:not selected|rejected|declined|unsuccessful|not successful)",
    r"(?:put|placed?|placing)~{0,5}? on hold", r"(?:closed|cancelled|canceled|withdrawn|filled|paused|frozen|stopped)(?: [\w-]+){0,2}? (?:vacancy|role|position|requisition|post|search|recruitment|competition)",
    r"no longer (?:considering|under consideration|being considered|in consideration|accepting|hiring|recruiting|moving|progressing|proceeding)", r"not (?:be |going to be |going to )?(?:hiring|hire|recruiting|recruit|filling|fill)", r"without making (?:a hire|an appointment)", r"not (?:currently |now |really )?(?:search|searching|need|needing|require|requiring|look|looking|take on|taking on)(?: for)?(?: any| more| new| another| other)*(?: [\w-]+)? (?:people|staff|employees|anyone|anybody|colleagues|help)", r"cancel(?:led|ling|ed|ing)?~{0,2}? (?:recruitment|vacancy|hiring|search|post|role|position|campaign)", r"not see enough", r"(?:selected|chosen|chose|hired|appointed|picked) (?:someone|somebody)(?: else)?(?: (?:who|whose|with|internally|already)|$)",
    # said politely
    r"regret to (?:inform|say|advise|tell|let)", r"(?:sorry|sad|afraid) to (?:inform|say|tell|advise|let you know)", r"not (?:be )?the (?:news|outcome|answer|result)", r"not have (?:better|good|positive) news",
    r"(?:it|this|that) is a no", r"going to pass", r"decided to pass", r"pass on your (?:application|profile|candidacy)", r"not (?:be )?(?:able to |want to |wish to )?(?:give|giving) (?:a |you a |your \w+ a )?(?:positive|favou?rable) (?:answer|reply|response|following)",
    r"not for (?:us|me)(?: this time| right now| just now| now)?(?=,|$)", r"(?:we|i) (?:are |am )?(?:going to |will |have decided to |would )?(?:stop|leave it) here(?! \w+day)", r"(?:decided|chosen|elected|opted|agreed|decision|choice)(?: made)? (?:not|against)")
MEET = r"(?:interview|call|chat|meeting|conversation|appointment|screening|phone screen)"
INVITE = rule(
    r"invit\w*(?: [\w-]+)? you(?: (?!not\b|apply|sign|join our)[\w'&/.-]+){0,8}? (?:interview|call|chat|meeting|meet|conversation|talk|screening|round|stage|assessment (?:day|centre|center)|trial|speak|discuss|coffee|visit)",
    r"(?:schedule|arrange|book|set up|organi[sz]e|fix|confirm)~{0,6}? " + MEET, r"(?:pick|choose|select|suggest|propose|find|book|grab|schedule|arrange|agree|set up)(?: (?!not\b|next\b|last\b|any\b|every\b|first\b|some\b|more\b)[\w'&/.+-]+){0,3}? (?:slot|time|times|timeslot)",
    r"(?:your|the|this|phone|video|first|second|final)~{0,3}? interview(?: (?!not\b|process|stage|guide)[\w'&/.-]+){0,6}? (?:will(?: now| still| instead)? (?:take place|last|be (?:held|on|at|with|conducted|by|via))|is (?:scheduled|confirmed|on|at|booked|set|with)|has been (?:scheduled|confirmed|moved|arranged|booked|rescheduled))",
    r"interview~{0,2}? (?:invitation|invite|request|confirmation|confirmed|scheduled)", r"(?:reminder|upcoming)~{0,6}? interview",
    r"(?:your|the)~{0,3}? (?:round|discussion|call|meeting|screening)~{0,2}? (?:is|has been)(?: now)? (?:scheduled|confirmed|booked|arranged|fixed|rescheduled)", r"invitation~{0,4}? " + MEET, r"availability request",
    r"you(?: (?!not\b|may\b|might\b|could\b|can\b|if\b)[\w-]+){0,3}? (?:shortlisted|invited to|selected (?:for|to)|chosen (?:for|to)|progress(?:ed|ing) to|through to|moving (?:on )?to (?:the |our |a )?(?:next|final|second|third|last|interview|assessment|offer)|moving forward)", r"one of the~{0,2}? shortlisted",
    r"(?:like|love|delighted|happy|pleased|want|wants|excited|glad|keen|decided)(?: to)?(?: be)? (?:move|moving|progress|progressing|advance|take|taking|bring|proceed|proceeding|continue)~{0,3}? (?:you|(?:with )?your (?:application|candidacy)|to the (?:next|final|second))",
    r"(?:are|would|will) you (?:be )?(?:free|available|able to (?:come|meet|join|attend|talk|speak))", r"(?:your|submit|send|share|confirm|with)~{0,3}? (?:availability|times that|times you|time slots)",
    r"(?:would|does|how about|what about)~{0,2}? (?:mon|tues|wednes|thurs|fri|satur|sun)day~{0,6}? (?:work|suit)", r"(?:come|pop) in(?:to)?~{0,6}? (?:interview|chat|coffee)", r"calendly")
TALK = rule(r"(?:like|love|want|wants|keen|delighted|happy|eager|look|looking)(?: forward)? to (?:meet|speak|talk|chat|see|call)(?:ing)?~{0,2}? you(?! (?:appl|through))", r"(?:move|moving|moved|change|changing|reschedul\w+)~{0,2}? interview", r"(?:come|pop|call)(?: along| over| down| up| by| round)?(?: in)?(?: to|and)? (?:see|meet) (?:us|me)",
            r"(?:have|grab|do) a (?:quick |short |brief )?(?:chat|coffee|call)(?! (?:next time|any ?time|when|if|whenever))", r"(?:come|pop|call|drop)~{0,8}? (?:to talk|for a (?:chat|talk|coffee))")     # an invitation when a day, a time or a place for it stands in the mail too
TIME = re.compile(r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d{1,2}[:.]\d\d|\d{1,2} ?(?:am|pm)|\d+ min\w*|availab\w+|calendar|calendly|interview|this week|next week|tomorrow|zoom|teams|slots?|january|february|march|april|june|july|august|september|october|november|december)\b")
TEST = rule(r"(?:complete|take|finish|start|sit|begin|submit|attempt)(?: (?!not\b|place\b)[\w'&/.-]+){0,6}? (?:assessment|test|challenge|case study|exercise|questionnaire|video interview|task|assignment)", r"(?:record|film|upload)(?:ing)?~{0,4}? videos?")
OFFER = rule(
    r"(?:pleased|delighted|happy|thrilled|excited|glad|like|love|proud|pleasure)~{0,3}? to(?: formally| officially)? (?:offer|extend)(?: to)? (?:you|an offer|a formal offer)"
    r"(?: (?!not\b|interview|call\b|chat|meeting|slot|times?\b|test|assessment|feedback)[\w'&/.-]+){0,6}? (?:role|position|job|contract|post|offer|employment|placement|internship|place)", r"(?:pleased|delighted|happy|thrilled) to extend(?: to)? you an offer",
    r"you(?: (?!not\b|if\b)[\w-]+){0,3}? the successful (?:candidate|applicant)", r"welcome (?:aboard|on board|to the team|to our team)", r"(?:job|role|position|place)(?:'s| is) yours", r"(?:love|like|delighted|happy|want)(?: for)?(?: to have)? you(?: to)? join (?:us|our team|the team) as")
PAPER = rule(r"(?:your|the|this|our|attached|formal|written|conditional|unconditional|enclosed)~{0,3}? (?:offer letter|letter of offer|job offer|offer of employment|employment offer|contract of employment|employment contract|offer from)", r"(?:conditional|formal|unconditional) offer", r"(?:your|draft|signed|the)~{0,2}? contract(?: is| are)?~{0,2}? (?:attached|enclosed|ready|below)", r"contract (?:attached|enclosed)",
             r"(?:attached|enclosed|enclosing|attaching|attach)~{0,4}? contract")
HINT = rule(r"interview\w*", r"next (?:stage|round)", r"final (?:stage|round)", r"shortlist\w*", r"assessment", r"case study", r"(?:coding|online|skills) (?:test|challenge)", r"congratulations", r"phone screen", r"(?:good|great|exciting) news", r"hackerrank",
            r"codility", r"hirevue", r"test link", r"meet you", r"take-home", r"(?:trial|taster) (?:shift|day)", r"start (?:date|on (?:mon|tues|wednes|thurs|fri|satur|sun)day)")
SORRY = rule(r"unfortunately", r"sadly", r"regret\w*", r"sorry(?! (?:for|about))", r"afraid", r"disappoint\w*")
WEAK = rule(r"(?:other|another|stronger) (?:candidate|applicant)s?", r"wish(?:ing)? you~{0,8}? (?:search|career|careers|future|endeavou?rs?|success)", r"(?:best|good)(?: of)? luck~{0,2}? (?:with|in)~{0,3}? (?:search|career|future|hunt)", r"apply(?:ing)? (?:again|for (?:other|future))",
            r"encourage you to", r"on file(?: [\w-]+){0,2}? (?:in case|should|for (?:any )?(?:future|other|similar))", r"(?:after|following|having)~{0,5}? (?:review\w*|consider\w*|deliberat\w*|reflection|evaluat\w*)",
            r"(?:we|i|team|board|panel|client)(?: have| has)?(?: now)? (?:reviewed|considered|completed|concluded|decided|determined|made)", r"(?:difficult|tough|hard|final) (?:decision|choice)", r"although", r"while we", r"come to an end", r"no longer",
            r"looking for (?:someone|somebody|a candidate|candidates)", r"more experience", r"feedback on your", r"filled", r"(?:gone|went|go|going) (?:with|to|for) (?:a|an|the|another|someone|somebody)", r"(?:already|just) (?:hired|took|taken|appointed|offered)", r"best of luck", r"(?:all the|very) best (?:with|in|for)", r"good luck (?:with|in)")
# What says nothing yet: "if you are selected, we will ...", "until the position is filled", "successful applicants will be invited", "thank you for the interview"
WHEN = re.compile(r"\b(?:(?:if|unless|whether|until|once|when|in case|should (?=you|your|we|there|a |the |this|it))\b(?! you(?: \w+){0,2} (?:interested|available|free|happy|like|able|wish|want|agree)\b)[^,]*?\b(?:successful|unsuccessful|selected|shortlisted|short-listed"
                  r"|chosen|invited|hear|heard|contacted|not (?:receive|received|complete|completed|respond|reply|attend|submit|return|provide|able|make|suit|work)|unable|cannot|match\w*|fit|suitable|suited|qualif\w+|mov(?:e|ing) (?:you|forward|ahead|on)|progress\w*|proceed\w*|tak(?:e|ing|en) (?:you|your|it)|considered"
                  r"|filled|closed|cancelled|withdrawn)\b|(?:if|should) (?:not|so|selected|shortlisted|successful|unsuccessful|chosen)\b|otherwise\b)")
BOOK = rule(r"(?<!to\x20)(?:book|pick|choose|select|schedule|grab) (?:a|an|your|one)~{0,3}? (?:slot|time|call|chat|appointment|interview)", r"calendly")
PAST = rule(r"(?:(?:thank(?:s| you)|appreciate\w*|grateful)(?: (?!not\b)[\w-]+){0,4}?|refer to|enjoyed|enjoying)(?: (?!not\b|appl|cv\b|resume\b|interest|like\b|would\b|want|invit|please\b|we\b)[\w'-]+){0,7}? "
            r"(?:interviews?|interviewing|interviewed|meeting|speaking|conversation|call|chat|assessment|test|exercise|presentation|task|case study)",
            r"(?:after|following|since)(?: (?:the|your|our|an?|this|that|these|recent|last|first|second|final|phone|video|telephone|initial|previous|interview|meeting|week's|yesterday's|today's|and|with|us)){1,5}? (?:interviews?|meeting|conversation|call|chat|assessment|test|exercise|presentation|task)",
            r"(?:great|good|lovely|nice|pleasure|glad|pleased)~{0,2}? to (?:have )?(?:met|meet|speak|spoken|talk|talked|interview|interviewed|chat)(?: (?:to|with))? you", commas=False)
PAPER_NOT = rule(r"(?:does|is|should|must|may|do)(?: [\w-]+)? not(?: (?!hesitate)[\w-]+){0,4}? (?:offer of employment|job offer|offer letter|contract)")
LATER = rule(r"(?:will|shall|may) (?:[\w-]+ ){0,3}?(?:contact|call|ring|phone|email|touch|reach out|give you a)(?: (?!not\b)[\w'&/.-]+){0,8}? (?:to|and) (?:arrange|schedule|set up|book|organi[sz]e|discuss)")
ALL = re.compile(r"^(?!.*\b(?:ask|asked|asking|please|invite you)\b).*\b(?:candidates|applicants|those|people|persons|everyone|everybody)\b")          # what holds for all of them; not "we ask everyone to record a video"
YOU = re.compile(r"(?<!thank )\b(?:you|your|yours)\b")
PROCESS = rule(r"interviews? (?:will|are|is|may|might|process|guide|tips|questions|stages?|takes?|dates?)", r"interviewing", r"process", r"shortlisting", r"how we hire")
NEXT = rule(r"what happens next", r"what to expect")
FINE = rule(r"(?:only|unable|cannot|not)~{0,8}? (?:contact\w*|respond\w*|reply|replied|write|get back|touch|feedback|answer\w*|notify|inform)", r"(?:may|might|can|could|will|is|are)~{0,3}? (?:take|taking|longer)", r"delay\w*", r"up to~{0,2}? (?:days|weeks)",
            r"(?:not|cannot|unable)~{0,4}? (?:reimburse|cover|pay|refund|visa|sponsorship|relocation)", r"not available (?:on|until|before|this|next)", r"(?:need|have|had) to (?:move|change|reschedule|postpone)", r"reschedul\w+", r"out sick", r"meet online", r"by video")
BEGUN = rule(r"unfortunately (?:due to|because of|given)")
ACTION = re.compile(r"\b(please (complete|provide|confirm|reply)|action required|missing information|right to work|documents? needed)\b")
RECEIPT = rule(r"(?:application|cv|resume|submission|form|letter|documents?|details)~{0,8}? (?:received|submitted|sent|landed|viewed|arrived|reviewed|under review|under consideration|came through|come through|safely|forwarded|passed)",
               r"(?:received|got|have|receive)(?: [\w-]+)? your (?:application|cv|resume|details|submission|letter|form)", r"(?:acknowledge|confirm)\w*~{0,4}? (?:receipt|received)", r"(?:confirmation of|confirms?) your application", r"application (?:confirmation|confirmed|acknowledge?ment|received|submitted)",
               r"(?:(?:will|to|be|currently|shall) (?:review|assess|read|look at|go through|work through)|(?:are|is|be|currently|now|still|am|team)~{0,2}? (?:reviewing|assessing|reading|looking at|going through|working through))~{0,3}? (?:your|all|every|each|the|applications?|them|everything)", r"your application~{0,8}? (?:with our team|shortly|soon|in progress|being)", r"submitted successfully",
               r"closing date", r"no decision yet", r"still (?:reviewing|considering|looking|working)")
THANKS = rule(r"thank(?:s| you)(?: so much| again| very much| a million| heaps)? for (?:your |the |taking |showing |expressing )?(?:recent |online |job |speculative )?(?:appl\w+|submitting|sending|interest|cv|resume)")
PLAIN = rule(r"(?:reply|respond|contact|touch|get back|hear from|automat\w+|unmonitored|account|portal|log ?in|website|site|page|follow us|equal opportunit\w+|privacy|personal data|questions?|regards|sincerely|team|careers?|recruit\w*|status|dear|hi|hello|thanks|thank you)")
TITLE = r"(?:manager|executive|representative|rep|associate|specialist|analyst|engineer|developer|coordinator|consultant|director|lead|officer|assistant|administrator|advis[eo]r|designer|planner|buyer|agent|partner|trainee|intern|clerk|handler|editor|supervisor" \
        r"|receptionist|secretary|architect|scientist|technician|accountant|recruiter|strategist|marketer|sdr|bdr|csm|copywriter|writer|cashier|driver|nurse|teacher|tutor|operator|president|producer|ambassador|paralegal|solicitor|counsel|controller|auditor|tester|programmer" \
        r"|trader|underwriter|broker|salesperson|apprentice|worker|carer|chef|barista|researcher|lecturer|head of \w+)"
THINGS = r"(?:card|loan|mortgage|account|visa|permit|overdraft|insurance|membership|refund|planning|grant|licen[cs]e|passport|tenancy|rental|lease|flat|apartment|house|course|college|school|credit)"
OTHER_USE = re.compile(rf"\b{THINGS}(?: (?:permission|credit))? applications?\b|\bapplications?\b(?: [\w-]+){{0,2}} (?:for|to open)(?: [\w'-]+){{0,3}}? {THINGS}\b(?!(?: [\w-]+){{0,2}} {TITLE}\b)")
SURE = re.compile(r"\b(?:role|position|vacancy|job|candida\w+|interview\w*|recruit\w*|hiring|cv|resume|shortlist\w*|careers?|talent)\b")
JOBLIKE = re.compile(r"\b(?:appl(?:ication|ying|ied|icant)s?|candida\w+|role|position|vacancy|job|interview\w*|cv|resume|hiring|recruit\w*|offer letter|contract|join us|shortlist\w*|careers?|talent|employment|offer of|(?:conditional|formal|written|our) offer|references?|reference checks?|starting salary|first day|start date|onboarding|assessment|hackerrank|codility|hirevue|coding test|take-home|trial shift|(?:second|final) round|join (?:us|our team|\w+) as)\b")
APPLIED = re.compile(r"\b(?:your (?:\w+ )?(?:application|candidacy|interest in)|(?:thanks|thank you)(?: \w+){0,2} for (?:applying|submitting)|you (?:recently |have |have recently )?applied|applying (?:for|to|at)|candidacy|application (?:for|to|at|status|update|received)"
                     r"|bewerbung|candidature|candidatura|sollicitatie|postulaci\w+|ans(?:\u00f6|\u00f8)k?\w*an|ans\u00f8gning|s\u00f8knad|hakemu\w*|rekrutac\w+|aplikac\w+)\b")
BULK = re.compile(r"\bunsubscribe\b|\bin (?:your |a )?browser\b|\bjob alert|\bnew jobs\b|\bjobs (?:for you|that match|matching)\b")
NOTHING, ELSE = "no rule knows its words", "an application for something else"
SURVEY = re.compile(r"\b(?:survey|candidate experience|rate your)\b")


OLDER = re.compile(r"(?im)^\s*(?:-+ ?(?:original message|urspr\u00fcngliche nachricht|message d'origine|mensaje original|messaggio originale|oorspronkelijk bericht)|_{10,}|on [^\n]{5,120}(?:\n[^\n]{0,80})? wrote:"
                   r"|(?:am|le|el|il|op|den) [^\n]{5,120}(?:\n[^\n]{0,80})? (?:schrieb|a \u00e9crit|escribi\u00f3|ha scritto|schreef|skrev)\b[^\n]{0,80}:"
                   r"|(?:from|von|de|da|van) ?: [^\n]+\n(?:sent|date|gesendet|datum|envoy\u00e9|enviado(?: el)?|inviato|verzonden|fecha|data) ?: )")
FORWARD = re.compile(r"(?i)^\s*(?:fwd?|wg|tr|rv|i|doorst)\s*:|forwarded message|weitergeleitete nachricht|message transf\u00e9r\u00e9|mensaje reenviado|messaggio inoltrato|doorgestuurd bericht")


def own_text(subject, body):
    """The words of a mail without the older ones that are quoted below them. In a mail that somebody passed on, the older one is what counts: all of it."""
    body = body[:20000]
    if FORWARD.search(subject) or FORWARD.search(body[:400]):
        return re.sub(r"(?m)^\s*>+ ?", "", body)
    return re.sub(r"(?m)^\s*>.*$", "", OLDER.split(body)[0])


def sentences(subject, body):
    """The subject and each sentence of a mail, ready for the rules. Without the older mails that are quoted below it."""
    text = own_text(subject, body).replace("\u2019", "'").lower()
    text = re.sub(r"https?://(?:www\.)?([\w-]+)\S*", r" \1 ", text)
    out = []
    for s in [subject.replace("\u2019", "'").lower()] + re.split(r"(?:\r?\n[ \t]*){2,}|[\u2022\u00b7]|(?<!\be\.g)(?<!\bi\.e)(?<!\bltd)(?<!\binc)(?<!\bno)(?<!\breq)(?<!\bref)(?<!\bmr)(?<!\bms)(?<!\bdr)(?<!\bapprox)[.!?]+(?=\s|$)", text):
        s = re.sub(r"\s+(?:-+|\u2013|\u2014|\|)\s+|\s*[:;()\[\]\u2013\u2014]\s*|[!?.]+(?=\s|$)", ", ", s).replace('"', "")
        for a, b in SHORT:
            s = s.replace(a, b)
        if s := re.sub(r"(?:\s*,)+", ",", " ".join(s.split())).strip(" ,"):
            out.append(s)
    return out


def read_mail(subject, body, known=False):
    """(label, the words that say so): offer, rejection, interview, assessment, action, acknowledgement, unclear, or other (no rule knows a word of it).
    known: it comes from a person at a company in the tracker. Then it is never "other": "The vote went to somebody else" has no word about a job in it."""
    found, lines, plain = {}, sentences(subject, body), set()

    def see(kind, rx, text):
        if m := rx.search(text):
            found.setdefault(kind, m.group())
        return m
    for n, s in enumerate(lines):
        when = None if re.search(r"\btake this (?:e-?mail|message|letter|note) as\b", s) else WHEN.search(s)          # "if we could take two people ..., but we have chosen somebody else": what stands before it and after a "but" can still be a no
        said = PAPER_NOT.sub(" ", PAST.sub(" ", s[:when.start()] + " | " + " ".join(re.split(r"\bbut\b|\bhowever\b", s[when.end():], maxsplit=1)[1:]) if when else s))
        rest = said
        small = n == 0 or len(s.split()) < 6 or PLAIN.search(s) or ALL.search(s) and not YOU.search(s)
        if when or any(rx.search(s) for rx in (THANKS, FINE, LATER, PAPER_NOT)) or small and not re.search(r"\b(?:not(?! (?:reply|respond|monitored|share|hesitate|forget))|no|nobody|none|but|however)\b", s):
            plain.add(n)
        if m := NO.search(said):
            waits = re.search(r"\b(?:without|until|unless|before) (?:you|your|we|receiv\w+|the|a|this|these|proof)\b", said)
            found.setdefault("weak" if waits else "no", m.group())
            rest = said[:m.start()] + " | " + " ".join(re.split(r",| but | however | instead ", said[m.end():], maxsplit=1)[1:])
        elif (m := SORRY.search(said)) and (" but " in said or not FINE.search(said)) and not (n == len(lines) - 1 and BEGUN.search(said) and not re.search(r"[.!?]\s*$", body)):
            found.setdefault("sorry", m.group())
        see("weak", WEAK, said)
        if when or re.search(r"\b(?:if|should|whether) (?:the|we|our|they|there|he|she|one|a|your|it|this|any\w*)\b", rest):
            see("hint", BOOK, s)
        elif not (ALL.search(rest) and not YOU.search(rest)) and not NEXT.search(rest) and not (PROCESS.search(rest) and not YOU.search(rest)):
            for kind, rx in (("offer", OFFER), ("paper", PAPER), ("hint" if LATER.search(rest) else "interview", INVITE), ("hint" if LATER.search(rest) else "talk", TALK), ("assessment", TEST), ("hint", HINT)):
                see("hint" if not n and s.startswith(("re, ", "aw, ", "sv, ")) else kind, rx, rest)          # the subject of an answer is older than the answer
            if not n and re.match(r"(?:re, |fwd?, )?(?:your |job )?offer\b", rest):
                found.setdefault("paper", "offer")
    text = " ".join(lines)
    if talk := found.pop("talk", None):
        found.setdefault("interview" if TIME.search(" ".join(lines[1:])) else "hint", talk)
    yes = [k for k in ("offer", "paper", "interview", "assessment") if k in found]
    signs = "; ".join(f'{k}: "{found[k]}"' for k in ("no", "sorry", "weak", *yes, "hint") if k in found)
    if not JOBLIKE.search(text) and not re.search(rf"\b{TITLE}s?\b", subject, re.I):
        return ("unclear", signs or NOTHING) if known else ("other", "")
    if OTHER_USE.search(text) and ("no" in found or yes or not SURE.search(text)):         # a bank or an office says "your application was unsuccessful" too
        return ("unclear", signs) if SURE.search(text) else ("other", ELSE)
    if "no" in found:
        return "unclear" if yes else "rejection", signs
    if yes:
        if yes[0] == "offer" or yes == ["paper"]:
            return "offer", signs
        return "unclear" if "sorry" in found or yes[0] == "paper" else yes[0], signs
    if {"sorry", "weak", "hint"} & set(found):
        return "unclear", signs
    if ACTION.search(text):
        return "action", ""
    # "Thanks for applying" stands in front of a no and of a task too: without a word that the application is there or being read, the rest must be small talk
    if any(RECEIPT.search(s) for s in lines) or any(THANKS.search(s) for s in lines) and len(plain) == len(lines):
        return "acknowledgement", ""
    return ("unclear", NOTHING) if known or any(THANKS.search(s) for s in lines) else ("other", "")


def classify(subject, body):
    return read_mail(subject, body)[0]


# Which job. A wrong suggestion is worse than none, so a company counts only where the mail speaks as this company or about an application to it.
# These words beside a name belong to it in a sender or a signature; a further word with a capital letter makes another company ("Shell", "Shell Bay Hotel")
BESIDE = set("""careers career recruitment recruiting recruiter recruiters talent acquisition team hr human resources people jobs job hiring department office ireland irl uk us usa eu europe emea global international group
holdings ltd limited pvt pty private sarl kg plc inc incorporated llc llp gmbh ag se bv nv sa sas srl spa ab oy oyj as aps dac uc teoranta teo co company corp corporation the no-reply noreply notifications notification donotreply application
applications interview interviews interviewing candidate candidates update updates status role position your offer invitation support hello info online next we you thank thanks hi dear please this our i if it in on for to and & unfortunately
after regards kind best re fw fwd your has have is are was will would and or at with from by via as of new news final phone video first second intro introductory call test assessment outcome feedback confirmation received
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december""".split())
SYSTEMS = set("""workday myworkday myworkdayjobs greenhouse lever icims smartrecruiters workable workablemail ashby ashbyhq teamtailor personio recruitee jobvite taleo successfactors bamboohr jazzhr breezy hirevue hackerrank codility
testgorilla calendly linkedin indeed glassdoor irishjobs jobsie monster reed totaljobs stepstone xing welcometothejungle""".split())
PRODUCT = re.compile(r"\s*(?:'s\s+)?(?:meet|calendar|forms?|drive|docs|sheets|play|pay|maps|cloud|workspace|ads|analytics|teams|365|office|outlook|excel|word|azure|dynamics|store|music|tv|id|accounts?|prime|quest|business suite|profile|page|link|app|meeting"
                     r"|crm|software|platform|integration|certifi\w+|experience|skills?|knowledge|users?|customers?|apply|messag\w+|premium|recruiter)\b", re.I)
RANK = set("""senior sr junior jr lead head principal staff chief regional area global national associate assistant deputy graduate trainee enterprise strategic key commercial group inside outside field digital technical mid midmarket mid-market
smb partner channel international retail hiring general project product brand email content social performance growth customer online area night store shop office vice corporate major named new business executive""".split())
LITTLE = set("the a an our this your my role position job post vacancy opening of for as in at with and or to full-time part-time fulltime parttime permanent contract temporary remote hybrid onsite open re application interview m f d w x all genders".split())
TOOLS = set("zoom microsoft teams google skype webex slack whatsapp".split())                     # "a Zoom interview" is an interview by video and not one at Zoom
PEOPLE = r"(?:careers?|recruit\w*|talent|hiring|people team|hr|human resources)"
KEEP_MARKS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u00df": "ss", "\u00f8": "o", "\u00d8": "O", "\u0142": "l", "\u0141": "L"})
UMLAUTS = str.maketrans({"\u00e4": "ae", "\u00f6": "oe", "\u00fc": "ue", "\u00c4": "Ae", "\u00d6": "Oe", "\u00dc": "Ue"})


def fold(text):
    """The same text without accents, with straight quotes and "&" for "and". Capital letters stay."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFC", text or "").translate(KEEP_MARKS))
    return re.sub(r"\s(?:and|And|AND|&amp;)\s", " & ", "".join(c for c in text if not unicodedata.combining(c)))


@functools.lru_cache(maxsize=4096)
def names_of(company):
    """What a mail may call this company: "Müller Logistik GmbH" is Mueller Logistik and Muller Logistik too."""
    full, out = re.sub(r"\s*[(\[].*", "", unicodedata.normalize("NFC", company or "")).strip(), []
    for name in (fold(full), fold(full.translate(UMLAUTS))):
        words = re.sub(r"\.(?:ie|com|io|ai|co|net|org|eu|uk)$", "", name).split()
        while len(words) > 1 and words[-1].lower().strip(".,") in BESIDE and words[-2].lower() not in ("of", "&", "the", "for"):
            words.pop()
        out += [name, " ".join(words).rstrip(" ,&")]
    return tuple(n for n in dict.fromkeys(out) if len(n) > 1)


def squeezed(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def is_from(company, role, sender, subject, body):
    """Does this mail speak as this company, or about an application to it?"""
    shown, _, address = sender.rpartition("<")
    shown, address = (fold(shown).strip(' "\''), address.strip("> ").lower()) if "@" in address else (fold(sender), "")
    shown = re.split(r"\s+via\s+", shown)[0]
    subject, body, job = fold(subject), fold(re.sub(r"(?i)\b(?:powered|sent|provided) (?:by|via|through|with) [^\n.]{2,40}", " ", body[:6000])), fold(title_of(role)).split()
    host, everything = re.split(r"[.@_+-]", address), squeezed(sender) + squeezed(fold(sender)) + squeezed(subject) + squeezed(body)
    for name in names_of(company):
        key = squeezed(name)
        if key not in everything and key not in everything.replace("and", ""):                 # most companies in the tracker are not in this mail
            continue
        system = key in SYSTEMS
        if not system:
            for part in re.split(r"\s*[|()/,@\u2013]\s*|\s+-\s+|\s+(?:via|from|at|for|on behalf of)\s+", shown):
                if squeezed(" ".join(w for w in part.split() if w.lower().strip(".,") not in BESIDE)) == squeezed(" ".join(w for w in name.split() if w.lower().strip(".,") not in BESIDE) or name):
                    return True
            if len(key) > 2 and not re.search(r"calendar|meet|forms|drive|docs|comments|accounts|billing|receipts?\b|payments?\b|invoice|orders?\b|store|news|academy|learn", address) and any(
                    key in (x, x.replace("and", ""), re.sub(r"^(?:careers?|jobs?|hr|talent|recruitment|mail|team)|(?:careers?|jobs?|hr|talent|recruitment|recruiting|hiring|mail|group|ireland)$", "", x))
                    or len(x) > 4 and key.startswith(x) and re.search(r"(?<![\w&])" + re.escape(name).replace(r"\ ", r"\s+") + r"(?!\w)", f"{subject}\n{body}", re.I) for x in host):
                return True           # the address may have the first word only ("tavira" for Tavira Analytics) when the whole name stands in the mail
        one = len(name.split()) == 1
        n = r"(?<![\w&])" + (f"(?-i:{re.escape(name[0])})" if one and name[0].isupper() and "." not in name else re.escape(name[0])) + re.escape(name[1:]).replace(r"\ ", r"\s+") + r"(?!\w)"
        joined = r"\b(?:application|candidacy|interview\w*|role|position|job|vacancy|post|offer|careers?|career opportunit\w+|joining|join|welcome|working|work|employment|internship|interest|interested|applying|applied|apply|opportunit\w+)\b(?:[^\w.!?\n]+[\w'&/+#-]+){0,9}?\s+"
        ways = [rf"{joined}(?:to|at|with|in|from|for|by|of)\s+(?:the\s+)?{n}", rf"{n}(?:'s)?\s+(?:{PEOPLE}|team)\b", rf"(?:^|[.!?,]\s+|\n\s*){n}\s+(?:has|have|would|will|wants?|loved|liked|team|received|invites?)\b",
                rf"(?m)^[ \t]*(?:the\s+)?{n}(?:[.,]?[ \t]+[\w&.]+){{0,3}}[ \t]*$",
                rf"\b(?:sent|submitted|forwarded)\s+to\s+{n}", rf"\b(?:greetings|regards|behalf|here)\s+(?:from|of|at)\s+{n}"]
        if system:
            ways = [rf"\b(?:application|applying|applied)\b(?:[^\w.!?\n]+[\w'&/+#-]+){{0,7}}?\s+to\s+{n}", rf"\b(?:interview\w*|role|position|candidacy|careers?|job)\b(?:[^\w.!?\n]+[\w'&/+#-]+){{0,5}}?\s+(?:at|with)\s+{n}", rf"{n}\s+{PEOPLE}\b"]
        elif one:
            ways.append(rf"(?:^|[-\u2013|:,(@/]\s*|<>\s*){n}(?=\s*(?:$|[-\u2013|:,)!?/]|<>))|\b(?:your|from|at|with|to|by|about)\s+{n}|{n}(?:'s)?\s+(?:application|interview|offer)\b")
        else:
            ways.append(n)
        for text, some in ((subject, ways), (body, ways[:-1] if not system else ways)):
            for way, m in ((way, m) for way in some for m in re.finditer(way, text, re.I)):
                end = max((x.end() for x in re.finditer(n, m.group(), re.I)), default=len(m.group())) + m.start()
                tail = text[end:]
                more = [w.strip("'") for w in re.match(r"(?:[ \t]+[\w'&/+#-]+){0,6}", tail).group().split()]
                if name.lower() in TOOLS and re.match(r"\s+(?:video |online |phone )?(?:interview|call|chat|link|invit\w+|session|round|screening|details)\b", tail, re.I):
                    continue
                if PRODUCT.match(tail) or not more:
                    if more:
                        continue
                    return True
                if way.startswith("(?m)^") and more[0].islower() and more[0] not in BESIDE:                  # "Next steps" on a line of its own
                    continue
                if [w.lower() for w in more[:len(job)]] == job and job:
                    return True
                if (more[0][0].isupper() or more[0] == "&") and more[0].lower() not in BESIDE - {"&"}:       # a longer name, or the name inside a job title
                    continue
                return True
    return False


SAME = {"rep": "representative", "reps": "representative", "exec": "executive", "mgr": "manager", "dev": "development", "sr": "senior", "jr": "junior", "acct": "account", "admin": "administrator", "asst": "assistant", "eng": "engineer", "advisor": "adviser",
        "cs": "customer success", "sdr": "sales development representative", "bdr": "business development representative", "csm": "customer success manager", "ae": "account executive", "am": "account manager"}


def words_in(title):
    """The words of a title as they are compared: written out, without the s of a plural, without what is no part of the job itself."""
    said = " ".join(SAME.get(w, w) for w in title_of(title).split()).split()
    return {SAME.get(w, w) if len(w) < 5 else re.sub(r"(?<!s)s$", "", w) for w in said if w not in LITTLE and not re.search(r"\d", w)}


def same_job(said, role):
    """Is the title in the mail the one in the tracker? One may say more ("Account Manager, Dublin"), but not of another rank ("Senior Account Manager")."""
    a, b = words_in(said), words_in(role)
    short = "".join(w[0] for w in title_of(role).split() if w not in LITTLE)
    if short in title_of(said).split() and len(short) > 1:
        return True
    return bool(a and b) and (a <= b or b <= a) and not (a ^ b) & RANK


def title_in(text, subject=False):
    """A job title that a mail names itself, "" when it names none: "your application for Data Analyst", "the Data Analyst role"."""
    text = re.sub(r"[()\[\]]", " ", fold(text))
    ways = [r"\b(?:application|applying|applied|apply|candidacy|considered|interview\w*|interest(?:ed)?|selected|shortlisted|position|contract|vacancy|opening|opportunity|hiring|recruiting|looking|suited|suitable|offer you|job)\b[^.\n,;:]{0,25}?\b(?:for|as|to|in|of)\s+(?:(?:the|our|an?|this)\s+)?(?:(?:role|position|post|job|vacancy)\s+(?:of|as|for)\s+)?(?:(?:the|an?)\s+)?"
            rf"((?:(?!at\b|with\b|and\b|from\b|has\b|role\b|position\b)[\w/&+#'-]+\s+){{0,6}}?{TITLE})\b",
            rf"\b(?:the|our|an?|this|for)\s+((?:(?!at\b|with\b|and\b|from\b|the\b|our\b|an?\b|for\b|as\b)[\w/&+#'-]+\s+){{0,6}}?{TITLE}(?:\s+[\w/&+#'-]+){{0,2}}?)\s+(?:role|position|job|post|vacancy|opening|opportunity)\b"]
    ways.append(rf"(?im)^\W*(?:role|position|job title|job|vacancy|title)\s*:\s*((?:[\w/&+#'-]+\s+){{0,6}}?{TITLE})\b")
    if subject:
        ways.append(rf"(?:^|[-\u2013|:,(]\s*|\bre:?\s+)((?:(?!at\b|with\b|and\b|from\b|your\b|our\b|the\b|for\b|to\b)[\w/&+#'-]+\s+){{0,6}}?{TITLE})(?=\s*(?:$|[-\u2013|:,)(]|at\b|with\b|role\b|position\b|application\b|interview\b))")
    for way in ways:
        for m in re.finditer(way, text, re.I):
            if not re.match(r"(?:hiring|recruit\w*|line|talent|your|my|her|his|their|new)\b", m.group(1), re.I):
                return m.group(1)
    return ""


def signed(body):
    """The mail without the lines of a signature that name the job of the one who writes: "Declan Moore / Sales Manager"."""
    lines = body.splitlines()
    full = [n for n, x in enumerate(lines) if x.strip()]
    for n in full[-9:] if len(full) > 3 else ():
        if len(lines[n].split()) < 9 and re.search(rf"\b{TITLE}\b", lines[n], re.I) and not re.search(r"(?i)\b(?:role|position|application|job|vacancy|post|interview)\b|:", lines[n]):
            lines[n] = ""
    return "\n".join(lines)


def jobs_at(sender, subject, body, apps):
    """The jobs in the tracker at the company that this email comes from or speaks of."""
    return [i for i, a in apps.items() if is_from(a.get("company"), a.get("role"), sender, subject, body)]


def match_app(sender, subject, body, apps, at=None):
    """The job that an email is about: its company, and of the jobs at this company the one whose title or number the email names, first in the subject, then in
    its text, also when that one has its answer already. No title in it: the only one that still waits for an answer. None when the tracker does not have the title
    that the email names, when it names two, and when more than one job waits, also with the same title: the one who runs this reads the email."""
    at = jobs_at(sender, subject, body, apps) if at is None else at
    waits = lambda some: [i for i in some if apps[i].get("status") in ("applied", "interview")]  # noqa: E731
    body = signed(body)[:3000]
    everything = f" {title_of(re.sub(r'[()]', ' ', fold(f'{subject} {body}')))} "

    def one(some, tail=False):
        """The one of them whose own words stand in the mail ("French", "Galway"), else the one that waits for an answer. tail: only what stands behind the title."""
        roles = {i: apps[i].get("role") or "" for i in some}
        sets = {i: words_in(re.sub(r"[()]", " ", " ".join(re.split(r"\s[-–]\s|[,(|/]", r, maxsplit=1)[1:]) if tail else r)) for i, r in roles.items()}
        own = {i: w - set().union(*(v for k, v in sets.items() if k != i)) for i, w in sets.items()}
        hits = [i for i in some if any(re.search(rf"(?<= ){re.escape(w)}s?(?= )", everything) for w in own[i])] if len(some) > 1 else some
        some = hits if len(hits) == 1 else waits(some) or ([max(some, key=lambda i: apps[i].get("date") or "")] if some and not tail else [])
        return some[0] if len(some) == 1 else None
    if len(at) > 1:
        numbers = {i: re.findall(r"\b(?=[\w-]*\d{4})[\w-]{5,}\b", apps[i].get("role") or "") for i in at}
        if len(some := [i for i in at if any(re.search(rf"\b{re.escape(n)}\b", f"{subject} {body}", re.I) for n in numbers[i])]) == 1:
            return some[0]
    for text in (subject, body) if at else ():
        words, named = f" {title_of(re.sub(r'[()]', ' ', fold(text)))} ", {}
        for i, t in ((i, fold(title_of(x))) for i in at for x in (apps[i].get("role"), re.sub(r"[()]", " ", apps[i].get("role") or ""))):       # without and with what stands in brackets
            for m in re.finditer(rf"(?<= )(?:(\S+) )?{re.escape(t)}(?= )", words) if t else ():
                if m.group(1) not in RANK and (" " in t or text is subject or re.search(rf" (?:for|as|of)(?: (?:the|a|an|our))? {re.escape(t)} | {re.escape(t)} (?:role|position|job|post|vacancy) ", words)):
                    named[i] = t
        if named:
            long = max(named.values(), key=len)
            if any(t not in long for t in named.values()):
                return None
            return one([i for i, t in named.items() if t == long])
        if said := title_in(text, text is subject):
            return one([i for i in at if same_job(said, apps[i].get("role"))])
    return at[0] if len(at) == 1 else one(at, tail=True)
