# Pakka: implementation plan

> **Status:** this is the plan as approved. What was built, what changed and why is in [BUILD_LOG.md](BUILD_LOG.md). The questions in section 10 are answered in [docs/tms-notes.md](docs/tms-notes.md).

**Dellivery NDR Rescue, FDE Build round.** Plan v1, 27 December 2026. Status: waiting for approval, no code written.

*Pakka* (पक्का) is what people in India say when something is settled for certain. The product is built around one rule: **the agent never tells a customer something is settled until the TMS has it on record.**

Progress against this plan is tracked in [BUILD_LOG.md](BUILD_LOG.md), using the same item IDs.

---

## 1. The idea

Most entries will connect an LLM to a chat window and a TMS. The likely weak point is the moment between "the customer agreed" and "the courier's system knows". The brief says the test TMS loses responses to writes that succeeded. Karan says a vendor's retry once put the same shipment in a courier's run twice. Ritu says someone's unauthorised 10% offer got Dellivery billed.

These are all the same failure: **somebody said something that the system of record did not back up.** Pakka is designed so that cannot happen quietly.

- The model reads what customers write. It never writes to customers and never calls the TMS.
- Ordinary code decides what is allowed.
- Every confirmation shown to a customer is generated from a stored TMS receipt.

## 2. What the pilot pack says

I profiled all 2,000 events and all 300 conversations. These findings changed the design.

| # | Finding | What we do about it |
|---|---|---|
| D1 | **Courier remarks often conflict with the shipment record.** All 151 "house number missing" shipments have a number in the address line. All 176 "pincode mismatch" shipments have a pincode whose first three digits fit the city. | Never repeat the remark as fact. Ask the customer to check the address, and record both versions. (The prefix check is weak: a pincode can fit the city and still be wrong.) |
| D2 | **"Stop" does not always mean STOP.** "You people are useless idiots, stop wasting my time" is labelled *close politely, no write-back*. "stop bhejna band karo" is labelled *opt out*. | Matching the word "stop" fails this. Opt-out needs its own tested rules in four languages. |
| D3 | **Language on file is a poor guide.** It is missing on 613 of 2,000 records (31%) and never says "Hinglish", yet 88 of 300 sample customers write Hinglish. Pune records say English or nothing, but 24 of 45 Pune customers write Hinglish. | Use the record only for the first message. After that, follow the customer's language and script. |
| D4 | **The API quota is the bottleneck, not the AI.** At 30 requests a minute, reading 2,000 open events takes at least 80 seconds of full quota. At 2 to 3 calls per conversation, resolving them all takes 133 to 200 minutes. | Treat quota as a budget with priorities. A waiting customer goes before a background sync. The console never calls the TMS. |
| D5 | **The 30-minute target conflicts with decent hours.** About half of the attempts (1,002 of 2,000) are stamped between 21:00 and 09:00 IST. The spread is nearly flat, so it is probably synthetic. | Quiet hours are set per brand. We report time to first contact both by the clock and within contact hours. |
| D6 | **"Never ordered it" must finish in two turns.** The samples go "I never ordered this. Cancel it." then "Yes, correct", then RTO. A separate "did a family member order it?" question would make that "yes" ambiguous. | Ask both in one message, worded so that "yes" can only mean cancel. |
| D7 | **Five-digit pincodes are planted in 11 conversations** (the pasted notes said 10). The customer corrects them on the next turn. | Reject locally without spending an API call, keep the rest of the address, and ask only for the pincode. |
| D8 | **The samples are repetitive.** There are only 140 distinct messages among 499, and none labels a Sunday request, a change of mind or two requests at once. | A high score here proves little. We write a separate hard set (section 8). |
| D9 | **Half the events (1,015) are already second attempts.** | Attempt number raises priority in the human queue. |

Failure mix: not reachable 757, address 462, future delivery 270, refused 266, COD not ready 245. The other counts in the pasted notes match mine. COD value at stake is ₹18.5 lakh.

## 3. Research gaps and what is different

### What already exists

