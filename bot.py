"""Checks career boards for new jobs and sends the matching ones to Telegram."""
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import rules

HERE = Path(__file__).parent
STATE = HERE / "state" / "seen.json"
READABLE = ("greenhouse", "lever", "ashby")
FORGET_AFTER_DAYS = 60
http = requests.Session()
http.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=24))
http.headers["User-Agent"] = "personal-job-alert-bot"


def get(url):
    for attempt in (1, 2):
        try:
            r = http.get(url, timeout=25)
            if r.status_code in (429, 500, 502, 503) and attempt == 1:
                time.sleep(3)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout):
            if attempt == 2:
                raise


def when(value):
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc)
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# Each reader turns one hiring system's answer into the same simple shape.
def greenhouse(board):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")["jobs"]:
        yield dict(id=str(j["id"]), title=j["title"], locations=[(j.get("location") or {}).get("name") or ""],
                   posted=when(j.get("first_published")), url=j["absolute_url"], text=None)


def greenhouse_details(board, job):
    """Greenhouse's list has no description, so fetch it for new jobs only."""
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job['id']}")
    job["text"] = rules.clean(d.get("content"))
    if rules.place(job["locations"]) == "unclear":      # location can be just "Hybrid"
        job["locations"] += [o.get("location") or o.get("name") or "" for o in d.get("offices") or []]


def lever(board):
    for j in get(f"https://api.lever.co/v0/postings/{board}?mode=json"):
        c = j.get("categories") or {}
        text = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""] +
                        [f"{x.get('text', '')} . {x.get('content', '')}" for x in j.get("lists") or []])
        locs = list(c.get("allLocations") or [c.get("location") or ""])
        if j.get("country"):
            locs = [f"{x}, {'United States' if j['country'] == 'US' else j['country']}" if len(locs) == 1 else x for x in locs]
            if j["country"] != "US" and len(locs) == 1 and rules.place(locs) == "unclear":
                locs = [locs[0] + " (Europe/other country)"]
        yield dict(id=j["id"], title=j["text"], locations=locs, posted=when(j.get("createdAt")), url=j["hostedUrl"],
                   text=rules.clean(text), kind=c.get("commitment"))


def ashby(board):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]:
        if j.get("isListed") is False:
            continue
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        first = j.get("location") or ""
        if country and country.lower() not in first.lower():
            first = f"{first}, {country}"
        yield dict(id=j["id"], title=j["title"], posted=when(j.get("publishedAt")), url=j["jobUrl"], kind=j.get("employmentType"),
                   locations=[first] + [s.get("location") or "" for s in j.get("secondaryLocations") or []],
                   text=rules.clean(j.get("descriptionPlain")))


READERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


def check_board(row, seen):
    """Return (all job ids on the board, new jobs worth sending, ids to retry next time)."""
    jobs = list(READERS[row["system"]](row["board"]))
    ids = [j["id"] for j in jobs]
    if seen is None:                    # first time: remember everything quietly
        return ids, [], []
    send, retry = [], []
    for j in jobs:
        if j["id"] in seen:
            continue
        j["company"] = row["company"]
        try:
            if j["text"] is None:
                if rules.place(j["locations"]) == "foreign":
                    continue
                greenhouse_details(row["board"], j)
            result = rules.judge(j)
        except (requests.RequestException, ValueError):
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


def main():
    hour = datetime.now(ZoneInfo("America/New_York")).hour
    if 1 <= hour < 8 and "--now" not in sys.argv:
        print("Quiet hours (1-8 am Boston). New jobs go out in the first run after 8.")
        return
    with open(HERE / "companies.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["system"] in READABLE]
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    first_run, today = not state, datetime.now(timezone.utc).toordinal()
    found, failed = [], []

    def work(row):
        key = f"{row['system']}:{row['board']}"
        try:
            return key, row, check_board(row, state.get(key)), None
        except Exception as err:                        # one broken board must not stop the rest
            return key, row, None, type(err).__name__ + " " + str(getattr(getattr(err, "response", None), "status_code", ""))

    with ThreadPoolExecutor(20) as pool:
        for key, row, result, err in pool.map(work, rows):
            if err:
                failed.append(f"{key} ({err.strip()})")
                continue
            ids, send, retry = result
            old = {i: d for i, d in state.get(key, {}).items() if today - d < FORGET_AFTER_DAYS}
            state[key] = old | {i: today for i in ids if i not in retry}
            found += [(key, j) for j in send]

    found.sort(key=lambda x: -x[1]["rank"])
    sent = 0
    try:
        for n, (key, job) in enumerate(found):
            if telegram(rules.message(job)):
                sent += 1
            else:
                state[key].pop(job["id"], None)         # not delivered: try again next run
        if first_run and len(failed) < len(rows):
            total = sum(len(v) for v in state.values())
            telegram(f"Bot is live. Watching {len(state)} career boards and {total:,} open jobs. "
                     f"{len(failed)} boards could not be read. From now on you only get new jobs.")
    finally:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(state, separators=(",", ":")))
    print(f"Boards read: {len(rows) - len(failed)}/{len(rows)} | new matches: {len(found)} | sent: {sent}")
    if failed:
        print("Could not read:", "; ".join(failed[:200]))
    if len(failed) == len(rows) or sent < len(found):
        sys.exit(1)                                     # shows as a red run on GitHub


if __name__ == "__main__":
    main()
