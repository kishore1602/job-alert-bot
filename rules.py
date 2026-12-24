"""Reads one job post and works out match score, good points, watch-outs and blockers."""
import html
import re
from datetime import datetime, timezone

from skills import (MATCH_PERCENT, MIN_SKILLS_FOUND, MY_SKILLS, NETWORK_TITLE, NOT_IT_NETWORK, OTHER_SKILLS)

I = re.I
MINE = {n: re.compile(p, I) for n, p in MY_SKILLS.items()}
OTHER = {n: re.compile(p, I) for n, p in OTHER_SKILLS.items()}

STATES = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|"
          "Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|"
          "Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|"
          "Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|"
          "West Virginia|Wisconsin|Wyoming|District of Columbia")
CODES = ("AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|"
         "PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC")
US = re.compile(r"\bunited states\b|\bu\.s\.a?\b|\b(?-i:USA?)\b|\b(?:%s)\b" % STATES, I)
US_CODE = re.compile(r"(?:,|-|\()\s*(?:%s)\b" % CODES)
US_CITY = re.compile(r"san francisco|bay area|los angeles|seattle|boston|chicago|austin|dallas|houston|denver|atlanta|"
                     r"miami|philadelphia|phoenix|san jose|san diego|palo alto|mountain view|\bnyc\b", I)
COUNTRY = re.compile(r"\b(?:canada|india|united kingdom|uk|england|scotland|ireland|germany|france|spain|portugal|italy|"
                     r"netherlands|belgium|poland|romania|czech\w*|hungary|austria|switzerland|sweden|norway|denmark|finland|"
                     r"greece|turkey|israel|uae|united arab emirates|saudi arabia|egypt|nigeria|kenya|south africa|china|"
                     r"hong kong|taiwan|japan|korea|singapore|malaysia|thailand|vietnam|indonesia|philippines|australia|"
                     r"new zealand|brazil|argentina|chile|colombia|costa rica|(?<!new )mexico|serbia|ukraine|bulgaria|"
                     r"croatia|estonia|lithuania|latvia|pakistan|emea|apac|latam|europe)\b", I)
CITY = re.compile(r"\b(?:london|toronto|vancouver|montreal|ottawa|bangalore|bengaluru|hyderabad|chennai|mumbai|pune|"
                  r"new delhi|gurgaon|gurugram|noida|berlin|munich|paris|amsterdam|dublin|lisbon|madrid|barcelona|"
                  r"warsaw|krakow|tel aviv|dubai|tokyo|seoul|sydney|melbourne|shanghai|beijing|shenzhen|taipei)\b", I)
FOREIGN_CODE = re.compile(r",\s*(?:IN|DE|CA|IL)\b")


