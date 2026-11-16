# Research: Daily Finance Dashboard

**Feature**: 001-daily-finance-dashboard | **Date**: 2026-09-22

All Technical Context unknowns resolved. No `NEEDS CLARIFICATION` items remain. Decisions below were made from direct codebase evidence (`main.py`, `database.py`, `static/accountant.html`) — no external research required.

---

## R1 — Day boundary: how to implement "cafe local day" over naive-UTC storage

**Decision**: Compute the selected day's window in `Asia/Tehran` via stdlib `zoneinfo`, then convert the window bounds to naive UTC for querying `closed_orders.closed_at` (which stores naive `datetime.utcnow()` values). Window is half-open `[day_start_utc, day_start_utc + 24h)`.

```python
from zoneinfo import ZoneInfo
from datetime import datetime, date, time, timedelta, timezone

TEHRAN = ZoneInfo("Asia/Tehran")

def tehran_day_window_utc(d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, time.min, tzinfo=TEHRAN)
    end = start + timedelta(days=1)
    return (start.astimezone(timezone.utc).replace(tzinfo=None),
            end.astimezone(timezone.utc).replace(tzinfo=None))
```

**Rationale**: FR-003 + spec assumption fix the day boundary at Asia/Tehran (UTC+03:30, no DST since 2022 — but `zoneinfo` stays correct even if rules change). Storage stays naive UTC exactly as constitution requires ("timestamps stored UTC, converted only at display boundary"); only the query window is converted. Midnight sales (~20:30–24:00 UTC) land on the correct Tehran calendar day.

**Alternatives considered**:
- *Change `closed_at` to timezone-aware* — rejected: schema rewrite violates additive-only rule; would change every existing query.
- *Server-local `datetime.now().date()`* — rejected: equals Tehran only because the VPS happens to be configured `Asia/Tehran`; the existing endpoints already use this fragile pattern implicitly and FR-003 demands explicitness.
- *Let the frontend send UTC bounds* — rejected: day math belongs server-side; clients could disagree.

**Known inconsistency (out of scope, flagged)**: `/api/daily-sales`, `/api/stats`, `/api/staff-stats/*` filter by **UTC** day (`datetime.utcnow().date()`), so they can disagree with this dashboard by up to 3.5 hours around day edges. FR-008 forbids changing them here; a follow-up spec should unify them onto the Tehran window.

---

## R2 — Revenue source: derive from `closed_orders` vs. new sales/ledger tables

**Decision**: Derive all figures directly from existing `closed_orders` rows in the Tehran window: `total_revenue = Σ total_price`, `total_orders = count(*)`, category split and top items by parsing `items_json` per row (same parse pattern already used by `/api/daily-sales`).

**Rationale**: FR-007 requires the displayed total to equal the sum of stored completed-sales records for the date — reading those records verbatim is the only approach that satisfies this by construction. `items_json` already carries `category` ("drink"/"food") and line `price`/`quantity`, so no join to live `menu_items` is needed (also means historical sales keep the price they were sold at, even if the menu price changes later).

**Alternatives considered**:
- *Normalize into a `sales_line_items` table* — rejected: migration of production data for a read-only view; additive-table mandate would first require a backfill spec; no feature here needs SQL-side line aggregation at 500 orders/day.
- *Populate `ledger_entries` from sales closes and report from the ledger* — rejected for this feature (see R4).
- *Recompute totals from live `menu_items` prices* — rejected: would break FR-002/SC-002 identity whenever a price is edited after sale.

**Rounding note**: authoritative `total_revenue` = Σ stored `total_price` (each already `round(..., 2)` at close). Drink/food split sums unrounded line products, then rounds once in the response — may differ from `total_revenue` by float dust (< 0.01 at cafe scale); identical behavior to existing `/api/daily-sales`. Frontend rounds only via `formatCurrency` at display.

---

## R3 — Endpoint design: new `/api/finance/dashboard` vs extending `/api/daily-sales`

**Decision**: New endpoint `GET /api/finance/dashboard?date=YYYY-MM-DD` with `require_auth(["accountant", "manager"])`. `/api/daily-sales` stays byte-for-byte untouched.

