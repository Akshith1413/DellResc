# How the TMS sandbox really behaves

Found by probing it on 27 December 2026 with `scripts/probe_tms.py`. Everything here was observed, unless marked otherwise.

## Things that shaped the design

| Observed | What we do about it |
|---|---|
| The same idempotency key with a **different body returns 200 and the old booking** | A 200 is not proof. We compare the returned record with what we asked for before issuing a receipt |
| A **different key books again**: a second `REATTEMPT_SCHEDULED` event | The key is saved before the first request and reused for every retry |
| The TMS **accepts a re-attempt after a return was confirmed** | The agent refuses and hands the case to a person |
| Fixing the address or switching to prepaid does **not** book a re-attempt | We ask for a day afterwards |
| Opt-out covers **one shipment**; later writes get 409 `OPTED_OUT` | We also keep our own list by hashed phone number, so STOP covers the person |
| Shipments made with `POST /v1/sandbox/ndr` all share **one phone number** | In test channels STOP covers the shipment only. Otherwise one test would silence all the others |
| There is no "delivered" event or status | We never show a delivery rate |

## Reference

- `per_page` is capped at 50. Lists return `data, page, per_page, total, next_page`.
- `GET /v1/ndr?awb=` returns the row, with `status` open or closed.
- Shipment status: `NDR`, `REATTEMPT_SCHEDULED`, `RTO_CONFIRMED`. Payment mode: `COD`, then `PREPAID_PENDING`.
- Timeline events: `DELIVERY_FAILED`, `REATTEMPT_SCHEDULED`, `ADDRESS_UPDATED`, `PAYMENT_LINK_SENT`, `RTO_CONFIRMED`, `CUSTOMER_OPTED_OUT`.
- Errors look like `{"error": {"code", "message"}}`. Seen: 422 `SUNDAY`, `BAD_DATE`, `BAD_SLOT`, `NOT_SERVICEABLE`; 409 `OPTED_OUT`; 404 `NOT_FOUND`.
- Pincode check returns `valid` and `serviceable`. `11001` is not valid. `999999` is valid but not served.

## Not confirmed

- Whether webhooks are signed. We treat a webhook as a hint and fetch the NDR ourselves, so a forged one cannot create a case.
- Whether failed calls count towards the limit of 30 a minute. We assume they do.
- Whether "today" is accepted late in the evening. We stop offering a slot at 9 am, 12 noon and 5 pm.
- The probe saw no 500 or 429. Those paths are tested against our own fake TMS.
