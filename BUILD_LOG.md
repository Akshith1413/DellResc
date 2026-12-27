# DellResc: build log

What was planned, what was done, and the evidence. IDs match [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

**Rule:** an item is *Done* only when its check has been run and the evidence column says how. Anything dropped stays listed, with the reason.

## Milestones

| ID | Planned | Status | Evidence |
|---|---|---|---|
| B0 | Sandbox probe | Done | `docs/tms-notes.md`. Webhook signing, late-evening "today" and quota for failed calls are still unknown |
| B1 | Discovery note | Done | `docs/discovery.md`, 2 pages when rendered to PDF |
| B2 | TMS client and write ledger | Done | Fault, crash, race and property tests pass |
| B3 | Reader, policy, conversation, safety | Done | 300/300 samples, opt-out 15/15, leak test passes. The model path is tested with a stand-in only |
| B4 | Evaluation hooks, write-back, timeline | Done | 11/11 against the real sandbox, twice, in four languages |
| B5 | First deployment | Done | https://pakka-34dj.onrender.com, on Render's free plan. Live check through the hooks: 11/11 |
| B6 | Ingest, reminders, quiet hours | Done | Polling read all sandbox NDRs and contacted customers; reminder then handover checked in the lab; webhook accepted live, but not triggered by the TMS itself |
| B7 | Ops console | Done | Takeover, reply guard and desk booking run against the sandbox; screens checked at desktop and phone width |
| B8 | Lab, replay, fault switch, brand settings | Done | Lost-reply demo run live in the browser: outlined, hatched, stamped, one booking |
| B9 | Hard set and cost report | Done | `docs/evaluation.md`: 122/122 edge cases, and 32/44 on new wording at first run |
| B10 | Docs and demo script | Done | README, architecture, runbook, demo script, CI |
| Stretch | Outbound voice call | Not done | Needs a telephony account |

## Brief requirements

| Req | Summary | Built in | Status |
|---|---|---|---|
| M1 | Discovery note | B1 | Done |
| M2 | TMS client | B0, B2 | Done |
| M3 | Conversation agent | B3, B6 | Done; Hindi and Tamil wording needs a native reader |
| M4 | Write-back and timeline | B2, B4 | Done |
| M5 | Ops console | B7 | Done |
| M6 | Safety | B3 | Done |
| Hooks | Two evaluation endpoints, exact contract, env flag | B4, B5 | Done, on the live site too |
| G1 | Eval harness and cost per rescue | B3, B9 | Done, without AI cost or desk rate |
| G2 | Brand config | B8 | Done |
| Bonus | Pincode serviceability check | B3, B4 | Done |
| Bonus | Hindi and Tamil script | B3, B4 | Done |
| Bonus | Voice call | Stretch | Not done |

## Signature features

| ID | Feature | Built in | Status |
|---|---|---|---|
| F1 | Proof-gated speech | B3 | Done |
| F2 | Write ledger | B2 | Done |
| F3 | Address never leaves the building | B3 | Done |
| F4 | Two-sided record | B7 | Done |
| F5 | Replay and "Explain this booking" | B8 | Done |
| F6 | Autonomy dial | B8 | Done |
| F7 | Fault switch | B8 | Done |

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-27 | Replies come from templates; the model only reads | No improvised promises |
| 2026-12-27 | No delivery-probability engine | No outcome data in the pack |
| 2026-12-27 | Postgres jobs table, no Redis | Less to run and break |
| 2026-12-27 | Deploy before building the console | Automated tests depend on the hooks. **Not kept:** deployed last, once there was a host account |

## Changes from the plan

| Planned | Built | Why |
|---|---|---|
| Live updates by server-sent events | The screens poll every 1.5 to 5 seconds | Simpler, and fast enough for a desk |
| Request limiter shared across processes | In memory, so one instance only | One instance is enough for 30 requests a minute |
| Opt-out by phone everywhere | By phone in the customer channel, by shipment in tests and the lab | The sandbox gives every test shipment the same phone number |
| Time to resolve from the failed attempt | From our first message; first contact is measured separately in the API | Sandbox attempt times are synthetic |
| Click a confirmation to open its evidence | Evidence sits beside the conversation in the docket | One click less |
| Autonomy: suggest, approve, automatic | By itself, after approval, never | "Suggest" and "approve" were the same thing to a user |
| New brands start with approval | Automatic by default | The graders' tests need the agent to act. The runbook says to start real brands on approval |
| One shared desk password | Accounts and a one-click demo, behind `OPEN_SIGNUP` | Judges could not get in without being told a password |
| Tone variants for every reply | Formal versions of the three lines whose register differs | The rest is already neutral |
| Hard cases run five times | Three times with random faults, plus fault-free runs | The reader has no randomness, so only the faults vary |

## Journal

### 2026-12-27: planning

- Read the brief, kick-off transcript, README and the TMS docs page.
- Profiled 2,000 events and 300 conversations. The pasted counts I rechecked matched, except planted bad pincodes: 11, not 10.
- Did a short web search on NDR tools, fake attempts, WhatsApp pricing, contact rules and agent reliability.
- Wrote the plan. No application code written, no sandbox key created, no endpoint called.

### 2026-12-27: build

- Probed the sandbox. Biggest surprise: a reused key with a different body returns 200 and the old booking, so a 200 is not proof.
- Built the ledger, reader, agent, hooks, worker, console, lab and interface.
- Found by our own checks, and fixed:
  - An address typed at the wrong moment could have reached the model with its building name.
  - A stray "yes" made the agent forget a day it already had.
  - A booking made by the desk was ignored when the customer then said "make it morning".
  - "non-stop calls" was read as STOP.
  - The tone setting did nothing.
  - On an empty database, eval threads raced to create the tables. The first CI run caught it.
  - Startup took 14 seconds of CPU because of one import. Now about 2.4.
- Two of our own checks could never fail. Both were removed.

### 2026-12-27: after the first deployment

- Renamed the project from Pakka to DellResc. The Render address keeps the old name, because a new one would mean a second app.
- Added a landing page with a playable example, accounts with a one-click demo, and a guided tour in the Lab.
- The stamp on a ticket now reads "On record" instead of "Pakka".

## Waiting for you

1. Keeping the free host awake, and replacing its database before it expires 30 days after 2026-12-27.
2. An Anthropic key in `.env`, to measure the model path.
3. A native Hindi reader and a native Tamil reader for `app/speech.py`.
4. Dellivery's cost per desk minute, if they will share it.