**Rationale**: FR-008 (must not change existing reports' behavior/output) — `/api/daily-sales` is consumed by cashier, manager, and the current accountant page; adding a date param or switching it to a Tehran window would silently alter cashier close-of-day figures. A separate endpoint also lets roles differ: dashboard = accountant+manager only (FR-005), while daily-sales keeps cashier access.

**Alternatives considered**:
- *Add `?date=` to `/api/daily-sales`* — rejected: FR-008; also wrong role set (cashier would gain arbitrary-date finance reads not granted by spec).
- *Reuse `/api/stats`* — rejected: returns open-order counts too, different role set, different shape.

**Error contract** (matches existing `require_auth` semantics): no session → `307` + `Location: /`; wrong role → `403`; malformed `date` → `400` with `{"detail": ...}`.

---

## R4 — Ledger timing: why `ledger_entries` is not created in this feature

**Decision**: Defer the `ledger_entries` table to the first Phase-B spec that **writes** a new money event (purchases / waste / expenses / payroll). This feature reads existing source records only.

**Rationale**: Constitution IV requires financial *events* to be represented as ledger entries — feature 001 creates no events (FR-006 read-only). Writing sale-closing into a ledger would require editing the `close_order` flow, which is operational behavior the spec does not authorize changing (Additional Constraints: existing behavior unchanged unless spec says otherwise). Spec-before-code (III) blocks implementing ledger mechanics not described in any spec. The plan passes the gate as "no new money events ⇒ no ledger obligations triggered"; R4 is the recorded justification.

**Alternatives considered**:
- *Create empty `ledger_entries` schema now* — rejected: schema without spec'd write path; constitution III.
- *Backfill sales into ledger at close during this feature* — rejected: modifies close flow beyond spec scope; belongs in a dedicated ledger spec with reversal-entry rules (I) specified.

**Follow-up**: Phase-B specs must include (a) `ledger_entries` DDL, (b) write-on-event for each new event type, (c) explicit decision on backfilling historical sales — recorded here so the decision isn't lost.

---

## R5 — Aggregation strategy & performance (SC-001)

**Decision**: One indexed range query (`closed_at >= start AND closed_at < end`), load rows, parse `items_json` in Python, aggregate dicts. Add additive index `CREATE INDEX IF NOT EXISTS ix_closed_orders_closed_at ON closed_orders (closed_at)` executed from `init_db()` (runs at process start), plus `index=True` on the model for fresh databases.

**Rationale**: 500 rows × ~5 line items of JSON parsing is single-digit milliseconds in CPython — far inside the 3-second SC. The index turns the window scan into an index range scan as history grows. Pattern deliberately mirrors `/api/daily-sales` so reviewer cognition transfers.

**Alternatives considered**:
- *SQL `jsonb` aggregation* — rejected: `items_json` is `Text`, not JSONB; would require column type change (non-additive).
- *Materialized daily summary table* — rejected: stored derived values as sole source of truth conflict with constitution I; premature at this scale.

---

## R6 — Empty / future dates

**Decision**: Endpoint always returns `200` with a complete payload shape; `has_sales` is `false` when the window contains zero closed orders (covers both empty past dates and future dates). Frontend renders the explicit "No sales recorded" empty state whenever `has_sales` is false, and never renders money fields for the not-yet-tracked modules at all (FR-004 / SC-004 / SC-006).

**Rationale**: Acceptance US1-4 requires future dates to yield an empty state **not an error**; returning zeros with a flag keeps the schema stable for the client while giving the UI the signal it needs to show no placeholder numbers (SC-006). Server-side date validation only rejects unparseable dates (`400`).

**Alternatives considered**:
- *400 on future dates* — rejected: violates US1-4 ("empty state rather than an error").
- *Omit numeric fields when empty* — rejected: unstable schema complicates the client for no gain; the flag is the display authority.

---

## R7 — Frontend structure

**Decision**: Rework `static/accountant.html` in place: date navigation (`<` / date input `max=today` / `>` / Today), refresh button (FR-009) re-fetching the current date via `API.get`, revenue stat cards + ranked top-items list gated on `has_sales`, four module sections (Purchases, Waste, Expenses, Staff Salary) each showing a "Not yet tracked" badge with no currency values, then the remaining planned-module cards (Inventory, Reports) kept from the current placeholder. Manager uses the identical page via the existing `/accountant` route (already allows `accountant` + `manager`).

**Rationale**: Spec is a view of the page that already exists; `app.js` `API.get` already handles 307→login and `formatCurrency` is the single currency formatter (single-currency assumption). No SSE needed — manual refresh is what FR-009 asks for. Reusing `.stat-card` / `.badge` / `.empty` / `.stats-row` keeps CSS changes near-zero.

**Alternatives considered**:
- *New `/finance` page + route* — rejected: `/accountant` already exists for exactly this audience with the right gate; a second route splits navigation.
- *Auto-refresh via SSE* — rejected: FR-009 asks for manual refresh; polling would add load for no specified value.

---

## R8 — Validation approach (constitution: financial features require verification)

**Decision**: quickstart.md defines (1) a scripted reconciliation check — for sampled dates, endpoint `total_revenue` must equal an independent SQL/ORM sum of `closed_orders.total_price` over the same Tehran window (SC-002), plus role-denial matrix (SC-003); (2) manual browser walkthrough covering date navigation, empty state, and not-yet-tracked sections (SC-004/005/006); (3) a midnight-boundary spot check (FR-003). Script uses the existing pattern: run against a temp SQLite `DATABASE_URL` locally or the VPS read-only — no new test framework added.

**Rationale**: Constitution Development Workflow requires verification steps for financial features; repo has no pytest and adding one is tooling scope beyond this feature's spec. Scripted checks cover the measurable identity/access SCs; the browser pass covers UI-state SCs that scripts can't see.

**Alternatives considered**:
- *Introduce pytest + fixtures now* — rejected: worthwhile later, but framework adoption should be its own decision, not smuggled into a dashboard spec.
