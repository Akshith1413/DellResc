# Evaluation

Run on 27 December 2026. Every number comes from a command in the README. No Anthropic key was available, so **these results are for the built-in reader alone**. The model path has only been tested with a stand-in client.

## Summary

| Check | Result | What it tells you |
|---|---|---|
| 300 supplied conversations | 300 of 300 | The reader was developed against these, so expect less on new data |
| The same 300, a quarter of TMS requests failing | 300 of 300 | Faults do not change outcomes |
| Our 122 edge cases, three runs each, failing TMS | 122 of 122 in every run | Known tricky situations hold |
| **44 cases in new wording, first run** | **32 of 44 (73%)** | **The best guide to unseen messages** |
| Real sandbox, through the two public hooks | 11 of 11, twice | Works end to end in four languages |
| Automated tests | 151 of 151 | Units, faults, crashes, random conversations |

A case passes only if the TMS ends up holding exactly the right record: the right writes, no extra ones, and the right fields.

## The 300 samples

By action: re-attempt 97, address 55, online payment 31, return 26, no reply 21, close politely 20, steer back 18, no promise 17, opt-out 15. By language: English 94, Hinglish 88, Hindi 69, Tamil 49. All passed. The first version of the reader misread 12 of the 300, and those were fixed. The 300 conversations contain only 140 different customer messages, so this set is narrower than it looks.

## New wording

After the reader was finished, 44 more conversations were written in different words and run once.

- **32 passed.** English 14 of 22, Hindi and Hinglish 12 of 16, Tamil 6 of 6.
- **None of the 12 misses wrote anything wrong to the TMS.** The agent asked again each time.
- One miss was "take me off your list", which should have been an opt-out. A model would not have helped, because opt-outs use rules only. It is now covered.
- The others were unfamiliar phrases ("first half", "b4 lunch", "mangal ko", "ab zaroorat nahi hai").
- Two misses exposed a bug: a stray "yes" made the agent forget a day it already had.

All 44 pass now, but they have been used for fixing, so they no longer measure anything new. The same person wrote the agent and these cases, which also makes them easier than real customers.

## Faults

The fake TMS fails before the write, loses the reply after the write, or returns 429.

- **Crash:** the process is stopped at each step of a write and restarted. One booking each time.
- **Race:** two workers write the same shipment at once. One booking.
- **Random:** any mix of faults and slot changes leaves one TMS event per real change.
- **Random conversations** with 20% faults: never a commitment without a receipt, never a message after STOP, never the same slot booked twice running, never a Sunday or a date out of range.
- **Live:** with the lab's fault switch on, a real sandbox write lost its reply and recovered with one booking.

## Privacy

Address-heavy messages were played with the model switched on and every outgoing request inspected. The first run **found a leak**: an address typed when we had asked for a day kept its building name. Such messages are now treated as addresses, and never sent. A lowercase name that is not on file could still pass through.

## Speed

Most live replies took 0.2 seconds. The slowest took 43 seconds in the first live run, waiting for the TMS limit of 30 requests a minute. In the second run the slowest took 3.2 seconds. Against the deployed site (2026-12-27, free plan) all 11 passed; seven conversations never waited more than 6 seconds for a reply, one waited 15 and three waited 36.

## Cost

| Part | Measured in a run with 30 simulated customers |
|---|---|
| Messages | 86, at an assumed ₹0.145 each = ₹12.47 |
| AI | ₹0, no model used |
| Desk time | Not counted: Dellivery has not told us the rate |
| Rescued | 16 |
| **Per rescue** | **₹0.78, without desk time** |

The rescue rate behind this comes from the sample scripts, not from real behaviour, so **do not quote it as a forecast**. Real cost depends on how many customers reply and how much desk time each handover takes.

## Not tested

- The model, on real requests.
- Hindi and Tamil wording, by a native reader.
- Real customers, real WhatsApp, and more than one instance.
- The Docker image in use. CI builds it, and the app was started from a clean production install, but the container itself has not been run.
