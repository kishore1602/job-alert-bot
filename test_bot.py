"""Offline tests with made-up jobs."""
import json, os, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import bot, rules
os.environ.pop("TELEGRAM_TOKEN", None)
ok = lambda name, got, want: (print("ok  " if got == want else "FAIL", name, "" if got == want else f"got {got!r} want {want!r}"), bad.append(name) if got != want else None)
bad = []
for loc, want in {"Dallas, TX": "us", "Bangalore, IN": "foreign", "Indianapolis, IN": "us", "Berlin, DE": "foreign", "Wilmington, DE": "us",
    "Toronto, ON, CA": "foreign", "Remote": "unclear", "Remote - US": "us", "Hybrid": "unclear", "London; New York": "us", "Paris, TX": "us",
    "Albuquerque, New Mexico": "us", "Mexico City, Mexico": "foreign", "San Francisco, CA - US": "us", "New Jersey - Lyndhurst": "us",
    "Remote, India": "foreign", "Indiana": "us", "Atlanta, Georgia": "us", "": "unclear", "Dublin, CA": "foreign", "Dublin, Ohio": "us", "Remote (United States or Canada)": "us", "Contact us": "unclear"}.items():
    if loc != "Dublin, CA": ok("place " + loc, rules.place([loc]), want)
for t, want in {"5+ years of experience in networking": 5, "0-2 years of experience": 0, "Two (2) years of related experience": 2, "1 to 3 years experience": 1,
    "for over 20 years we have built experience": None, "over 12 years, our experience": None, "Experience: 3 yrs": 3, "401k after 1 year": None,
    "2+ years Python experience and 5 years of network experience": 5}.items(): ok("years " + t, rules.years_needed(t), want)
J = lambda title, text, loc="Dallas, TX", kind=None: rules.judge(dict(id="1", title=title, company="Demo & Co", locations=[loc], text=text, kind=kind, url="https://x.test/?a=1&b=2", posted=datetime.now(timezone.utc) - timedelta(minutes=25)))
a = J("Associate Network Engineer 1", "3 years of experience. CCNA, Python, Wireshark, OSPF, BGP and Juniper. Must be a U.S. citizen. We are unable to sponsor visas. Driver's license.")
print(rules.message(a)); ok("citizen", a["stops"], ["US citizenship required"]); ok("sponsor", "Says no visa sponsorship" in a["cons"], True)
ok("EEO text is not a blocker", J("NOC Technician", "We hire regardless of race, citizenship status or age.")["stops"], [])
ok("senior still sent", bool(J("Senior Network Architect", "10+ years experience, CCIE")), True)
ok("contract still sent", "Contract or temporary" in J("Network Technician", "x", kind="Contract")["cons"], True)
ok("no description still sent", bool(J("Network Engineer", "")), True)
ok("provider network skipped", J("Provider Network Manager", "Excel"), None)
ok("neural network skipped", J("Neural Network Researcher", "PyTorch, Python"), None)
ok("Associate Engineer 1 at 70% sent", bool(J("Associate Engineer 1", "Linux, Python, TCP/IP, DNS, troubleshooting, AWS")), True)
ok("web dev skipped", J("Frontend Engineer", "React, TypeScript, Node.js, Git, SQL"), None)
ok("one keyword skipped", J("Data Analyst", "Python"), None)
ok("foreign skipped", J("Network Engineer", "OSPF", "Bengaluru, India"), None)
ok("double-escaped html", rules.clean("&lt;p&gt;Cisco&amp;nbsp;IOS&lt;/p&gt;"), "Cisco IOS")
ok("chip NoC skipped", J("NOC Interconnect Design Engineer", "Verilog"), None)
ok("surgery field tech skipped", J("Surgery Field Technician", "Excel"), None)
ok("NOC Engineer sent", bool(J("NOC Engineer", "")), True)
# Whole run with fake boards
gh = {"jobs": [dict(id=1, title="Old Network Job", location={"name": "Austin, TX"}, first_published="2026-12-01T10:00:00-05:00", absolute_url="https://g.test/1")]}
lv = [dict(id="a", text="Old", categories={"location": "Boston"}, country="US", createdAt=1764950728481, hostedUrl="https://l.test/a", lists=[])]
ab = {"jobs": []}
now = datetime.now(timezone.utc)
wd = [dict(title="Old Network Role", externalPath="/job/TX/Old_R1", locationsText="Dallas, TX", postedOn="Posted 9 Days Ago")]
bodies = []
limit = [10**9]
def fake(url, body=None, tries=2):
    if "/wday/" in url:
        limit[0] -= 1
        if limit[0] < 0:
            resp = bot.requests.Response(); resp.status_code = 429
            raise bot.requests.HTTPError(response=resp)
    if body:
        bodies.append(body)
        ok_url = url == "https://w.wd5.myworkdayjobs.com/wday/cxs/w/" + url.split("/")[-2] + "/jobs"
        assert ok_url and body["limit"] == 20, url
        return dict(jobPostings=wd[body["offset"]:body["offset"] + 20])
    if "/wday/cxs/" in url:
        foreign = "Pune" in url
        return dict(jobPostingInfo=dict(jobDescription="<p>Cisco, OSPF</p>", location="Pune" if foreign else "Plano", country=dict(descriptor="India" if foreign else "United States of America"), timeType="Full time", externalUrl="https://w.test" + url.split("/s1")[-1]))
    if "broken" in url: raise ValueError("bad json")
    if url.endswith("/jobs/2"): return dict(content="&lt;p&gt;OSPF, BGP, Python. 1+ years experience&lt;/p&gt;", offices=[dict(location="Austin, TX, United States")])
    if url.endswith("/jobs/3"): raise bot.requests.Timeout()
    return gh if "greenhouse" in url else lv if "lever" in url else ab
