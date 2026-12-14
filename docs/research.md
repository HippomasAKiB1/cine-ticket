# Star Cineplex — research notes (2026-12-15)

## Stack
- Frontend: Next.js at https://starcineplex.com (cineplexbd.com redirects here).
- Backend: JSON API at `https://api.kichole.com` (CORS-allowed for starcineplex.com). Amounts are in **paisa** (40000 = ৳400).
- Org ID (Star Cineplex): `0ab00001-0000-0000-0000-000000000001`

## Target
- Avengers: Doomsday, movieId `644a3bb9-0dca-4b45-87b4-f86c90936dc5`, slug `avengers-doomsday`
- Release 2026-12-18, formats 2D/3D, status `coming-soon` (`isUpcoming: true`).
- As of today, `shows?movieId=` returns only 3 **Cancelled** test shows (2026-10-16, Bashundhara 3D). No real shows exist yet.

## Public endpoints (no login)
| Endpoint | Notes |
|---|---|
| `GET /catalog/api/movies?listing=active&orgId=…` | all movies incl. coming soon |
| `GET /catalog/api/venues` | branch id → name |
| `GET /inventory/api/shows` | today's shows only (ignores `date`, `from/to`) |
| `GET /inventory/api/shows?movieId=<id>` | **all shows for a movie, any status** → the poll target |
| `GET /inventory/api/shows/<showId>` | one show |
| `GET /inventory/api/shows/<showId>/availability` | per-seat status (`Available`/locked/booked), row, category |
| `GET /inventory/api/shows/<showId>/hold-policy` | sign-in / Turnstile / limits |
| `GET /inventory/api/queue/<showId>/active` | virtual waiting room state |

Show fields that matter: `status` (`Selling`, `Cancelled`, …), `date`, `time`, `format`, `venueId`, `availableSeats`, `pricing[]`, `holdDurationMinutes` (**2**), `effectiveOnlineSalesCutoffMinutes`.

## Purchase flow (seen up to login)
1. `/shows/<showId>/seats`: pick seats → **Continue**
2. Not signed in → `/login?returnTo=…seats?resume=1` (email + password, **Cloudflare Turnstile** on the form)
3. Seat hold: `hold-policy` says `requireSignIn: true`, `turnstileRequired: true`, `turnstileAction: "seat-hold"`, `highDemand: true`, max 10 seats per order.
4. Checkout and payment: **not seen yet** (needs an account). Payment provider unknown.

## Protections
- Cloudflare Turnstile at login and at seat hold. A pure HTTP bot can't get a token; it has to be a real browser.
- Queue/waiting room per show (`isActive`, `opensAt`, `waitingPollSeconds: 5`). It's inactive now, and likely turned on for Doomsday.
- The hold is only **2 minutes**, so payment has to finish fast.

## Implications for the tool
- **Detect**: poll `shows?movieId=644a3bb9…` every 30–60s. Log every status seen. Alert on the **first non-Cancelled show**, not only `Selling`: shows have review fields and may appear in another status first. For each new show, also read `queue/<id>/active` (`isActive`, `opensAt` may give the exact opening time).
- **Baseline plan (works regardless of checkout)**: on detection, fire a loud alert (phone push or call) and open the seat page in the user's normal, signed-in browser. The human picks seats and pays.
- **Stretch goal (seat grab)**: only worth building if the hold is extended once checkout starts. A 2-minute hold (seen on all 91 shows today) is too short to wake a sleeping person and pay. An automated browser may also simply **fail Turnstile**. We won't work around that, so any failed challenge falls back to the alert.
- Stay within one person's normal purchase (≤10 seats per order, gentle polling). The site deliberately protects against bots (Turnstile, waiting room, `highDemand`).

**Confirmed 2026-12-15:** Turnstile fails ("Verification failed") in a DevTools-automated Chrome, even with a human clicking. So login, hold and payment stay in the user's normal browser, and `watch.py` only polls the public API and alerts.

## Open questions
- **Deciding unknown:** does the 2-min hold get extended at checkout, or does checkout/payment have its own longer timer? Answering it means walking a current show to the payment page while signed in (without paying).
- Which branch, format (2D/3D), date/time window, how many seats, seat preference?
- How do you want to be woken: phone push, phone call, or a loud PC alarm?
- Do we have a Star Cineplex account? (Needed to see the checkout and payment steps.)
- Payment method, and does it need an OTP?