def clean(text):
    """Turn HTML (sometimes escaped twice) into plain text."""
    text = html.unescape(html.unescape(text or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def place(locations):
    """'us', 'foreign' or 'unclear'. One US location is enough for 'us'."""
    results = set()
    for loc in locations:
        for part in re.split(r"[;|/]| or ", loc or ""):
            if US.search(part) and not (COUNTRY.search(part) and not re.search(r"united states|\bUSA?\b", part)):
                results.add("us")
            elif COUNTRY.search(part):
                results.add("foreign")
            elif CITY.search(part) and (FOREIGN_CODE.search(part) or not US_CODE.search(part)):
                results.add("foreign")
            elif US_CODE.search(part) or US_CITY.search(part):
                results.add("us")
    return "us" if "us" in results else "foreign" if "foreign" in results else "unclear"


NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
YEARS = re.compile(r"\b(\d{1,2}|%s)\b(?:\s*\(\d+\))?\s*(\+)?\s*(?:(?:-|–|—|to)\s*(\d{1,2}|%s)\s*\+?\s*)?(?:years?|yrs?)\b" %
                   ("|".join(NUM), "|".join(NUM)), I)


def years_needed(text):
    """Highest 'N years' of experience in the post, using the low end of ranges. None if not mentioned."""
    found = []
    for m in YEARS.finditer(text):
        near = text[max(0, m.start() - 50):m.end() + 70]
        if not re.search(r"experience|experienced|background|working (?:with|in)|hands-on", near, I):
            continue
        if re.search(r"(?:over|for|past|last|nearly|combined)\s+(?:the\s+)?(?:past\s+|last\s+)?$", text[max(0, m.start() - 16):m.start()], I):
            continue    # "for over 20 years we have..." is about the company
        n = m[1].lower()
        n = NUM[n] if n in NUM else int(n)
        if n <= 15:
            found.append(n)
    return max(found) if found else None


def check(pattern, text):
    return re.search(pattern, text, I)


def judge(job):
    """Return None to skip the job, or a dict with everything the alert needs."""
    title, text = job["title"], job["text"]
    where = place(job["locations"])
    if where == "foreign":
        return None

    both = title + " . " + text
    mine = [n for n, p in MINE.items() if p.search(both)]
    gaps = [n for n, p in OTHER.items() if p.search(both)]
    total = len(mine) + len(gaps)
    match = round(100 * len(mine) / total) if total else None
    network = bool(check(NETWORK_TITLE, title)) and not check(NOT_IT_NETWORK, title)
    if not network and not (match is not None and match >= MATCH_PERCENT and total >= MIN_SKILLS_FOUND):
        return None

    pros, cons, stops = [], [], []
    senior = check(r"\b(?:senior|sr|staff|principal|lead|manager|director|head|architect|vp|iii|iv|v)\b", title)
    entry = check(r"\b(?:entry|junior|jr|associate|graduate|new grad|early career|trainee|apprentice|i|1|l1|tier 1)\b", title)
    years = years_needed(text)

    if entry and not senior:
        pros.append("Entry-level title")
    if years is None:
        pros.append("No years of experience found in the post") if text else None
    elif years <= 1:
        pros.append(f"Asks for only {years}+ years of experience")
    elif years <= 3:
        cons.append(f"Asks for {years}+ years (above entry level)")
    else:
        cons.append(f"Asks for {years}+ years")
    if senior:
        cons.append("Senior or lead title")
    if mine:
        pros.append("Matches: " + ", ".join(mine[:8]))
    if gaps:
        cons.append("Also asks for: " + ", ".join(gaps[:6]))
    if check(r"master'?s|\bm\.?s\.? (?:degree|in)\b", text):
        pros.append("Mentions a master's degree")

    kind = (job.get("kind") or "") + " " + title
    if check(r"\bcontract(?:or)?\b|\btemp(?:orary)?\b", kind):
        cons.append("Contract or temporary")
    if check(r"part.?time", kind):
        cons.append("Part-time")
    if check(r"\bintern(?:ship)?\b|\bco-?op\b", kind):
        cons.append("Internship")
    if check(r"driver.?s.? licen[sc]e", text):
        cons.append("Mentions a driver's license")
    if check(r"on.?call|night shift|overnight|rotating shift|24\s*[x/]\s*7", text):
        cons.append("Mentions shifts or on-call")
    if where == "unclear":
        cons.append("US location not confirmed")

    if check(r"(?:must be|require[sd]?|only|proof of|hold)\b[^.]{0,40}\b(?:u\.?s\.?|united states|american) citizen|"
             r"\b(?:u\.?s\.?|united states) citizen(?:ship|s)?\b[^.]{0,25}(?:required|only|is a must|mandatory)", text):
        stops.append("US citizenship required")
    elif check(r"\b(?:u\.?s\.?|united states) citizen", text):
        cons.append("Mentions US citizenship, check the wording")
    if check(r"security clearance|\bts/sci\b|(?:secret|active|obtain a|maintain a) clearance|public trust", text):
        stops.append("Mentions a security clearance")
    if check(r"\bitar\b|\bu\.?s\.? persons?\b|export control", text):
        cons.append("Export-control / US person rule, check who qualifies")
    if check(r"(?:not|unable to|cannot|can't|won't|no|without)\b[^.]{0,60}\bsponsor|sponsorship[^.]{0,30}\bnot\b", text):
        cons.append("Says no visa sponsorship")
    elif check(r"(?:will|do|can|offer|provide)s?\s+(?:\w+\s+){0,2}sponsor|sponsorship[^.]{0,20}available", text):
        pros.append("Mentions visa sponsorship")

    # Best first: match score, then nudged by level and blockers.
    rank = (match or 40) + 15 * network + 15 * bool(entry and not senior) - 25 * bool(senior)
    rank -= 6 * max(0, (years or 0) - 1) + 30 * len(stops)
    return dict(job, match=match, pros=pros, cons=cons, stops=stops, rank=rank)


def age(posted, now=None):
    if not posted:
        return "time not given"
    minutes = int(((now or datetime.now(timezone.utc)) - posted).total_seconds() // 60)
    if minutes < 60:
        return f"{max(minutes, 0)} min ago"
    return f"{minutes // 60} h ago" if minutes < 2880 else f"{minutes // 1440} days ago"


def message(job):
    e = lambda s: html.escape(str(s))
    lines = [f"<b>{e(job['title'])}</b>", f"{e(job['company'])} | {e('; '.join(job['locations'][:3]) or 'Location not given')[:200]}",
             f"Posted {job.get('posted_text') or age(job['posted'])} | Match: " + (f"{job['match']}%" if job["match"] is not None else "not enough detail"), ""]
    lines += ["✅ " + e(x) for x in job["pros"]] + ["⚠️ " + e(x) for x in job["cons"]] + ["🚫 " + e(x) for x in job["stops"]]
    return "\n".join(lines + ["", f'<a href="{html.escape(job["url"], quote=True)}">Open and apply</a>'])
