"""Regression test for ATS Hound. Run after ANY change to tools/ats_hound.py or data/ats_hound_dict.json.

  python tools/ats_hound_test.py          # exit 0 = pass, 1 = fail
  python tools/ats_hound_test.py --now    # print the scores as they are now, for the table below

The papers of the made-up people (profile.example, clients/demo-nora), each scored against every made-up posting: the scores must be
exactly the ones in the table. When a change of the scorer is meant to move them, look at each new number and write it into the table.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ats_hound as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CV = {"Lanternworks_v8": "profile.example/papers", "FernwaySoftware_v8": "clients/demo-nora/resumes_md", "TidewellAnalytics_v8": "clients/demo-nora/resumes_md"}
JD = {"Lanternworks": "profile.example/papers", "Pinefield": "profile.example/papers", "FernwaySoftware": "clients/demo-nora/jobs", "TidewellAnalytics": "clients/demo-nora/jobs"}
# resume -> score for each posting, in the order of JD
WANT = {
    "Lanternworks_v8": [94, 85, 42, 50],
    "FernwaySoftware_v8": [44, 49, 94, 86],
    "TidewellAnalytics_v8": [41, 43, 78, 90],
}

# Texts that name a degree, and texts with the same letters that name none: the resume and the posting are read the same way.
DEGREES = """B.Sc. in Physics;BSc (Hons) Nursing;bsc computer science;BScN;BSN, RN;B.Com, Eastwall University;BCom;LLB;LL.B. (Hons);LL.M;LLM in Commercial Law;HND in Engineering;MBA;BBA
M.Sc. Data Science;PhD;Ph.D. in Chemistry;B.Tech;MTech;B.Eng.;MEng;M.Eng in Civil Engineering;BEd;B.Ed. (Primary);Associate degree in Nursing;Associate's degree;Associate of Arts;Foundation degree
Foundation Degree in Early Years;Bachelor of Arts;Bachelor's;Master's in History;Masters in Finance;Master of Business Administration;Doctor of Philosophy;a degree in marketing or a similar subject
Third-level degree;Level 8 degree;a 2:1 degree;a 2.1 degree;degree-qualified;Degree of Bachelor of Laws;a degree of science or arts;University degree required;- BA in History;BA, English and Drama;B.A. Economics;BA (Hons) Music;B.A. in French;ba in marketing
BA/BS required;BA or BS;BA or equivalent;MA in Modern Languages;- MA History;Eastwall University, MA in Film;MA, Eastwall University, 2019;M.A. (Linguistics)
MA | Lee Valley College | 2020;BS in Computer Science;MS in Data Analytics;M.S., Physics;MD, Eastwall Medical School;M.D. in Cardiology;MD or DO;MFA in Theatre;B.E. in Mechanical Engineering;BA degree
Master of Public Health, Eastwall University, 2020;Master of Social Work;Master of Finance;Master of Public Administration;Master of Computer Science;Doctor of Physical Therapy;BComm, Eastwall, 2018;B.Comm (Honours);M.Phil. in Economics
BE Civil Engineering, Eastwall;BE (Mechanical);BE/BTech/MCA;MCA;BCA, Eastwall University;MPH;Juris Doctor;JD from an accredited law school;BA, UCD, 2018;2015 - 2016 MA History, UCD;a bachelor's degree is preferred
BE, Eastwall University;BE (ECE), Eastwall University;2017 BCA Eastwall University;BCA 2017, Eastwall University;MCA 2014;2012 - 2014 MCA;- MCA;BCA/MCA;MCA (Computer Applications);LLM, Eastwall College, 2019;JD, Eastwall Law School
MSN, Eastwall University;BBS, UCD;Eastwall University, BE, 2015;BE Computer Science;BE Civil, 2015;BE Electronics and Communication;Completed BE Mechanical Engineering in 2012
PharmD;BDS, Eastwall University;DVM, Eastwall University;DNP, Eastwall University;EdD;PsyD;BSBA;BMus;MRes Biology;M.P.H.;M.S.W.;MB BCh BAO;B. Com;B Tech Computer Science;BA in Early Childhood Studies;MA in Creative Writing
Master of Technology;Master of Construction Management;Master of Hospitality Management;Master of Supply Chain Management;Master of Applied Finance;Master of Cyber Security;Master of Design, Eastwall;Master of Marketing, Eastwall University
Candidates who do not have a relevant degree will not be considered;Please do not apply if you do not have a degree;If you don't have a degree, please don't apply;If you do not have a degree you must have 5 years of experience
Those who do not have a degree must show equivalent experience;No candidate without a degree will be considered;A degree is not only required but essential;A degree is not optional;Degree required, experience not essential
Bachelor's degree required, master's not required;Bachelor's degree in Marketing, Business or a related field. Driving licence not required;Degree in Business required, driving licence not required
A bachelor's degree is preferred, but experience is not essential;PhD not required but MSc needed;Bachelor's degree or equivalent experience required;No experience needed. Degree required;BSc, optional modules in law
Bachelor's degree, not required to travel;Degree in Engineering - not required to work weekends;You have a bachelor's degree, not needed: driving licence;Degree in Social Care required, driving licence not essential
Degree in Business and driving licence not required;You have a degree in IT and you are not required to travel;You must have a degree or diploma;No previous experience: degree required
BE Mechanical;BE - Mechanical, 2015;Eastwall University, BE Mechanical;Jane Doe, BE Civil Engineering;LLM (Commercial Law), Eastwall University;Diploma, B Tech;Master of Marketing;MSN in Nursing"""
NO_DEGREE = """a high degree of accuracy;high degree of care;a degree of flexibility;a strong degree of attention to detail;degree of independence;a high degree of business acumen;to a high degree;some degree
360-degree feedback;cut at a 45 degree angle;a 90 degree bend;20 degrees;third-degree burns;no degree needed;a degree is not required;Boston, MA;Boston, MA 02110;Boston, MA, Marketing Manager;Office in Boston, MA in the business district
Baltimore, MD;Baltimore, MD, Finance team;the MD, Finance;MD of a small firm;Reports to the MD in Dublin;Yo-Yo Ma;M.A. Jones;MS Office;MS Excel, data entry;MS Project management;BA for the finance team;Senior BA, Business Analysis
BA in our data team;flights with BA;BS 7671;BS EN 1090;Li Meng;bed in nursing home;a bed in nursing care;March in Business;med school supplies;LLM, prompts and data;LLM in production;LLM tools;MFA and VPN;MSN Ads;scrum master
master data;webmaster;master the art of sales;www.b.com;commas;abattoir;diplomacy
You don't need a degree to apply;You do not need a degree for this role;You won’t need any formal degree;No formal degree required;No university degree required;No bachelor's degree needed;There is no need for a degree
We hire people with or without a degree;Don't have a degree? Apply anyway;A degree isn't required, attitude counts;A degree is not a requirement;A bachelor's degree is not required;Degree desirable but not essential
to a lesser degree;contribute to a significant degree;become a master of design;TO BE CIVIL AND FAIR;BE PART OF IT;a speed of 30 MPH;30MPH;MCA sales;MCA (merchant cash advance) leads;JD attached;for MS Project;commit to MA
Mental Capacity Act (MCA);You know the Mental Capacity Act (MCA) and safeguarding;- MCA, DoLS and first aid training;Trained in safeguarding (MCA/DoLS);manual handling, infection control and MCA.;Knowledge of the MCA 2005
Maritime and Coastguard Agency (MCA) medical;In 2019 MCA sales rose;KNOW THE MCA AND BE READY;APPLICANTS MUST BE COMPUTER LITERATE;WILL BE PRODUCTION FOCUSED;PARTS MUST BE STRUCTURAL;BE COMPUTER LITERATE;LET IT BE: computer repairs
BE Production Assistant;BE CIVIL, BE FAIR;BE ELECTRICAL AND SAFE;JOIN OUR COLLEGE, BE PUNCTUAL;Degree in Business desirable but not essential;A degree in computer science is not required;Bachelor's degree preferred, not required
Bachelor's degree (preferred but not required);Bachelor's degree strongly preferred but not required;Bachelor's degree in business preferred but not required;Bachelor's degree (not required);Degree: not required
Bachelor's degree or equivalent experience preferred but not required;A degree would be an advantage but is not essential;A degree is advantageous but not essential;A degree will not be required;A degree is no longer required;A degree is optional
No experience or degree required;No formal qualifications or degree required;No computer science degree required;No MBA required;You don't need a bachelor's;You are not required to have a degree;There is no requirement for a degree
Even if you do not have a degree, talk to us;If you don't have a degree, apply anyway;If you do not have a degree, that's fine;Don’t have a degree?;be the master of design;become the master of marketing;true master of design
Master of design tools;Master of management games;Doctor of marketing;Master of Ceremonies;Series B Tech Startup;We raised a Series B. Tech stack: Python;Plan B tech support;EDD and sanctions checks;BDS and sanctions checks;DNP orders
DVM and oscilloscope;60 M.P.H.;Python, LLM, University projects;JD: University Lecturer;Notify the BA in writing
A degree in IT is not required;A degree in social care is not required;Degree in Social Care desirable but not essential;A degree in childcare is not essential;A degree in early childhood education is not required
A degree in health and social care is not required;A degree is not required to apply;Bachelor's degree (not required to apply);No IT degree required;No CS degree required;You do not have to hold a degree
Trained in MCA, 2021;MCA (2019), manual handling (2020);First aid 2022, MCA 2022;MCA (2005);Ghent, BE - Mechanical;Brussels, BE, Mechanical;Brussels, BE | Civil Engineering;MUST ALSO BE MECHANICAL;WORK WILL ALWAYS BE CHEMICAL.
Skills: LLM (GPT), University research;RAG/LLM, Eastwall University course;Block A, B Tech Park;A, B and M Tech teams;Level A/B Tech;Drivers in Class A, B Com;Master of Data Entry;Master of Marketing Automation"""
# posting -> the title that is looked for
TITLES = {"Welder. You weld with TIG. A driver licence is needed": "Welder", "We need a clean driver licence and a coordinator": "Coordinator", "Van driver's license needed, chef wanted": "Chef",
          "Delivery Driver with a driver licence": "Delivery Driver", "Driver, full time": "Driver", "Be a driver of change in our engineering group": None, "Work ahead, show leadership": None,
          "contractors and an actor": None, "Registered nurse for our nursing home": "Registered Nurse",
          "Software Engineers wanted for our team": "Software Engineer", "Hiring Registered Nurses in Dublin": "Registered Nurse", "We need Welders": "Welder", "Waitresses wanted": "Waitress",
          "Marketing Executive. You support our Account Managers": "Marketing Executive", "As a new joiner you get full training. Quality Engineer wanted": "Engineer",
          "Quality Engineer at Cook Medical, Limerick": "Engineer", "Tax Consultant, Baker Tilly": "Consultant", "Courier services: Operations Specialist": "Specialist",
          "Platform Engineer with Chef, Puppet or Ansible": "Engineer", "Platform Engineer: Terraform and Chef": "Engineer", "Chef and kitchen team wanted": "Chef",
          "HR Executive. You support our Sales Managers": "Executive", "Care Home Manager. You manage nurses and carers": "Manager", "Fleet Manager. You plan the routes of our drivers": "Manager",
          "Engineering Manager. You manage software engineers": "Manager", "Payroll Manager. Process joiners and leavers each month": "Manager", "Head of Strategy. You understand the key business drivers": "Head",
          "Nursing Aide. Use good body mechanics when lifting": None, "Legal Counsel. Note to recruiters: we do not accept agency CVs": None, "Drivers wanted": "Driver", "We are looking for drivers in Cork": "Driver",
          "We’re hiring experienced, reliable mechanics": "Mechanic", "Software Engineers wanted. You report to the Engineering Manager": "Software Engineer", "Fleet Manager. You work out the number of drivers needed": "Manager",
          "HR Manager. You are responsible for hiring nurses and carers": "Manager", "Our software engineers build the app": "Software Engineer", "Courier Partner wanted": "Courier", "Commis Chef and salt baking": "Chef",
          "DevOps Lead. Tools: Chef & Puppet": "Lead", "Puppet / Chef": None, "Chef / Puppet": None, "Chef, Jenkins, Puppet": None, "Systems Engineer. You own the joiner, mover, leaver process": "Engineer",
          "HR Manager. Duties: hiring nurses and carers": "Manager", "HR Manager. We are recruiting nurses all year": "Manager", "Operations Executive. We need drivers to log their hours": "Executive",
          "Talent Lead. Your tasks: hiring engineers in Berlin": "Lead", "Head of Care. We need carers who stay": "Head", "We need nurses to join our team. You report to the Ward Manager": "Nurse",
          "Head office in Dublin. We are hiring drivers": "Driver", "Acme Transport. Looking for drivers in Cork": "Driver", "Head Chefs wanted": "Head Chef", "Executive Assistants wanted": "Executive Assistant",
          "Drivers of growth in our market": None}
# a line break separates: "No" belongs to the line it stands in
LINES = [("Visa sponsorship: No\nBachelor's degree required", True), ("Remote: No\r\n\r\nUniversity degree required", True), ("Bachelor's degree\nNot required to travel", True),
         ("Education: Bachelor's degree\nNot essential: driving licence", True), ("Bachelor's degree required; master's not required", True), ("Master of\nBusiness Administration", True),
         ("Skills\nMCA\nTyping", True), ("Travel: yes\nNo degree needed\nDriving licence", False), ("Mental Capacity Act\nTraining in MCA.", False),
         ("Training\n- Safeguarding\n- DoLS\n- MCA\n- First aid", False), ("CERTIFICATES\r\nManual Handling 2022\r\nMCA 2022", False), ("Support Worker\nTraining: MCA, 2023", False),
         ("First aid certificate\nMCA, Eastwall University, 2014", True), ("First aid certificate\nBCA, 2011", True), ("Degree or diploma not required", False)]
ASKS = "A bachelor's degree is needed."


def rules():
    """what goes wrong in the lists above"""
    out = []
    for want, texts in ((True, split(DEGREES)), (False, split(NO_DEGREE))):
        for t in texts:
            if bool(A.degree_ok(t, ASKS)[0]) != want:
                out.append(f"resume: {t!r} {'is' if want else 'is not'} a degree")
            if bool(A.degree_ok("", t)[0]) == want:
                out.append(f"posting: {t!r} {'asks' if want else 'does not ask'} for a degree")
    out += [f"{t!r} {'names' if want else 'does not name'} a degree" for t, want in LINES if A.names_degree(t) != want]
    if not A.score("Diploma in Childcare", ASKS)["degree"]["ok"] or A.score("High school diploma", ASKS)["degree"]["ok"] or not A.score("", "Diploma or certificate")["degree"]["ok"]:
        out.append("a diploma counts on the resume (not one of a high school), and a posting that asks for it asks for no degree")
    for jd, want in TITLES.items():
        got = A.job_title(jd)
        if got != want:
            out.append(f"title of {jd!r}: {got}, not {want}")
    if A.score("I hold a driver licence", "Driver wanted")["title"]["in_cv"] or not A.score("Truck and van driver", "Driver wanted")["title"]["in_cv"]:
        out.append("the title Driver in the resume: a licence is not enough")
    return out


def split(texts):
    return [t.strip() for line in texts.split("\n") for t in line.split(";")]


def made_up():
    """{resume: [score for each posting]}"""
    text = lambda folder, name: A.read(os.path.join(ROOT, *folder.split("/"), name))
    return {cv: [A.score(text(f, cv + ".md"), text(g, f"jd_{jd}.txt"))["overall"] for jd, g in JD.items()] for cv, f in CV.items()}




def main():
    fails, now = [], made_up()
    if "--now" in sys.argv:
        for cv, l in now.items():
            print(f'    "{cv}": {l},')
        return 0
    for cv, l in now.items():
        for jd, got, want in zip(JD, l, WANT[cv]):
            print(f"  {cv:22} x {jd:18} {got:3}  {'ok' if got == want else f'FAIL, was {want}'}")
            if got != want:
                fails.append(f"{cv} x {jd}: {got}, was {want}")
    wrong = rules()
    print(f"  degrees and titles: {'ok' if not wrong else 'FAIL ' + '; '.join(wrong)}")
    fails += wrong
    print("\nPASS" if not fails else "\nFAIL: " + "; ".join(fails))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
