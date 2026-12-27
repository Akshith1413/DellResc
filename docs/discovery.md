# Discovery note

**Client:** Dellivery. **Problem:** failed deliveries (NDRs) that nobody follows up in time become returns, and returns cost money twice.
**Sources:** client brief, kick-off call, 2,000 NDR events, 300 sample conversations, and the TMS sandbox.

## Who is involved

| Person | Needs | Fear |
|---|---|---|
| Ritu, operations | Fewer returns, cost per rescue under ₹10 | Wrong bookings that couriers are penalised for |
| Fatima's desk, about 40 people | Only the cases that need a person, with the history ready | Another screen that adds work |
| Karan, technology | A TMS that is not overloaded | Duplicate writes |
| Legal | No phone numbers or addresses in AI logs; STOP respected | A complaint |
| Brands | Their tone, and no promises on their behalf | Last year's 10% offer happening again |
| The customer | Say it once, in their own language, and have it happen | Being told it is booked when it is not |

## Today's process

Courier marks a failure → the event reaches the TMS → the desk calls or messages by hand → the customer answers, or does not → someone types the result into the TMS. Delay and retyping happen between every step.

## What the data shows

- Reasons: not reachable 757, address 462, asked for later 270, refused 266, cash not ready 245.
- 1,015 of 2,000 are already second attempts, so a slow follow-up often means a return.
- 1,002 were stamped between 9 pm and 9 am. We message only from 9 am to 9 pm, so about half cannot be contacted straight away.
- 613 customers have no language on file. We open in English plus the likely regional language, then follow theirs.
- All 151 "house number missing" addresses do have a number, and all 176 "pincode mismatch" pincodes fit their city. **The courier's reason is a claim, not a fact**, so we record the customer's version beside it.
- ₹18.5 lakh of cash on delivery is waiting on these shipments.

## Success metrics

| Metric | Definition | Pilot target |
|---|---|---|
| RTO rate | Returned ÷ all NDRs, against a comparison group | Agree after two weeks of baseline |
| Re-attempt success | Delivered ÷ re-attempts booked by us | Needs delivery events, which the sandbox lacks |
| Rescued % | Contacted shipments with a new slot, fixed address or payment link **on record in the TMS** | Leading indicator |
| Wrong write-backs | TMS record differs from what the customer confirmed | Zero |
| Cost per rescue | Messages, AI and desk time ÷ rescued | Under ₹10 |
| Time to first contact | Failure to first message, daytime | Under 30 minutes |

## Scope

**In:** the five NDR reasons, four languages, slot, address, online payment, return, opt-out, one reminder, handover to the desk, desk console, per-brand rules.

**Out, and why**

- *Real WhatsApp:* needs a business account and approved templates. The web chat uses the same message model.
- *Chance-of-delivery scores:* there is no outcome data to learn from, so any number would be invented.
- *AI-written replies:* replies are fixed templates. They sound plainer, but cannot invent a promise.
- *Ranking couriers:* the feed has no courier ID. We count disputes by brand, city and remark for review.

## Risks

| Risk | What we do |
|---|---|
| A TMS reply is lost after the write succeeded | Same idempotency key again, then read the shipment. The customer hears nothing until there is proof |
| An address reaches an AI provider | Addresses are parsed in our own code. Messages that look like one are never sent |
| STOP is missed | Fixed rules in four languages, no AI involved, and it works while a person is typing |
| The agent misunderstands | It reads the plan back and writes only after a clear yes |
| TMS limit of 30 requests a minute | Customers waiting for a reply go before background syncing |
| Poor Hindi or Tamil wording | **Open:** a native reader must review the templates before launch |

## Questions still open

1. What does one desk minute cost? Without it, cost per rescue leaves out people.
2. May we message at night to meet the 30-minute target? We assume not.
3. Is "don't disturb me" a legal opt-out? We close the conversation and stay quiet on that shipment.
4. Can the TMS send delivery events? Without them, nobody can measure re-attempt success.
