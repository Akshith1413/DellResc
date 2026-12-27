# Architecture

```
TMS ── webhook (a hint) ─┐
    ── polling (truth) ──┴─► shipments ─► agent ─► customer chat
                                            │  ▲
                                 reader ────┘  │ receipt
                          (rules, then model)  │
                                            ledger ─► TMS client (quota, retries)
                                            │
                                     event log ─► timeline, metrics, replay, desk
```

One process serves the API, the interface and the worker. Everything that must survive a restart is in Postgres.

## How a message becomes a booking

1. **Read** (`app/reader`). Word lists and small parsers for four languages turn text into fields: day, slot, address, cancel, stop. If they find nothing, or only half a date, a masked copy goes to Claude Haiku 5.5, which returns fields and never text. Without a key this step is skipped.
2. **Decide** (`app/agent.py`, `app/policy.py`). Ordinary code picks the next step: ask for what is missing, check Sundays and passed slots, check the pincode, read the plan back.
3. **Confirm.** Nothing is written until the customer says yes to a specific plan.
4. **Write** (`app/ledger.py`). The intent and its key are committed first, then sent. The entry moves from `pending` to `sent`, then `confirmed`, `rejected` or `unknown`.
5. **Speak** (`app/speech.py`). `commit()` takes a `Receipt`, and only the ledger can make one. `say()` refuses to produce a result message.

## Data model

```mermaid
erDiagram
    TENANT ||--o{ SHIPMENT : "sees"
    SHIPMENT ||--o{ CONVERSATION : "has"
    CONVERSATION ||--o{ MESSAGE : "contains"
    CONVERSATION ||--o{ LEDGER_ENTRY : "asks for"
    LEDGER_ENTRY ||--o{ LEDGER_ATTEMPT : "tried by"
    LEDGER_ENTRY |o--o{ MESSAGE : "is the receipt for"
    CONVERSATION ||--o{ EVENT : "records"
    CONVERSATION ||--o{ LLM_CALL : "may use"
    BRAND_POLICY ||--o{ SHIPMENT : "sets rules for"
```

| Table | Holds | Rule worth knowing |
|---|---|---|
| `tenants` | One TMS key each | The key is encrypted; other tables use its hash |
| `shipments` | The failed delivery, and the last TMS record we saw | Key: tenant and AWB |
| `conversations` | State, language, outcome, who owns it | Channel is chat, eval, lab or replay |
| `messages` | Every line said | A result message points to its receipt. A repeated customer message is stored once |
| `ledger_entries` | Each write we intend, its key and state | One unfinished write per shipment, by unique index |
| `ledger_attempts` | Every request made for an entry | Shows how a lost reply was recovered |
| `events` | Append-only history | Feeds the timeline, metrics, replay and Explain |
| `opt_outs` | Who said STOP | Phone numbers are stored as hashes |
| `brand_policies` | Tone and what the agent may do alone | One row per brand |
| `jobs` | Reminders and unfinished work | Survives a restart |
| `llm_calls` | The exact masked text sent to the model | Shown on the desk under Privacy |

Only messages, ledger attempts and their parents use database foreign keys. The other links are by tenant, AWB or conversation id.

## When the TMS does not answer

The entry becomes `unknown`. We repeat the request with the same key, then alternate with reading the shipment, until the record matches what we asked for. If that outlasts the customer's wait (75 seconds), they hear "still waiting for our system to confirm", and the worker finishes the job. A unique index allows one unfinished write per shipment, so two workers cannot race.

## Decisions and what they cost

| Decision | Gain | Cost |
|---|---|---|
| Templates, not generated replies | No invented promises; every reply can be reviewed | Less natural |
| Rules before the model | Fast, free, private, and works when the model is down | New wording needs new rules or the model |
| Addresses never go to the model | Meets Legal's rule by design | Unusual addresses are collected one field at a time |
| STOP decided by rules only | Predictable and testable | Lists need care for each language |
| Postgres as the job queue | One thing to run | Not built for thousands of jobs a second |
| One process, with the request limiter in memory | Simple | **Run one instance.** Several would each think they had 28 requests a minute |
| Polling the console every few seconds | No connection handling | Slightly more load than server-sent events |

## Privacy

- Never sent to the model: any reply when we asked for an address, any message with address words in it, anything the rules understood in full.
- Otherwise names, phones, emails, links and house numbers are replaced first. A lowercase name we do not have on file could still get through.
- What was sent is stored word for word, and shown on the desk under **Privacy**.
- TMS keys are encrypted at rest. Logs carry ids and codes, with a filter behind them for phones and keys.
