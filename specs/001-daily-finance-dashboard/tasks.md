# Tasks: Daily Finance Dashboard

**Input**: Design documents from `/specs/001-daily-finance-dashboard/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/finance-dashboard-api.md, quickstart.md (all present)

**Tests**: NOT requested by the specification (no TDD tasks generated). Verification is the constitution-required scripted reconciliation + manual walkthrough defined in [quickstart.md](./quickstart.md) — executed in the Polish phase.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

Single project at repository root (per plan.md): backend = `main.py`, `database.py`; frontend = `static/*`. Feature docs live under `specs/001-daily-finance-dashboard/`.

---

## Phase 1: Setup

**Purpose**: Confirm a clean baseline before touching code

- [ ] T001 Boot the app locally from `main.py` (`uvicorn main:app --port 8000` with a temp `DATABASE_URL` SQLite file) and confirm `GET /api/menu` returns 200 — record this as the pre-change baseline in the Notes section at the bottom of this file (procedure: `specs/001-daily-finance-dashboard/quickstart.md`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared data-path pieces every story relies on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T002 [P] Add the additive index: set `index=True` on `ClosedOrder.closed_at` in `database.py` AND execute `CREATE INDEX IF NOT EXISTS ix_closed_orders_closed_at ON closed_orders (closed_at);` inside `init_db()` in `database.py` (covers the existing production table; per `data-model.md` — no column/table may be modified)
- [ ] T003 [P] Add `TEHRAN = ZoneInfo("Asia/Tehran")` and `tehran_day_window_utc(d: date) -> tuple[datetime, datetime]` helper returning the half-open naive-UTC window `[start, start+24h)` for a Tehran calendar date, in `main.py` (exact algorithm in `research.md` R1)

**Checkpoint**: Foundation ready — user story implementation can now begin

---

## Phase 3: User Story 1 - Review a day's revenue (Priority: P1) 🎯 MVP

**Goal**: Accountant sees today's (or any past date's) revenue total, order count, drink/food split, and ranked top items — derived from stored completed sales, on the cafe's local day

**Independent Test**: Log in as accountant → `/accountant`: figures for today match the sales archive; switch to a past date with known sales → figures match that date; future/empty date → "No sales recorded" state, no error (spec US1 acceptance scenarios 1–4; quickstart §4)

### Implementation for User Story 1

- [ ] T004 [US1] Implement `GET /api/finance/dashboard` in `main.py` per `contracts/finance-dashboard-api.md`: gate with `require_auth(["accountant", "manager"])` **before computing any figure**; `date` param default = today in Asia/Tehran, strict `YYYY-MM-DD` else `400 {"detail": "Invalid date, expected YYYY-MM-DD"}`, future dates allowed; query `closed_orders` over `tehran_day_window_utc(d)` with `closed_at >= start AND closed_at < end`; compute `total_revenue` = exact `SUM(total_price)` ("displayed daily revenue matches the sum of that day's completed sales" — FR-007), `total_orders`, `drink_revenue`/`food_revenue` from `items_json[].category`, `top_items` ranked qty desc → revenue desc → name asc (**not capped**), `has_sales` = false iff zero rows, `modules` = the four `{"key","title","status":"not_yet_tracked"}` entries with **no amount field**; round only in this response (depends: T002, T003)
- [ ] T005 [P] [US1] Rework `static/accountant.html`: replace the `/api/daily-sales` `loadStats` usage with fetches of the new endpoint; add date navigation (`<` button, `<input type="date">` with `max` = today, `>` button disabled at today, Today button) that re-fetches on change (`/api/daily-sales` itself must NOT be modified anywhere — FR-008) (parallel with T004: different files, code against the contract)
- [ ] T006 [US1] Render the revenue view in `static/accountant.html`: four stat cards (revenue / orders / drinks / food via existing `formatCurrency`) + ranked top-items list, shown only when `has_sales` is true; when false render the existing `.empty` pattern with explicit "No sales recorded" text and **no money figures** (SC-006). Also handle fetch failure: if the request errors or returns non-200, show a clear error state with a **Retry** control that re-issues the same request, and never leave figures from a previously loaded date visible under a newly selected date (spec edge case: "never partial figures presented as complete") (depends: T005)
- [ ] T007 [US1] Add a Refresh control in `static/accountant.html` that re-issues `GET /api/finance/dashboard?date=<selected>` for the current date without a full page reload (FR-009 / contract G6) (depends: T006)

**Checkpoint**: US1 fully functional — accountant daily revenue review works end-to-end (quickstart §2, §4 rows 1–4, 6)

---

## Phase 4: User Story 2 - See which financial modules are not yet available (Priority: P2)

**Goal**: Purchases, Waste, Expenses, and Staff Salary sections show an explicit "not yet tracked" status and never a money figure

**Independent Test**: Open dashboard as accountant → each of the four sections states "Not yet tracked" with zero currency values; compare two dates → identical status (spec US2 acceptance scenarios 1–2; quickstart §4 row 5)

### Implementation for User Story 2

- [ ] T008 [US2] In `static/accountant.html`, render the four module sections from the endpoint's `modules[]` array (Purchases, Waste, Expenses, Staff Salary), each showing the existing `.badge` with text "Not yet tracked"; the markup for these sections must contain no element that receives a monetary value — status comes from `status` field only (FR-004, SC-004, data-model "Module Status") (depends: T004 for `modules[]`, T005 for page structure)
- [ ] T009 [US2] Tidy the remaining placeholder module list in `static/accountant.html`: keep Inventory and Reports as non-monetary "Planned" cards, remove the now-duplicate Sales card (the revenue section is the sales view), and ensure no placeholder card ever renders a currency amount (depends: T008 — same file)

**Checkpoint**: US2 complete — no monetary amounts are structurally possible in the four future-module sections on any date

---

## Phase 5: User Story 3 - Manager oversight of the same dashboard (Priority: P3)

**Goal**: Manager sees exactly what the accountant sees, from the same page, and every other role is refused

**Independent Test**: Log in as manager → open dashboard → identical figures for the same date; sessions for waiter/barista/kitchen/cashier → access denied; anonymous → redirected to login with no figures (spec US3 acceptance scenarios 1–3; quickstart §1)

### Implementation for User Story 3

- [ ] T010 [P] [US3] Add a dashboard entry point for the manager in `static/manager.html` (header/nav link or button to `/accountant`, labeled e.g. "Finance Dashboard") — the route already allows `accountant`+`manager` in `main.py`, and `rolePages.manager` in `static/index.html` still routes managers to `/manager` after PIN login (no change needed in `index.html`) (file-independent of US1/US2 page work → parallel)
- [ ] T011 [US3] Verify the access matrix end-to-end per `quickstart.md` §1: accountant → 200, manager → 200 with **same figures for the same date**, waiter/barista/kitchen/cashier → 403 on `GET /api/finance/dashboard` and on `/accountant`, anonymous → 307 with no figures; fix any gap found in `main.py` route/endpoint gates only (depends: T004, T010)

**Checkpoint**: All three stories independently functional

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Constitution-mandated financial verification, regression safety, delivery

- [ ] T012 [P] Create `specs/001-daily-finance-dashboard/validate_dashboard.py` (stdlib only, previous `verify_auth.py` pattern): for sampled dates assert endpoint `total_revenue` == independent `SUM(total_price)` over the same Tehran window (SC-002/G1), `total_orders` == row count, `modules[]` has exactly 4 entries all `not_yet_tracked` and contains no numeric amount fields (G4), plus role-denial checks (G2) — run it against a local temp `DATABASE_URL` and, if approved, the VPS
- [ ] T013 [P] Execute the full `specs/001-daily-finance-dashboard/quickstart.md` validation (all 5 sections incl. midnight-boundary G3 spot check, browser walkthrough, SC-001 performance row) and record results
- [ ] T014 Run regression checks (quickstart §5 / FR-008): public menu 200, `/api/stats` anon 307, cashier close flow works, archive read works, prior 78-check auth matrix still green, and `/api/daily-sales` + `/api/stats` + `/api/staff-stats/*` response shapes byte-identical to pre-change baseline (T001)
- [ ] T015 Deploy to the VPS **with owner approval**: upload changed `main.py`, `database.py`, `static/accountant.html`, `static/manager.html` (+ `static/style.css` only if touched) to `/opt/cafe-order-router`, `systemctl restart cafe`, then external verify over `https://rira.leroi.lol` per quickstart §1 and §4 (depends: T012–T014 green)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies
- **Foundational (Phase 2)**: Depends on Setup — **BLOCKS all user stories**
- **US1 (Phase 3)**: Depends on Phase 2 (T002+T003)
- **US2 (Phase 4)**: Depends on US1's page structure + endpoint `modules[]` field (T004, T005) — practical order US1 → US2
- **US3 (Phase 5)**: T010 has **no story dependencies** (can be done any time after Phase 2 — or even alongside US1); T011 needs T004
- **Polish (Phase 6)**: Depends on all desired stories complete; T015 last

### User Story Dependencies

- **US1 (P1)**: After Foundational only — no dependencies on other stories
- **US2 (P2)**: Renders onto the US1 page; independently testable once US1 ships (sections alone prove US2)
- **US3 (P3)**: Endpoint-level access control ships inside T004 (US1); T010 link is independent; full-story test needs T004

### Within Each Story

- Backend contract implementation before frontend consumption
- Page structure before rendered sections
- Story complete before moving to next priority (P1 → P2 → P3)

### Parallel Opportunities

- **T002 ∥ T003** (different files, Phase 2)
- **T004 ∥ T005** (main.py ∥ static/accountant.html — both code against `contracts/finance-dashboard-api.md`)
- **T010** anytime after Phase 2 (static/manager.html, zero deps)
- **T012 ∥ T013 ∥ T014** are separable verification streams (T013's browser pass may follow T012's script)

---

## Parallel Example: User Story 1

```text
Launch together after Phase 2:
  Task T004: "Implement GET /api/finance/dashboard in main.py per contracts/finance-dashboard-api.md"
  Task T005: "Rework static/accountant.html date navigation + fetch skeleton per contracts/finance-dashboard-api.md"
Then sequential on the frontend: T006 (render) → T007 (refresh)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: T001 baseline
2. Phase 2: T002 + T003 (parallel) — foundation
3. Phase 3: T004 ∥ T005 → T006 → T007
4. **STOP and VALIDATE**: accountant sees correct daily revenue (quickstart §2 reconciliation is the financial gate — any discrepancy blocks completion)
5. Deploy/demo if owner approves (T015)

### Incremental Delivery

1. Setup + Foundational → foundation ready
2. US1 → validate → deploy (MVP: the dashboard's core value)
3. US2 → validate → deploy (false-zero protection for future modules)
4. US3 → validate → deploy (oversight + denial proof)
5. Polish verification runs continuously; T015 ships the approved increment

### Parallel Team Strategy

With multiple developers: everyone completes Phase 1–2 together; then Dev A: US1, Dev B: T010 (US3 link) + US2 draft against the contract, Dev C: T012 validator script — all in separate files.

---

## Notes

**Baseline (T001)**: _(record result here after running — e.g., "2026-09-22: app boots, GET /api/menu 200, auth matrix green")_

- [P] tasks = different files, no dependencies
- [Story] labels map tasks to spec user stories for traceability
- **Do not modify**: `/api/daily-sales`, `/api/stats`, `/api/staff-stats/*`, archive endpoints, `seed.py`, order lifecycle, role/PIN logic (FR-008 + constitution Additional Constraints)
- `ledger_entries` is **out of scope** for this feature (research R4) — do not create it here
- Currency stays raw float numbers formatted only by existing `formatCurrency`; no new currency logic
- Stop at any checkpoint to validate a story independently
- Commit after each task or logical group (repo-root git; stage only intended files)
