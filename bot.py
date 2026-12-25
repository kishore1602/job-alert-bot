"""Checks career boards for new jobs and sends the matching ones to Telegram."""
import csv
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import rules
from skills import WORKDAY_TITLE

HERE = Path(__file__).parent
STATE = HERE / "state" / "seen.json"
READABLE = ("greenhouse", "lever", "ashby", "workday")
THREADS = 10
CHECKED = STATE.with_name("workday_checked.json")   # when each Workday site was last read
WORKDAY_REQUESTS = 35           # Workday refuses after about 40, so stop before that; the rest go first next run
FORGET_AFTER_DAYS = 60
SENT = "already sent"           # one extra entry in the state file, next to the boards
http = requests.Session()
http.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=THREADS))
http.headers["User-Agent"] = "personal-job-alert-bot"


def get(url, body=None, tries=2):
    """Download JSON. Workday's search needs a body (POST); the others are plain GETs."""
    for attempt in range(1, tries + 1):
        try:
            r = http.post(url, json=body, timeout=25) if body else http.get(url, timeout=25)
            if r.status_code in (429, 500, 502, 503) and attempt < tries:
                time.sleep(3)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout):
            if attempt == tries:
                raise


class SlowDown(Exception):
    """Workday keeps saying 'too many requests', so stop asking until the next run."""


class WorkdayQueue:
    """All Workday sites share one limit, so ask one question at a time and slow down when told to."""

    def __init__(self):
        self.gap, self.refused, self.asked = 2, 0, 0

    def get(self, url, body=None):
        while True:
            if self.refused >= 2:
                raise SlowDown("Workday asked us to slow down")
            if self.asked >= WORKDAY_REQUESTS:
                raise SlowDown("reached our own limit")
            time.sleep(self.gap)
            self.asked += 1
            try:
                data = get(url, body, tries=1)
                self.refused = 0
                return data
            except requests.HTTPError as err:
                if err.response is None or err.response.status_code != 429:
                    raise
                self.refused += 1
                if self.refused < 2:
                    asked_wait = err.response.headers.get("Retry-After", "")
                    time.sleep(min(int(asked_wait) if asked_wait.isdigit() else 60, 120))


queue = WorkdayQueue()


def when(value):
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc)
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# Each reader turns one hiring system's answer into the same simple shape.
def greenhouse(board, seen):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")["jobs"]:
        yield dict(id=str(j["id"]), title=j["title"], locations=[(j.get("location") or {}).get("name") or ""],
                   posted=when(j.get("first_published")), url=j["absolute_url"], text=None)


def greenhouse_details(board, job):
    """Greenhouse's list has no description, so fetch it for new jobs only."""
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job['id']}")
    job["text"] = rules.clean(d.get("content"))
    if rules.place(job["locations"]) == "unclear":      # location can be just "Hybrid"
        job["locations"] += [o.get("location") or o.get("name") or "" for o in d.get("offices") or []]


def lever(board, seen):
    for j in get(f"https://api.lever.co/v0/postings/{board}?mode=json"):
        c = j.get("categories") or {}
        text = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""] +
                        [f"{x.get('text', '')} . {x.get('content', '')}" for x in j.get("lists") or []])
        locs = list(c.get("allLocations") or [c.get("location") or ""])
        if j.get("country"):
            locs = [f"{x}, {'United States' if j['country'] == 'US' else j['country']}" if len(locs) == 1 and rules.place([x]) != "us" else x for x in locs]
            if j["country"] != "US" and len(locs) == 1 and rules.place(locs) == "unclear":
                locs = [locs[0] + " (Europe/other country)"]
        yield dict(id=j["id"], title=j["text"], locations=locs, posted=when(j.get("createdAt")), url=j["hostedUrl"],
                   text=rules.clean(text), kind=c.get("commitment"))


def ashby(board, seen):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]:
        if j.get("isListed") is False:
            continue
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        first = j.get("location") or ""
        if country and country.lower() not in first.lower() and rules.place([first]) != "us":
            first = f"{first}, {country}"
        yield dict(id=j["id"], title=j["title"], posted=when(j.get("publishedAt")), url=j["jobUrl"], kind=j.get("employmentType"),
                   locations=[first] + [s.get("location") or "" for s in j.get("secondaryLocations") or []],
                   text=rules.clean(j.get("descriptionPlain")))


