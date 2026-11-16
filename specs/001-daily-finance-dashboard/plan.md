# Implementation Plan: Daily Finance Dashboard

**Branch**: `001-daily-finance-dashboard` | **Date**: 2026-09-22 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-daily-finance-dashboard/spec.md`

## Summary

Give the accountant (and manager) a read-only daily finance view: revenue totals, order count, drink/food split, and ranked top items for any date up to today, computed live from stored `closed_orders` records using the cafe's local day boundary (Asia/Tehran), plus explicit "not yet tracked" sections for Purchases, Waste, Expenses, and Staff Salary. Technically this adds one role-gated JSON endpoint (`GET /api/finance/dashboard`) and reworks the existing `/accountant` placeholder page into the dashboard — no schema rewrites, no changes to any existing report or operational flow.

## Technical Context

**Language/Version**: Python 3.12 (VPS runs Ubuntu 24.04; `zoneinfo` from stdlib)

**Primary Dependencies**: FastAPI 0.115.0, SQLAlchemy 2.0.35, uvicorn 0.30.6 (existing `requirements.txt` unchanged); frontend is static HTML/JS served by the app (`static/accountant.html`, `static/app.js`)

**Storage**: PostgreSQL 16 (`closed_orders` is the source of truth for completed sales; `items_json` text column holds per-line `{name, category, quantity, price}`). One additive index on `closed_orders.closed_at`. No new tables.

**Testing**: No test framework in repo (no pytest). Validation = scripted reconciliation checks (stdlib, pattern of previous `verify_auth.py` runs) + manual browser walkthrough per [quickstart.md](./quickstart.md). Contract: [contracts/finance-dashboard-api.md](./contracts/finance-dashboard-api.md).

**Target Platform**: Linux server (VPS 95.182.96.250, nginx TLS, systemd `cafe.service`); browsers: existing staff desktops

**Project Type**: Web service (FastAPI + static frontend), single project

**Performance Goals**: SC-001 — dashboard payload for a day of ≤500 closed orders returned within 3 seconds (target: single indexed range query + in-process aggregation, well under 100ms at that scale)

**Constraints**: Read-only endpoint (FR-006); server-side role gate `accountant`+`manager` only (FR-005); must not alter output of `/api/daily-sales`, `/api/stats`, `/api/staff-stats/*`, archive, or any operational endpoint (FR-008); amounts are raw float numbers in the cafe's single existing currency, rounded only at the response boundary (constitution I); stored timestamps stay naive UTC, day windows computed at the display boundary (constitution: Additional Constraints)

**Scale/Scope**: 6 roles, ~78 menu items, ~500 closed orders/day worst case; 1 new endpoint, 1 page reworked, 2 source files touched (`main.py`, `static/accountant.html`) + 1 model/index touch (`database.py`); total code change target < ~300 lines

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | Status | Evidence |
|---|-----------|--------|----------|
| I | Financial Data Integrity | PASS | Read-only view (FR-006) — no money events created, so no `created_by`/`created_at` obligations triggered by this feature; all figures derived from stored `closed_orders` (which already record `closed_at`/`closed_by`) (FR-007); rounding happens only when building the JSON response, never persisted; nothing edited or deleted. |
| II | Role Separation / Least Privilege | PASS | New endpoint declares `require_auth(["accountant", "manager"])` — enforced server-side before any figure is returned (FR-005); page route `/accountant` already gated the same way; operational roles get 403, anonymous gets 307→login; no new auth mechanism, no `RolePin`/session changes. |
| III | Spec-Before-Code | PASS | Spec exists at `specs/001-daily-finance-dashboard/spec.md` with actors, inputs, outputs, measurable SCs; this plan states the backward-compatibility boundary explicitly (FR-008: zero changes to existing endpoints/pages/data). |
| IV | Append-Only Ledger | PASS (deferred by design) | This feature creates **no new money events** — it only reads existing completed-sale records, which already are the source records. The `ledger_entries` backbone is introduced by the next money-writing spec (purchases/waste/expenses/payroll, Phase B) where it can be specified with its write path; creating an unused ledger table here would be schema without a spec'd behavior. Justified, not a violation — see [research.md](./research.md) R4. |
| V | Inventory & Cost Traced to Money | PASS (N/A) | Feature touches no inventory movements, valuations, or cost logic; `inventory.html`/`InventoryItem` untouched. |
| Add. | Stack fixed / additive schema / existing behavior unchanged / consistent currency & UTC timestamps | PASS | Reuses FastAPI + SQLAlchemy + static JS; only additive DDL (`CREATE INDEX IF NOT EXISTS` on `closed_orders.closed_at`); no existing endpoint, page, or column modified; single existing currency formatted by existing `formatCurrency`; `closed_at` stays naive UTC — Asia/Tehran is applied only when computing the query window. |

**Gate result: PASS — no violations, Complexity Tracking table stays empty.**

## Project Structure

### Documentation (this feature)

```text
specs/001-daily-finance-dashboard/
├── plan.md              # This file (/speckit.plan output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── finance-dashboard-api.md   # Phase 1 output
├── checklists/
│   └── requirements.md  # (existing, 16/16 pass)
├── spec.md              # (existing)
└── tasks.md             # Phase 2 output (/speckit.tasks — NOT created here)
```

### Source Code (repository root)

```text
cafe-order-router/
├── main.py                      # EDIT: +GET /api/finance/dashboard, +tehran-day window helper
├── database.py                  # EDIT: index=True on ClosedOrder.closed_at; init_db() creates index on existing tables
├── static/
│   ├── accountant.html          # EDIT: placeholder → daily dashboard (date nav, revenue, top items, 4 module sections, refresh)
│   ├── app.js                   # NO CHANGE (reuse API helpers + formatCurrency)
│   ├── style.css                # EDIT ONLY IF NEEDED: prefer existing .stat-card/.badge/.empty/.stats-row classes
│   └── manager.html             # EDIT: add nav link to /accountant (US3 oversight entry point)
├── (all other routes, seed.py, reports, exports)  # NO CHANGE — FR-008
```

**Structure Decision**: Single-project layout as it already exists. The endpoint lives in `main.py` beside the other finance-adjacent endpoints (`/api/daily-sales`, `/api/stats`) rather than a new package — the codebase is deliberately single-module and a split would be structure without benefit. Frontend work is confined to the existing accountant page, plus one navigation link on the manager page so the oversight audience (US3) can reach the dashboard without a raw URL.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|--------------------------------------|
| _(none — Constitution Check passed)_ | | |
