# Quickstart: Daily Finance Dashboard

**Feature**: 001-daily-finance-dashboard | **Date**: 2026-09-22

Validation guide — proves the feature end-to-end per the constitution's financial-verification requirement. Implementation code belongs in `tasks.md` / the implement phase; this file only says how to run and what "correct" looks like. Contract details: [contracts/finance-dashboard-api.md](./contracts/finance-dashboard-api.md).

## Prerequisites

- App running (local: `uvicorn main:app --port 8000` with `DATABASE_URL` pointed at a dev DB; VPS: `systemctl restart cafe` on `rira.leroi.lol`)
- Seeded role PINs (defaults unless rotated): accountant `ac1234`, manager `mmd123`, cashier `am1234`, waiter `ws1234`
- At least one closed sale exists (close a `ready` order through the normal cashier flow, or use an existing archive day)

## 1. Role gate (SC-003 / G2)

```bash
# anonymous → 307 to /
curl -s -o /dev/null -w "%{http_code}" "https://rira.leroi.lol/api/finance/dashboard?date=$(date +%F)"
# expected: 307

# cashier session → 403
# (login as cashier in a browser or script, repeat with cookie)  expected: 403

# accountant session → 200        expected: 200 + JSON body
# manager session   → 200        expected: 200 + same figures as accountant for same date
```

Page routes: `/accountant` → 200 for accountant & manager; `/manager` → 403 for accountant (existing behavior preserved).

## 2. Reconciliation identity (SC-002 / G1)

Scripted check (implement phase delivers this as a small stdlib script; run it against dev DB or VPS):

1. Pick 2–3 dates with known sales (including today).
2. Call `GET /api/finance/dashboard?date=D` as accountant → capture `total_revenue`.
3. Independently compute `SUM(total_price)` from `closed_orders` where
   `closed_at ∈ [D 00:00 Asia/Tehran → UTC naive, D+1 00:00 Asia/Tehran → UTC naive)`.
4. **Pass** = both numbers identical for every sampled date, and
   `total_orders` = row count, `drink_revenue + food_revenue` ≈ `total_revenue` (≤ 0.01 float dust).

Also spot-check the JSON contract: `modules[]` has exactly 4 entries, all `not_yet_tracked`, none carrying an amount field (G4).

## 3. Day-boundary check (FR-003 / G3)

With a sale closed between **20:30–24:00 UTC** on calendar day D (i.e., after Tehran midnight of D+1):

- `?date=D+1` (Tehran date) **includes** it
- `?date=D` **excludes** it

(If no such sale exists naturally, close one during a Tehran-evening test window.)

## 4. Browser walkthrough (SC-001, SC-004, SC-005, SC-006 / G6)

Log in as accountant → `/accountant`:

| Step | Expected |
|------|----------|
| Page load | Defaults to **today**; stat cards (revenue / orders / drinks / food) + ranked top items appear; figures match archive for today |
| Click `<` / pick a past date with sales | Figures update to that date **without full reload**; ≤3 interactions to reach any historical date |
| Pick a past date with **no** sales | Explicit "No sales recorded" empty state — no error, no `0.00` placeholders |
| Pick a **future** date | Same empty state, no error (input `max=today`, but server must also behave) |
| Inspect Purchases / Waste / Expenses / Staff Salary sections | Each shows "Not yet tracked" badge; **no currency value anywhere** in those sections, on any date |
| Click **Refresh** | Figures re-fetch for current date, no full page reload (G6) |
| Simulate API failure (devtools offline / stop server) → error message + Retry appears; stale figures from previous date are not shown as current |
| As manager, delete a closed-sale archive entry for the viewed date → Refresh → that date's totals decrease accordingly |
| Performance | Seed ~500 synthetic `closed_orders` for a test date, load dashboard for that date → figures render within 3s (SC-001); delete the synthetic rows afterwards |
| Load `/api/daily-sales` page views (cashier close screen, manager daily report) | Unchanged numbers/shape vs before deploy (FR-008 / G5) |

Repeat page load as **manager** → identical figures for the same date (P3).

## 5. Regression smoke (FR-008 / G5)

Existing checks still pass after deploy:

- `GET /api/menu` public → 200
- `GET /api/stats` anon → 307; as cashier → 200 unchanged shape
- Cashier can close a `ready` order; archive shows it; accountant archive read → 200
- Prior auth-matrix script (78 checks) still green

## Pass criteria

All five sections green ⇒ feature meets SC-001…SC-006 and the constitution's verification requirement. Any discrepancy in section 2 (reconciliation) blocks completion — it is the financial-integrity gate.