def days_old(text):
    """Workday gives 'Posted Today', 'Posted Yesterday' or 'Posted 5 Days Ago', not a time."""
    text = (text or "").lower()
    if "today" in text:
        return 0
    if "yesterday" in text:
        return 1
    m = re.search(r"(\d+)\+? day", text)
    return int(m[1]) if m else None


def workday_urls(board):
    """'cisco.wd5.myworkdayjobs.com/cisco_careers' -> (career page, data feed)"""
    host, site = board.split("/", 1)
    return f"https://{host}/{site}", f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}"


def workday(board, seen):
    """Read the newest jobs, turning the page only while it still shows new ones."""
    page_url, feed = workday_urls(board)
    done = set()
    for page in range(5):
        found = queue.get(feed + "/jobs", dict(appliedFacets={}, limit=20, offset=20 * page, searchText="")).get("jobPostings") or []
        fresh = False
        for p in found:
            path, title = p.get("externalPath"), p.get("title")
            if not (path and title) or path in done:
                continue
            done.add(path)
            old = days_old(p.get("postedOn"))
            fresh |= path not in (seen or {}) and (old is None or old <= 1)
            yield dict(id=path, title=title, locations=[p.get("locationsText") or ""], posted=None, url=page_url + path, text=None,
                       posted_text={0: "today", 1: "yesterday"}.get(old, p.get("postedOn") or "time not given"),
                       skip=(old or 0) > 3 or not re.search(WORKDAY_TITLE, title, re.I))
        if len(found) < 20 or not fresh or seen is None:
            break


def workday_details(board, job):
    d = queue.get(workday_urls(board)[1] + job["id"])["jobPostingInfo"]
    country = (d.get("country") or {}).get("descriptor") or ""
    first = d.get("location") or job["locations"][0]
    if country and country.lower() not in first.lower():
        first = f"{first}, {country}"
    job.update(text=rules.clean(d.get("jobDescription")), kind=d.get("timeType"), url=d.get("externalUrl") or job["url"],
               locations=[first] + [x for x in d.get("additionalLocations") or [] if isinstance(x, str)])


READERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workday": workday}
DETAILS = {"greenhouse": greenhouse_details, "workday": workday_details}


def same_job(key, job):
    """Large companies list one job on several Workday sites. Same company + job number = same job."""
    if key.startswith("workday:"):
        return key.split(":")[1].split(".")[0], re.sub(r"-\d{1,2}$", "", job["id"].rsplit("_", 1)[-1]), job["title"]
    return key, job["id"]


def check_board(row, seen):
    """Return (all job ids on the board, new jobs worth sending, ids to retry next time)."""
    jobs = list(READERS[row["system"]](row["board"], seen))
    ids = [j["id"] for j in jobs]
    if seen is None:                    # first time: remember everything quietly
        return ids, [], []
    send, retry = [], []
    for j in jobs:
        if j["id"] in seen or j.get("skip"):
            continue
        j["company"] = row["company"]
        try:
            if j["text"] is None:
                if rules.place(j["locations"]) == "foreign":
                    continue
                DETAILS[row["system"]](row["board"], j)
            result = rules.judge(j)
        except (requests.RequestException, ValueError, KeyError, SlowDown):
            retry.append(j["id"])
            continue
        if result:
            send.append(result)
    return ids, send, retry


