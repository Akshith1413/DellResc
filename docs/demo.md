# Demo script (five minutes)

**Before:** open Lab, Desk and Run board in tabs. In Lab, choose *Let sample customers reply* ten minutes early.

| Time | Do | Say |
|---|---|---|
| 0:00 | Desk | "A failed delivery that nobody follows up becomes a return. Most tools make the message faster. We asked what happens when the message is wrong." |
| 0:30 | Lab, start, type `kal shaam ko bhej do` | "Hinglish in, Hinglish out. It reads the plan back. Nothing is booked, so the stub is only outlined." |
| 1:15 | Switch on *Lose the next TMS reply*, type `haan` | "The TMS booked it, but we never heard. Most systems now either book twice or say 'done' on a guess. Ours is hatched: sent, no proof." |
| 1:45 | Stub is stamped | "Same key, proof found, one booking. Only now is the customer told." |
| 2:15 | New case: *Address issue*. `Flat 302, Shanti Apartments, near SBI ATM, pincode 11001`, then `110016` | "It caught the five-digit pincode. This address never went to an AI provider." Show **Privacy** on the desk |
| 3:00 | Desk, a case that needs a person. Type "10% discount" | "Last year's promise came from a person, so people get the same guard." |
| 3:45 | Case, **Explain**, then **Replay** with *after approval* | "Why it booked, in plain words, and what a stricter rule would have done." |
| 4:15 | Run board | "Rescued means on record in the TMS. These customers are simulated, and the page says so." |
| 4:40 | | "Week one: two brands, every action approved by a person, and a comparison group." |

## Role-play: "Your bot booked the wrong day. The customer is furious."

1. **Own it.** "You're right, and I'm sorry. Give me the AWB and I'll look now."
2. **Show it.** Open **Explain**: what they wrote, what we read back, what they said yes to, what the TMS recorded.
3. **Fix it.** Take over, book the right slot, and tell the customer.
4. **Contain it.** If the reading was wrong, set that action to *After approval* for the brand today.
5. **Prevent it.** Add the exact conversation to `evals/hard_cases.py`. It must pass before the action goes back to automatic.

Do not say "the customer confirmed it" as a defence, even when they did.

## Likely questions

**Why not let the AI write the replies?** A brand's promise is not worth the nicer sentence.
**What was left out?** Delivery-chance scores, because the data has no outcomes. Real WhatsApp, because it needs business approval.
**What worries you most?** Wording we have not seen. First contact with new phrasing scored 73%. The misses asked again instead of booking wrongly.
**What would you measure in week one?** Wrong write-backs, how often people agree with proposals, time to first contact, replies by language, reasons for handover, cost per rescue.
