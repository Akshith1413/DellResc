# Runbook

## Deploy

One container and one Postgres. The host must stay awake, or reminders stop. Run **one instance**.

```bash
docker build -t dellresc .
docker run -p 8000:8000 --env-file .env dellresc
```

On Render, `render.yaml` sets this up: **New > Blueprint**, pick the repo, then enter `TMS_API_KEY` and `CONSOLE_PASSWORD`.
The file uses free plans, which are for demos only: the app sleeps after 15 idle minutes, so reminders stop, and the database expires after 30 days.
For real use, change both `plan` lines as the comments in the file say.
A static host such as Vercel is not enough on its own, because it does not run the API.

| Setting | Needed | Meaning |
|---|---|---|
| `DATABASE_URL` | Yes | Postgres |
| `TMS_API_KEY` | Yes | The desk's TMS key |
| `APP_SECRET` | In public | Encrypts TMS keys and signs sign-ins. **Changing it makes stored TMS keys unreadable** |
| `CONSOLE_PASSWORD` | In public | Desk password |
| `PUBLIC_URL` | In public | Turns on the two checks above and secure cookies. Not needed on Render, which supplies its own |
| `EVAL_HOOKS` | For grading | `1` turns on the test hooks |
| `OPEN_SIGNUP` | No | `1` lets anyone register or open the demo desk. **Leave it off with real customers** |
| `ANTHROPIC_API_KEY` | No | Helps with unusual wording |
| `MAX_ACTIVE_CONVERSATIONS` | No | Default 40. `0` contacts everyone |
| `INR_PER_DESK_MINUTE` | No | Adds desk time to cost per rescue |
| `LLM_ENABLED` | No | `0` turns the model off |

`GET /healthz` checks the app and its database. Point the TMS webhook at `POST /api/webhooks/ndr`.

## When something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| Stubs stay hatched | The TMS is not answering | Nothing. The worker keeps checking, and customers were not told it is booked |
| Replies take up to a minute | The 30-a-minute limit is used up | See the count at the foot of the run board. Lower `MAX_ACTIVE_CONVERSATIONS` |
| Many "could not understand" handovers | New wording, or the model is down | Read the cases, add the wording to `app/reader/words.py` and a case to `evals/hard_cases.py` |
| Someone says a booking is wrong | | Open the case, **Explain**, then correct it with **Act on it** |
| Agent must stop now for one brand | | **Brands**, set every action to *Never* |
| Agent must stop now everywhere | | Set `RUN_WORKER=0` and restart. No new customers are contacted; open chats still answer. Reminders and unfinished writes pause too |

## Before real customers

- [ ] A native reader has approved the Hindi and Tamil templates in `app/speech.py`
- [ ] Legal has confirmed quiet hours and what counts as an opt-out
- [ ] The first brands start with every action on *After approval*
- [ ] A comparison group is kept on today's process