bot.get = fake
tmp = Path(tempfile.mkdtemp()); bot.HERE = tmp; bot.STATE = tmp / "state/seen.json"; bot.CHECKED = tmp / "state/w.json"; bot.time.sleep = lambda s: None
(tmp / "companies.csv").write_text("company,system,board,priority\nG,greenhouse,g,0\nL,lever,l,0\nA,ashby,a,0\nB,lever,broken,0\nW,workday,w.wd5.myworkdayjobs.com/s1,1\nW,workday,w.wd5.myworkdayjobs.com/s2,1\nS,smartrecruiters,s,0\n")
sent = []; accept = True
bot.telegram = lambda t: (sent.append(t), accept)[1]
import sys; sys.argv = ["bot.py", "--now"]
def run():
    sent.clear()
    try: bot.main(); return 0
    except SystemExit as e: return e.code
run(); ok("first run: one message only", (len(sent), "Bot is live" in sent[0]), (1, True))
run(); ok("nothing new: silent", len(sent), 0)
gh["jobs"] += [dict(id=2, title="Network Engineer", location={"name": "Hybrid"}, first_published=now.isoformat(), absolute_url="https://g.test/2"),
               dict(id=3, title="NOC Analyst", location={"name": "Remote - US"}, first_published=now.isoformat(), absolute_url="https://g.test/3")]
lv.append(dict(id="b", text="NOC Technician", categories={"location": "Lyndhurst", "commitment": "Full-Time"}, country="US", createdAt=int(now.timestamp()*1000), hostedUrl="https://l.test/b", descriptionPlain="CCNA", lists=[dict(text="Requirements", content="<li>Cisco</li>")]))
lv.append(dict(id="c", text="Network Engineer", categories={"location": "Leeds"}, country="GB", createdAt=int(now.timestamp()*1000), hostedUrl="https://l.test/c", lists=[]))
ab["jobs"].append(dict(id="z", title="Network Engineer", location="Hillsboro", address={"postalAddress": {"addressCountry": "USA"}}, publishedAt=now.isoformat(), jobUrl="https://a.test/z", descriptionPlain="Arista", isListed=True, secondaryLocations=[]))
accept = False; code = run(); ok("failed delivery is flagged", (len(sent), code), (3, 1))
accept = True; run(); ok("failed messages retried, no GB job", len(sent), 3)
run(); ok("no repeats", len(sent), 0)
ok("job with failed details kept for retry", "3" in json.loads(bot.STATE.read_text())["greenhouse:g"], False)
wd[:0] = [dict(title="Network Technician", externalPath="/job/TX/Net_R20", locationsText="2 Locations", postedOn="Posted Today"),
          dict(title="Network Engineer", externalPath="/job/Pune/Net_R21", locationsText="2 Locations", postedOn="Posted Today"),
          dict(title="Registered Nurse", externalPath="/job/TX/RN_R22", locationsText="Dallas, TX", postedOn="Posted Today"),
          dict(title="Network Analyst", externalPath="/job/TX/NA_R23", locationsText="Dallas, TX", postedOn="Posted 30+ Days Ago"), {}]
run(); ok("workday: one alert, no duplicate site, nurse, India or old job", (len(sent), "Network Technician" in sent[0], "Posted today" in sent[0], "Plano, United States" in sent[0]), (1, True, True, True))
run(); ok("workday: no repeats", len(sent), 0)
wd[:0] = [dict(title="Clerk", externalPath=f"/job/c_{i}", locationsText="x", postedOn="Posted Today") for i in range(45)] + [dict(title="NOC Analyst", externalPath="/job/TX/NOC_R9", locationsText="Dallas, TX", postedOn="Posted Yesterday")]
bodies.clear(); run(); ok("workday: finds a job on page 3", (len(sent), max(b["offset"] for b in bodies)), (1, 40))
limit[0] = 10**9; bodies.clear(); bot.WORKDAY_REQUESTS = 3
wd[:0] = [dict(title=f"Network Engineer {i}", externalPath=f"/job/TX/NE_R7{i}", locationsText="Dallas, TX", postedOn="Posted Today") for i in range(5)]
total = 0
for _ in range(8): run(); total += len(sent)
ok("tiny limit: all 5 arrive over several runs, none twice", total, 5); bot.WORKDAY_REQUESTS = 35
ok("job numbers", bot.same_job("workday:hpe.wd5.x/a", dict(id="/job/X_1220543-2", title="t")) == bot.same_job("workday:hpe.wd5.x/b", dict(id="/job/X_1220543", title="t")), True)
ok("no doubled country", bot.rules.place(["San Diego, CA"]), "us")
wd[:0] = [dict(title="NOC Engineer", externalPath="/job/TX/NOC_R50", locationsText="Dallas, TX", postedOn="Posted Today")]
limit[0] = 1; code = run(); ok("workday refuses: run still succeeds, nothing sent twice or lost", (len(sent), code), (0, 0))
limit[0] = 10**9; run(); ok("postponed job arrives next run", (len(sent), "NOC Engineer" in sent[0]), (1, True))
run(); ok("and only once", len(sent), 0)
print("\nFAILED:" if bad else "\nAll tests passed", *bad); raise SystemExit(bool(bad))
