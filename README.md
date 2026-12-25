# Job alert bot

Checks company career boards (Greenhouse, Lever, Ashby, Workday) about every 30 minutes and sends new networking jobs to Telegram, with a skill match and pros and cons.

- `companies.csv`: boards to check. Add a line to add a company. Workday limits automated requests, so only rows with priority 1 are read, in turns. SmartRecruiters rows are skipped because that site does not allow automated reading.
- `skills.py`: skills, job titles and the match threshold.
- `rules.py`: how a job post is read and labeled.
- `bot.py`: downloads boards, finds new jobs, sends alerts.
- `test_bot.py`: run with `python test_bot.py`.

The Telegram token and chat ID live in GitHub Secrets (`TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`), never in the code.
GitHub pauses scheduled workflows in a public repository after 60 days without activity; any commit prevents that.