def telegram(text):
    """True only when Telegram confirms the message."""
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("--- (no Telegram keys, printing instead)\n" + text)
        return True
    for _ in range(3):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                              json=dict(chat_id=chat, text=text[:4000], parse_mode="HTML", disable_web_page_preview=True))
        except requests.RequestException:
            print("Telegram: connection problem")      # never print the error: it contains the token
            time.sleep(3)
            continue
        if r.ok:
            time.sleep(1.1)                             # Telegram's limit is about one message a second
            return True
        print("Telegram said:", r.status_code, r.json().get("description") if "json" in r.headers.get("content-type", "") else "")
        if r.status_code != 429:
            return False
        time.sleep(r.json().get("parameters", {}).get("retry_after", 5))
    return False


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def save(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")))


def key_of(row):
    return f"{row['system']}:{row['board']}"


def try_board(row, state):
    """Return (row, result, error). One broken board must not stop the rest."""
    try:
        return row, check_board(row, state.get(key_of(row))), None
    except SlowDown:
        raise
    except Exception as err:
        code = getattr(getattr(err, "response", None), "status_code", "")
        return row, None, f"{type(err).__name__} {code}".strip()


def workday_results(rows, state, checked):
    """Sites that have waited longest go first, so they all take turns."""
    rows = sorted(rows, key=lambda r: checked.get(r["board"], 0))
    for n, row in enumerate(rows):
        try:
            result = try_board(row, state)
        except SlowDown as why:
            print(f"Workday: stopped after {n} of {len(rows)} sites ({why}). The rest go first next run.")
            return
        checked[row["board"]] = int(time.time())
        yield result


def handle(results, state, failed):
    """Remember every job, send the matches best first. Returns (matches, sent, boards added)."""
    today, found, added = datetime.now(timezone.utc).toordinal(), [], 0
    for row, result, err in results:
        key = key_of(row)
        if err:
            failed.append(f"{key} ({err})")
            continue
        ids, send, retry = result
        added += key not in state
        old = {i: d for i, d in state.get(key, {}).items() if today - d < FORGET_AFTER_DAYS}
        state[key] = old | {i: today for i in ids if i not in retry}
        found += [(key, j) for j in send]
    found.sort(key=lambda x: -x[1]["rank"])
    found = list({same_job(k, j): (k, j) for k, j in reversed(found)}.values())[::-1]
    # The same job can sit on two sites read in different runs, so keep a list of what was already sent.
    log = state.setdefault(SENT, {})
    label = lambda k, j: "|".join(same_job(k, j))
    found, sent = [x for x in found if label(*x) not in log], 0
    for key, job in found:
        if telegram(rules.message(job)):
            sent += 1
            log[label(key, job)] = today
        else:
            state[key].pop(job["id"], None)             # not delivered: try again next run
    return len(found), sent, added


def main():
    global queue
    hour = datetime.now(ZoneInfo("America/New_York")).hour
    if 1 <= hour < 8 and "--now" not in sys.argv:
        print("Quiet hours (1-8 am Boston). New jobs go out in the first run after 8.")
        return
    with open(HERE / "companies.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["system"] in READABLE]
    fast = [r for r in rows if r["system"] != "workday"]
    slow = [r for r in rows if r["system"] == "workday" and r["priority"] == "1"]
    state, checked, failed = load(STATE), load(CHECKED), []
    first_run = not state
    wanted = {key_of(r) for r in fast + slow} | {SENT}
    state = {k: v for k, v in state.items() if k in wanted}

    # 1. Quick systems: many boards at once, alerts go out straight away.
    with ThreadPoolExecutor(THREADS) as pool:
        a = handle(pool.map(lambda r: try_board(r, state), fast), state, failed)
    fast_failed = len(failed)
    save(STATE, state)

    # 2. Workday: one at a time. The fresh queue starts its own clock.
    queue = WorkdayQueue()
    b = handle(workday_results(slow, state, checked), state, failed)
    save(STATE, state)
    save(CHECKED, checked)

    matches, sent, added = (x + y for x, y in zip(a, b))
    waiting = sum(key_of(r) not in state for r in slow)
    if first_run or added >= 50 or (b[2] and not waiting):
        telegram(f"{'Bot is live. ' if first_run else ''}Added {added:,} career boards. Now watching {len(state) - 1:,}. "
                 f"{waiting:,} of {len(slow)} Workday sites still waiting for their first check.")
    print(f"Quick boards read: {len(fast) - fast_failed}/{len(fast)} | Workday requests: {queue.asked} | "
          f"Workday sites waiting: {waiting} | matches: {matches} | sent: {sent}")
    if failed:
        print("Could not read:", "; ".join(failed[:300]))
    if fast_failed == len(fast) or sent < matches:
        sys.exit(1)                                     # shows as a red run on GitHub


if __name__ == "__main__":
    main()
