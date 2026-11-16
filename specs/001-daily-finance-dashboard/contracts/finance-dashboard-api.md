# Contract: Finance Dashboard API

**Feature**: 001-daily-finance-dashboard | **Date**: 2026-09-22

Single new external interface for this feature. All other endpoints are unchanged (FR-008).

---

## `GET /api/finance/dashboard`

Read-only daily finance summary for the accountant dashboard.

### Authorization

| Condition | Result |
|-----------|--------|
| No `session_token` cookie / expired | `307 Moved Permanently`, `Location: /` (existing `require_auth` behavior) |
| Role ∉ {`accountant`, `manager`} | `403` `{"detail": "Access denied"}` |
| Role ∈ {`accountant`, `manager`} | `200` (checked **before** any figure is computed — FR-005) |

Allowed roles: **accountant, manager** only. Waiter, barista, kitchen, cashier → 403.

### Request

```
GET /api/finance/dashboard?date=2026-09-22
```

| Param | Type | Required | Rules |
|-------|------|----------|-------|
| `date` | `YYYY-MM-DD` | no | Default: today in `Asia/Tehran`. Strict calendar date; unparseable → `400 {"detail": "Invalid date, expected YYYY-MM-DD"}`. Future dates are **allowed** and return the empty payload (US1-4). |

No request body. No write side effects (FR-006).

### Success response — `200 application/json`

```json
{
  "date": "2026-09-22",
  "has_sales": true,
  "total_revenue": 4821500.0,
  "total_orders": 143,
  "drink_revenue": 2987000.0,
  "food_revenue": 1834500.0,
  "top_items": [
    { "name": "Latte",        "quantity": 86, "revenue": 20640.0 },
    { "name": "Chicken Steak","quantity": 31, "revenue": 45880.0 }
  ],
  "modules": [
    { "key": "purchases", "title": "Purchases",     "status": "not_yet_tracked" },
    { "key": "waste",     "title": "Waste",         "status": "not_yet_tracked" },
    { "key": "expenses",  "title": "Expenses",      "status": "not_yet_tracked" },
    { "key": "payroll",   "title": "Staff Salary",  "status": "not_yet_tracked" }
  ]
}
```

**Field semantics**

| Field | Type | Guarantee |
|-------|------|-----------|
| `date` | string | Echo of the resolved requested date. |
| `has_sales` | bool | `false` ⇒ zero closed orders in window (empty past date **or** future date). UI must show the empty state and must not render revenue figures as meaningful numbers (SC-006). |
| `total_revenue` | number | **Identity (FR-007/SC-002)**: exactly equals `SUM(closed_orders.total_price)` over the Tehran day window. When `has_sales` is `false`, `0`. |
| `total_orders` | int | Count of closed orders in window. |
| `drink_revenue` / `food_revenue` | number | Line sums by `items_json[].category` (`"drink"` vs all else), rounded to 2 decimals **once** in this response. |
| `top_items` | array | Every item sold that day, ranked qty desc → revenue desc → name asc; `revenue = Σ(price × quantity)` rounded to 2 dp. Empty array when `has_sales` is `false`. **Not capped** — client limits display (≤78 menu items max). |
| `modules` | array | Always exactly these 4 entries, always `not_yet_tracked` in this feature. **No amount field exists** (FR-004/SC-004) — a conforming client has nothing to render as money here. |

Empty / future date response:

```json
{
  "date": "2027-01-01",
  "has_sales": false,
  "total_revenue": 0,
  "total_orders": 0,
  "drink_revenue": 0,
  "food_revenue": 0,
  "top_items": [],
  "modules": [ "...same four..." ]
}
```

### Error responses

| Status | Body | When |
|--------|------|------|
| `307` | redirect `Location: /` | Not logged in (never leaks figures) |
| `403` | `{"detail": "Access denied"}` | Logged in as any non-allowed role |
| `400` | `{"detail": "Invalid date, expected YYYY-MM-DD"}` | `date` present but not a valid `YYYY-MM-DD` calendar date |

### Behavioral guarantees (testable)

- **G1 (SC-002)**: For any valid date, `total_revenue` equals an independent `SUM(total_price)` over `[tehran_day_start_utc, +24h)` — zero discrepancy.
- **G2 (SC-003)**: 100% of accountant/manager requests succeed; 100% of other-role requests → 403; 100% of anonymous requests → 307 with no figures.
- **G3 (FR-003)**: A sale with `closed_at` in `[20:30 UTC, 24:00 UTC)` of day D belongs to Tehran date D, not D+1.
- **G4 (SC-004)**: Response JSON for `modules[]` contains no numeric value fields, by schema.
- **G5 (FR-008)**: `/api/daily-sales`, `/api/stats`, `/api/staff-stats/*`, `/api/archive*`, and all order endpoints return byte-identical shapes to before this feature.
- **G6 (FR-009)**: The dashboard page exposes a refresh control that re-issues this GET for the selected date without a full page reload.
- **G7**: On any failed fetch (network error or non-200), the page shows an error state with a retry action and does not display stale figures as current (edge case: unavailable data must never appear as complete).

---

## Page route (context, unchanged)

`GET /accountant` → `static/accountant.html`, gated `require_auth(["accountant", "manager"])` — already live; this feature only reworks the page's contents. Manager reaches the identical view through this same route (P3).
