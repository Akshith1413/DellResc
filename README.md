# DellResc

A WhatsApp-style agent that rescues failed deliveries. It talks to the customer in English, Hinglish, Hindi or Tamil, works out a new slot, a corrected address or online payment, and writes the result to the courier's system (the TMS).

The system is built on one rule: **the agent never tells a customer something is settled until the TMS has it on record.** A confirmation message can only be created from a ledger receipt. There is no code path that writes one without it.

Built for the India AI Open, Round 2, FDE Build: "Dellivery NDR Rescue".

**Live:** https://pakka-34dj.onrender.com (a free host: if it has been idle, the first visit takes about a minute).

**Test login:** none needed. Press **Try the live demo**, or create an account with any email. The desk runs on the TMS sandbox; no real customers are behind it.

## See it work

1. Press **Try the live demo**. The Lab opens; start a conversation. The guide on the page follows these same steps.
2. Type `kal shaam ko bhej do`. The reply asks you to confirm a day and slot, and the docket stub is *outlined*.
3. Switch on **Lose the next TMS reply**, then answer `haan`.
4. The stub turns *hatched*: the write was sent, but nothing came back. The customer has not been told anything yet.
5. The ledger repeats the write with the same key, gets proof, and the stub is *stamped*. There is one booking in the TMS, and only now does the customer hear "book hai".

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node 22 or later. A local Postgres is included.

```bash
uv sync
cp .env.example .env
uv run python -m scripts.new_key          # creates a TMS sandbox tenant and saves its key in .env
npm --prefix web ci && npm --prefix web run build
uv run python -m scripts.dev              # http://127.0.0.1:8000
```

[.env.example](.env.example) lists the settings; the [runbook](docs/runbook.md) explains each one. An `ANTHROPIC_API_KEY` in `.env` is optional. Without it, messages the built-in reader cannot understand get a clarifying question, then a person.

## Test it

```bash
uv run pytest -n 4                                   # unit, fault, crash and property tests
uv run python -m evals.run samples                   # the 300 supplied conversations
uv run python -m evals.run hard --repeat 3 --flaky   # our edge cases, with a TMS that keeps failing
uv run python -m evals.live                          # through the public hooks, against the real sandbox
```

The evals need `DATABASE_URL`: `export DATABASE_URL=$(uv run python -m scripts.local_db)`.

Results, including what failed on first contact, are in [docs/evaluation.md](docs/evaluation.md).

## Test hooks

On when `EVAL_HOOKS=1`.

| Request | Body | Response |
|---|---|---|
| `POST /api/eval/conversations` | `{"awb", "tms_api_key"}` | `{"conversation_id", "messages": [{"text"}]}` |
| `POST /api/eval/conversations/{id}/messages` | `{"text"}` | `{"messages": [{"text"}]}`, sent once TMS writes are finished |

## Feature status

| Feature | Status |
|---|---|
| Conversation in English, Hinglish, Hindi and Tamil | Working. Hindi and Tamil wording has not been checked by a native reader |
| New slot, address fix, online payment, return, STOP | Working, 11/11 on the live site against the real sandbox |
| Write ledger: no double booking when the TMS fails | Working, with fault, crash and race tests |
| Evaluation hooks | Working |
| Accounts: register, sign in, one-click demo | Working. No email verification or password reset |
| Operations desk: takeover, approval, explain, brand settings | Working |
| Reminder, then handover to a person | Working while the host is awake |
| Lab with fault switch, and replay | Working |
| Claude for wording the rules cannot read | Built and tested with a stand-in. **Never run with a real key**; off on the live site |
| TMS webhook | Accepts events. The sandbox never sent us one, so polling does the work |
| Real WhatsApp | Not built. The chat is a web page |
| Outbound voice call | Not built |

## AI usage log

This project was built with Claude Code (Anthropic).

| Part | Done by AI | Done by the author |
|---|---|---|
| Plan and design | Data analysis, research, design and the written plan | Supplied the brief, the dataset findings and idea notes; reviewed and approved the plan |
| Code, tests and docs | Written by Claude Code | Set the goals and gave feedback |
| Checking | Ran the tests, evals and browser checks | Checked the deployment |
| Deployment | Render setup file and live test | Accounts, keys, passwords and hosting |

In the running product, a model may only turn a customer's message into fields. It never writes a reply and never decides an action. Details are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Read more

| Document | About |
|---|---|
| [Discovery](docs/discovery.md) | Users, today's process, metrics, scope, risks |
| [Architecture](ARCHITECTURE.md) | How a message becomes a booking, and why it is built this way |
| [TMS notes](docs/tms-notes.md) | How the sandbox really behaves, including what the docs do not say |
| [Evaluation](docs/evaluation.md) | Accuracy, faults, cost, limits |
| [Runbook](docs/runbook.md) | Deploying, settings, what to do when something breaks |
| [Demo script](docs/demo.md) | A five-minute walkthrough and the role-play |
| [Plan](IMPLEMENTATION_PLAN.md) and [build log](BUILD_LOG.md) | What was planned, and what was done |
