# Pakka

A WhatsApp-style agent that rescues failed deliveries. It talks to the customer in English, Hinglish, Hindi or Tamil, works out a new slot, a corrected address or online payment, and writes the result to the courier's system (the TMS).

*Pakka* (पक्का) means "confirmed for real". That is the rule the system is built on: **the agent never tells a customer something is settled until the TMS has it on record.** A confirmation message can only be created from a ledger receipt. There is no code path that writes one without it.

Built for the India AI Open, Round 2, FDE Build: "Dellivery NDR Rescue".

**Live:** https://pakka-34dj.onrender.com (a free host: after 15 quiet minutes the first visit takes about a minute). The desk needs a password.

## See it work

1. Open **Lab** and start a conversation.
2. Type `kal shaam ko bhej do`. The reply asks you to confirm a day and slot, and the docket stub is *outlined*.
3. Switch on **Lose the next TMS reply**, then answer `haan`.
4. The stub turns *hatched*: the write was sent, but nothing came back. The customer has not been told anything yet.
5. The ledger repeats the write with the same key, gets proof, and the stub is *stamped*. There is one booking in the TMS, and only now does the customer hear "book hai".

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Node 22 or later. A local Postgres is included.

```bash
uv sync
uv run python -m scripts.new_key          # creates a TMS sandbox tenant and saves its key in .env
npm --prefix web ci && npm --prefix web run build
uv run python -m scripts.dev              # http://127.0.0.1:8000
```

An `ANTHROPIC_API_KEY` in `.env` is optional. Without it, messages the built-in reader cannot understand get a clarifying question, then a person.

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

## Read more

| Document | About |
|---|---|
| [Discovery](docs/discovery.md) | Users, today's process, metrics, scope, risks |
| [Architecture](docs/architecture.md) | How a message becomes a booking, and why it is built this way |
| [TMS notes](docs/tms-notes.md) | How the sandbox really behaves, including what the docs do not say |
| [Evaluation](docs/evaluation.md) | Accuracy, faults, cost, limits |
| [Runbook](docs/runbook.md) | Deploying, settings, what to do when something breaks |
| [Demo script](docs/demo.md) | A five-minute walkthrough and the role-play |
| [Plan](IMPLEMENTATION_PLAN.md) and [build log](BUILD_LOG.md) | What was planned, and what was done |
