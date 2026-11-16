# Data Model: Daily Finance Dashboard

**Feature**: 001-daily-finance-dashboard | **Date**: 2026-09-22

This feature is **read-only** (FR-006): it introduces **no new tables, columns, or rows**. The only schema change is an additive index (listed under Source Records). All entities below are either existing records read verbatim or derived views that are never stored.

---

## Entities

### 1. Daily Finance View *(derived — never persisted)*

A read-only summary for one Tehran calendar date, assembled fresh on every request.

| Field | Type | Source / Rule |
|-------|------|---------------|
| `date` | `YYYY-MM-DD` | Requested date (defaults to today in `Asia/Tehran`). |
| `has_sales` | bool | `true` iff ≥1 `ClosedOrder` in the day window. Gates the UI between figures and the "No sales recorded" empty state (SC-006). |
| `total_revenue` | number | `Σ closed_orders.total_price` over the window — **authoritative**; FR-002/SC-002 identity: must equal the sum of that date's completed-sale records exactly. |
| `total_orders` | int | `count(*)` of `ClosedOrder` in the window. |
| `drink_revenue` | number | Σ (`price × quantity`) of window lines with `category == "drink"`, rounded once at response boundary. |
| `food_revenue` | number | Same for `category == "food"` (all non-drink categories fall here, matching existing reports). |
| `top_items[]` | list | Per distinct line `name`: `{name, quantity, revenue}` for the window; ranked by `quantity` desc, then `revenue` desc, then `name` asc. |
| `modules[]` | list | Exactly the four future modules, each `{key, title, status}` where `status` is the constant `"not_yet_tracked"` for this feature (FR-004). **No amount field exists in the shape at all** — structurally impossible to display money here (SC-004). |

**Validation rules**
- `date` must parse as strict `YYYY-MM-DD`, else `400`.
- Future dates are **valid** and return `has_sales: false` (US1-4: empty state, never an error).
- Access decided before any figure is assembled: session required, role ∈ {`accountant`, `manager`} (FR-005).

**State transitions**: none — the view is stateless and recomputed per request.

---

### 2. Completed Sale *(existing — source record, read-only)*

Existing entity `ClosedOrder` (`database.py`), table `closed_orders`:

| Field (existing) | Usage in this feature |
|------------------|----------------------|
| `id` | Not returned; used only for independent row counts. |
| `total_price` (Float) | Contribution to `total_revenue` / `total_orders`. |
| `items_json` (Text) | Parsed per row → category split + top items. Shape: `[{"name", "category", "quantity", "price"}, ...]` frozen **at close time** (line prices survive later menu edits). |
| `closed_at` (DateTime, naive UTC) | Window filter: `closed_at >= startUtc AND closed_at < endUtc` (half-open Tehran day, [research R1]). |
| `closed_by` (Text) | Not returned (not needed for v1 figures). |

**Schema change (additive only)**:
```sql
CREATE INDEX IF NOT EXISTS ix_closed_orders_closed_at ON closed_orders (closed_at);
```
- Executed from `init_db()` at process start (covers the existing production table).
- Model updated with `index=True` on `closed_at` so fresh `create_all` databases get it too.
- No column, type, or row is modified — satisfies the additive-schema mandate.

**Integrity invariants honored**
- Dashboard never writes, edits, or deletes sales (corrections stay in existing order/archive flows — spec assumption).
- Deletes via existing `DELETE /api/archive/{id}` (manager) automatically reduce future dashboard figures — spec edge case "always reports from current stored records" holds because nothing is cached.

---

### 3. Module Status *(derived constant — never persisted)*

| key | title | status (this feature) |
|-----|-------|----------------------|
| `purchases` | Purchases | `not_yet_tracked` |
| `waste` | Waste | `not_yet_tracked` |
| `expenses` | Expenses | `not_yet_tracked` |
| `payroll` | Staff Salary | `not_yet_tracked` |

Identical for every date (US2-2). Status becomes `"tracked"` only when the corresponding future spec ships its module — that spec will change this constant, not this dashboard's data path.

---

## Explicitly out of scope for this feature

| Thing | Where it belongs |
|-------|------------------|
| `ledger_entries` table (append-only money backbone) | First Phase-B writing spec — [research R4] records the deferral decision |
| Purchases / Waste / Expenses / Payroll record tables | Their own specs under `specs/` |
| COGS / inventory valuation / costing method | Phase C specs (constitution V decision pending there) |
| Changing UTC-day behavior of `/api/daily-sales`, `/api/stats`, `/api/staff-stats/*` | Follow-up spec (FR-008 forbids touching them here — [research R1]) |
| Stored per-day summary/materialized figures | Forbidden outright (constitution I: derived values are never stored as source of truth) |