- WhatsApp NDR flows are a sold product: a courier webhook triggers a template, and the buyer picks re-attempt, address fix or online payment ([RichAutomate](https://richautomate.in/blog/whatsapp-ndr-failed-delivery-management-india-2026)). The basic loop is therefore not a differentiator.
- Fake attempts are a known problem. Shiprocket suggests about 15% of failed deliveries are fake attempts, and recommends GPS tracking and customer feedback calls ([Shiprocket](https://www.shiprocket.in/blog/know-how-you-can-prevent-fake-delivery-attempts)). That is a vendor's estimate.
- Tool-using agents are inconsistent. In τ-bench, a leading model's success fell to about 25% when the same retail task had to succeed eight times in a row ([paper](https://arxiv.org/abs/2406.12045)).
- A 2026 preprint reports that 27 to 78% of benchmark "successes" broke procedure along the way ([arXiv 2603.03116](https://arxiv.org/html/2603.03116)). It is a preprint, so treat the numbers as provisional.

### Gaps we target

| Gap | Our answer |
|---|---|
| Agents are scored on the final state, not on whether what they *said* was true when they said it | F1 Proof-gated speech |
| Vendors advise "retry on failure" but say little about a write whose result is unknown | F2 Write ledger |
| Masking PII is easy until the address *is* the data you need to extract | F3 Address never leaves the building |
| The courier's version is normally the only one on record | F4 Two-sided record |
| When automation is wrong, ops cannot see why or test a fix | F5 Replay |
| Rollouts are usually on or off | F6 Autonomy dial |

I did a short web search, not a patent or literature review. "Different" here means a distinct combination aimed at gaps I could see. **I cannot promise that nobody has built any of these**, and claiming so to judges would be risky.

## 4. Signature features

**F1. Proof-gated speech.** Outgoing messages are typed. A commitment such as "Tuesday evening is booked" can only be created from a receipt ID in the ledger, and the code raises an error without one. In the console, clicking any confirmation opens the TMS evidence behind it. If the TMS is down, the customer hears "I've noted Tuesday evening and I'm still getting it confirmed."

**F2. Write ledger.** The intent and its idempotency key are saved *before* the request leaves. If the response is lost, the entry becomes `unknown`. We then replay with the **same key**, and read the shipment if that is still unclear. A restart resumes from the ledger. The database allows only one live re-attempt per NDR.

**F3. The address never leaves the building.** Legal forbids phone numbers and addresses in third-party AI logs, but a usual build would send the address to the LLM for extraction. Ours parses addresses locally. When we have asked for an address, the reply does not go to the model at all. If the parser fails, the agent asks for house number, landmark and pincode one at a time. Elsewhere, names, numbers and address-like text are replaced with tokens before any call.

**F4. Two-sided record.** Each shipment keeps what the courier reported next to what the customer said. "I was home all day, nobody came" becomes a *disputed attempt*, with counts by brand, city and remark. It is evidence for ops to review, not an accusation. The NDR feed has no courier ID, so we cannot rank couriers.

**F5. Replay and "Explain this booking".** Every decision stores its inputs, rule and result. Ops can step through a conversation, change a policy, and see what would have happened with no real writes. One click produces a plain-language incident note: what the customer wrote, what we understood, what we confirmed, what the TMS recorded. This supports the walkthrough role-play directly.

**F6. Autonomy dial.** Each brand sets each action to *suggest*, *approve* or *automatic*. A new brand starts with humans approving, then moves to automatic when agreement is high enough. This is also the week 1 rollout story, and it covers G2.

**F7. Fault switch.** The demo has a button: "lose the next TMS response". The judge presses it, books a slot, and watches the ledger go to `unknown`, reconcile, and end with one booking.

### Ideas from the pasted notes

| Idea | Decision |
|---|---|
| Proof ledger, evidence conflicts, strategy compiler | Kept, merged into F1, F2, F4 and the policy engine |
| Recovery twin | Kept as the shipment page, without the name |
| Adaptive questions, language-neutral intent, intervention queue | Kept |
| Expected-value engine with delivery probabilities | **Cut.** The pack has no delivery outcomes, so the probabilities would be invented |
| Knowledge graph, geographic map | **Cut.** Attractive, but no user in the brief needs them. A sortable table by pincode does the job |
| Readiness check before delivery | **Cut from the pilot.** Ritu: "One reminder. We don't spam." |
| Redis and Celery | **Cut.** A Postgres jobs table is enough and means less to break |
| Navy and teal control room | **Replaced** (section 7) |

## 5. Architecture

```
 TMS ── webhook (fast) ──┐
     ── poll (truth) ────┴─► inbox, deduped by ndr_id ─► orchestrator (state machine)
                                                            │
 Customer chat ◄── typed messages ◄── policy engine ◄── reader (local rules, then LLM)
                        ▲                  │
                        │ receipt          ▼
                        └────────── write ledger ─► TMS client (quota, retry, idempotency)
                                           │
                               append-only event log ─► timeline, metrics, replay, console
```

| Part | Choice | Why |
|---|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy | Async; strong typing |
| Database | Postgres everywhere, including tests | One set of behaviours; row locks for jobs |
| Background work | Worker loop over a jobs table | Survives restarts |
| Frontend | React, TypeScript, Vite, served by FastAPI | One container and one URL |
| Live updates | Server-sent events | Simpler than websockets for a one-way feed |
| Model | Claude Haiku 5.5 behind an adapter | [$0.10 in / $0.50 out per million tokens](https://platform.claude.com/docs/en/models/haiku-5-5/overview); built for extraction |
| No model available | Local rules only | Core flows keep working; unclear messages get a clarifying question or a human |

### TMS client (M2)

- **Quota:** a limiter per API key, shared across processes. Priority order: customer waiting, reconciliation, new NDRs, background sync.
- **Retries:** exponential backoff with jitter on 5xx and timeouts. `Retry-After` is honoured on 429. Other 4xx errors are never retried.
- **Ingest:** the webhook gives speed and polling gives completeness, because Karan says the webhook drops events. Both go through one deduplicated inbox.
- **Pagination:** follow `next_page` until null, tolerating events that shift between pages.
- **Pincodes:** results are cached, as many shipments share them.
- **Keys:** each evaluation conversation uses the key it was given, encrypted at rest and never logged.

### Data model

`shipments`, `ndr_events`, `conversations`, `messages`, `ledger_entries`, `ledger_attempts`, `events` (append-only), `opt_outs` (by hashed phone, so it covers the person and not just the shipment), `brand_policies`, `jobs`, `llm_calls` (masked text, tokens, cost).

## 6. Conversation design

States: `opened → understanding → confirming → writing → done`, with exits to `reminded`, `human`, `closed` and `opted_out`.

| Situation | Agent does | TMS write |
|---|---|---|
| Not reachable, or future delivery | Asks for day and slot, reads them back | `reattempt` |
| Address issue | Gets house number, landmark, pincode; checks serviceability; reads back | `address`, then offers a slot |
| COD not ready | Offers online payment or a new slot | `payment-mode` (the TMS sends the link) |
| Refused, or never ordered | One message: could someone at home have ordered it; if not, confirm the return | `rto` only after a clear yes |
| Asks for a discount or refund | Says it cannot offer that; offers re-attempt or return | None |
| Abuse | One polite line with the ops contact, then closes | None |
| Off topic | Steers back once or twice, then hands to a human | None |
| STOP, any language | Confirms once, then permanent silence | `opt-out` |
| No reply | One reminder, then the human queue | None |
| Human takes over | Agent goes quiet until handed back | By the human, through the same ledger |

**Cases we handle on purpose**

- "Tomorrow" on a Saturday: explain there are no Sunday deliveries and offer Monday.
- A date beyond three days, or a slot already past today.
- A bare "yes" when nothing has been proposed.
- The customer changes the slot while confirming, or after booking.
- Two requests in one message, such as a new address and a new day.
- STOP arriving while a write is in flight.
- The same message delivered twice.
- "Kal" can mean yesterday or tomorrow; for deliveries we read it as tomorrow and always state the date back.
- A valid pincode that is not serviceable.
- Pincodes in Devanagari or Tamil digits.
- A message that tries to give the agent instructions. The model only returns fields, so it has nothing to exploit.

Replies are written templates in English, Hinglish, Hindi and Tamil, with brand tone variants. They cannot improvise a promise. The trade-off is that they sound less free-flowing than a generated reply. I cannot replace a native speaker, so **the Hindi and Tamil text needs a native reader before the demo.**

## 7. Interface

**Direction:** a courier's docket, not an AI control room. A light, dense working screen for a 40-person desk that uses it all day.

- **Signature element: the docket stub.** Every commitment is a small perforated ticket with three states: *outlined* (asked), *hatched* (sent, result unknown), *stamped PAKKA* (on record in the TMS). The same stub appears in the chat, the queue and the board.
- **Colour:** cool grey `#F3F5F7`, ink `#17212B`, stamp indigo `#2F3EC9`. Marigold `#E8A200` means a person is needed and brick `#B23A2E` means returned. Colour always carries meaning and is always paired with a label.
- **Type:** the Anek family, which has matched Latin, Devanagari and Tamil designs, so all scripts look like one product.
- **Motion:** one moment only, the stamp landing when a receipt arrives. It respects reduced-motion settings.

| Screen | Contents |
|---|---|
| **Desk** | Filterable live list; conversation with takeover and hand-back; docket with courier and customer versions, address history, ledger and timeline. Every handover says why the agent stopped. |
| **Run board** | The next four days by morning, afternoon and evening. Rescued shipments land in their slot, which is what the courier will see. Metrics and cost sit above it. |
| **Lab** | Play the customer on a phone view, beside the live ledger, with the fault switch and replay. |
| **Customer chat** | Mobile-first and WhatsApp-style, with slot buttons and free text. |
| **Brand settings** | Tone, languages, quiet hours, autonomy dial. |

### Metric definitions

| Metric | Definition |
|---|---|
| Contacted | First message sent |
| Resolved | Reached a final outcome, including RTO and opt-out |
| Rescued % | Contacted shipments with a re-attempt, address fix or prepaid switch **on record in the TMS** |
| Delivered | **Not shown as a number unless the sandbox reports it.** The docs mention no delivery event, and a booked re-attempt is not a delivery |
| Time to resolve | Failed attempt to final outcome, median |
| ₹ per rescue | (Messages + model + human minutes) ÷ rescued |

**Early cost estimate, to be replaced by measured numbers:** five messages at ₹0.145 plus three model calls is about ₹0.81 per customer contacted. That stays under Ritu's ₹10 if more than about 8% are rescued, *before human time*. Human minutes will probably dominate, and we need the desk's cost per minute from Ritu. Assumptions: ₹90 to the dollar, 1,500 tokens in and 300 out per call. WhatsApp rates in public sources conflict (₹0.115 to ₹0.145 before GST), so I used the higher one.

## 8. Testing

| Layer | What it proves |
|---|---|
| Unit | Dates, Sundays, pincodes, opt-out rules, masking |
| Fake TMS with faults | 500s, 429s, timeouts, and **writes that succeed but lose the response**, before and after commit |
| Crash test | Kill the process at each ledger step, restart, and count exactly one booking |
| Property tests | Under random faults: never two live re-attempts, never a confirmation without a receipt, never a message after STOP |
| 300 samples (G1) | Outcome and field accuracy, by language and action |
| Hard set, about 120 cases | The cases in section 6, written by us and reported separately |
| Consistency | Each hard case run five times; it passes only if all five pass |
| Leak test | Every outgoing model request and log line scanned for known names, phones and addresses |
| Live | Both evaluation hooks, on the deployed URL, against the real sandbox |

Results go in `docs/evaluation.md`, failures included.

## 9. Build order

Each milestone ends with a check that must pass before the next begins. The riskiest, highest-scoring parts come first.

| ID | Milestone | Done when |
|---|---|---|
| **B0** | Sandbox probe and `docs/tms-notes.md` | Every question in section 10 is answered from real responses |
| **B1** | Discovery note (M1) | Two pages or less: users, process, metrics, scope, risks |
| **B2** | TMS client and ledger (M2, F2) | Fault, crash and property tests pass |
| **B3** | Reader, policy, conversation (M3, M6, F1, F3) | 300 samples run; opt-out and leak tests at 100% |
| **B4** | Evaluation hooks, write-back, timeline (M4) | All four languages work end to end against the sandbox |
| **B5** | **First deployment** | Hooks pass on the public URL |
| **B6** | Ingest, reminders, quiet hours (M3) | New sandbox NDR leads to a message; one reminder, then human queue |
| **B7** | Desk, run board, takeover, metrics (M5, F4) | A person can take over, act and hand back in the browser |
| **B8** | Lab, replay, fault switch, brand settings (F5 to F7, G2) | The lost-response demo works live |
| **B9** | Hard set, cost report (G1) | `docs/evaluation.md` published |
| **B10** | README, architecture, runbook, demo script | A stranger can run it from the README |
| **Stretch** | Outbound voice call | Only after B10, and only with a telephony account |

Deployment comes at B5, before the console, because the automated tests need the hooks more than the UI.

**If time runs short, cut in this order:** voice, replay's policy editing, brand settings screen (keep the config file), run board animation. Never cut B2 to B5.

### Coverage of the scoring sheet

| Area | Points | Where |
|---|---|---|
| Discovery | 10 | B1, section 2 findings |
| TMS integration | 15 | B0, B2 |
| Conversation agent | 20 | B3, B9 |
| Write-back | 15 | B2, B4 |
| Ops console | 15 | B7, B8 |
| Safety | 10 | B3, F1, F3 |
| Engineering | 15 | B5, B10, section 8 |
| Bonus | up to 30 | Pincode check and Hindi and Tamil script in B3 and B4; voice as a stretch |

## 10. Open questions

**Answered by probing the sandbox (B0).** I have only read the docs page. I have not created a key or called an endpoint.

1. Does a repeated idempotency key return the original response? What if the body differs?
2. Can a booked re-attempt be changed, or does a second call double-book?
3. Does fixing the address also schedule a re-attempt, or are both calls needed?
4. Which statuses exist, and does anything ever become "delivered"?
5. Is opt-out per shipment or per customer? Does it block later writes?
6. Is "today" accepted late in the evening?
7. What do errors look like, and do failed calls use quota?
8. Is the webhook signed?

**For Ritu and Legal, with our default until they answer**

| Question | Default |
|---|---|
| May we message at night to meet the 30-minute target? | No: 21:00 to 09:00 is quiet. This is our choice; I found no clear rule on WhatsApp delivery messages |
| Is "don't disturb me" a legal opt-out? | Follow the samples: close, no opt-out call, and send nothing further on that shipment |
| How long before the one reminder? | 2 hours, set per brand |
| What does a desk minute cost? | Shown as "not set", not guessed |

## 11. Risks

| Risk | Response |
|---|---|
| Hidden tests use phrases we have not seen | Model behind the local rules, plus the hard set |
| Test harness times out while we wait on quota | Per-key quota, no wasted reads, response time measured |
| Host puts the app to sleep, stopping reminders | Choose always-on hosting |
| Local address parser misses unusual formats | Ask field by field, then a human. Slower, but nothing leaks |
| Too much scope | Build order above and the cut list |

## 12. Walkthrough preparation

- **Role-play, a wrong reschedule:** open the shipment, click "Explain this booking", say what happened and what the customer was told, fix it through the ledger, then show the regression test that stops it recurring. Own the error first.
- **Scoping trade-offs:** why there are no delivery probabilities, no map and no generated replies.
- **Week 1 of a real rollout:** two brands in approve mode. Measure human agreement with proposed actions, wrong write-backs (target zero), time to first contact, reply rate by language, handover reasons, and ₹ per rescue. Keep a comparison group on the current process, or a fall in RTO cannot be credited to us.

## 13. For your résumé

To be filled only with numbers measured in `docs/evaluation.md`:

- Built (say "and deployed" once it is) a multilingual (English, Hindi, Hinglish, Tamil) agent that resolves failed deliveries and writes outcomes to a rate-limited, unreliable logistics API.
- Designed a write ledger that kept re-attempts single under injected response loss, races and process crashes, with property tests to prove it.
- Kept customer addresses out of third-party AI calls by design; an automated leak test caught and closed one gap.
- Matched the expected outcome on all 300 supplied conversations and 32 of 44 (73%) in unseen wording, with no wrong write-backs in either.

## 14. What I need from you

1. **Approval of this plan**, which includes creating a TMS sandbox key.
2. **An Anthropic API key** in a local `.env` file, not in chat. I found none on this machine. B0 to B2 do not need it.
3. **A public GitHub repo**, created by you. The GitHub CLI is not installed here.
4. **An always-on host with Postgres** that you have an account on, needed by B5.
5. **Someone who reads Hindi and Tamil** to check the templates.

`ndr_events.jsonl` stays out of the public repo because it contains names, phone numbers and addresses, even if they are synthetic.
