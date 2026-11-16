# Feature Specification: Daily Finance Dashboard

**Feature Branch**: `001-daily-finance-dashboard`

**Created**: 2026-09-22

**Status**: Draft

**Input**: User description: "Daily financial dashboard for the accountant — see the cafe's revenue for any day from completed sales, with sections for Purchases, Waste, Expenses, and Staff Salary that show they are not yet tracked until those modules are built."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Review a day's revenue (Priority: P1)

The accountant opens the dashboard and immediately sees today's financial picture: total revenue from completed sales, number of orders closed, the drink/food revenue split, and the best-selling items with their quantities and revenue. The accountant can move to any previous day (or forward to any day up to today) and see the same breakdown for that date.

**Why this priority**: Revenue review is the core value of an accountant role. Without it the dashboard delivers nothing; every later financial feature builds on this same daily view.

**Independent Test**: Log in as accountant, open the dashboard, confirm today's totals match the sales archive for today; switch to a past date with known sales and confirm totals match that date.

**Acceptance Scenarios**:

1. **Given** the cafe has closed sales today, **When** the accountant opens the dashboard, **Then** total revenue, order count, drink/food split, and top items for today are displayed.
2. **Given** the accountant is viewing today, **When** they select a past date that has closed sales, **Then** all figures update to that date's values.
3. **Given** a date is selected, **When** the displayed total revenue is compared with the sum of that date's completed sales, **Then** the two numbers are identical.
4. **Given** the dashboard is open, **When** the accountant selects a future date, **Then** the dashboard shows an empty state rather than an error.

---

### User Story 2 - See which financial modules are not yet available (Priority: P2)

Sections for Purchases, Waste, Expenses, and Staff Salary appear on the dashboard showing a clear "not yet tracked" status instead of a money figure, so the accountant knows these areas exist but carry no data yet — and never mistakes an unbuilt module for a real zero.

**Why this priority**: Prevents false financial readings (showing 0 purchases when purchases are simply not recorded would misstate the business) and sets expectations for the modules to come.

**Independent Test**: Open the dashboard as accountant and confirm each future-module section states it is not yet tracked and shows no currency amount.

**Acceptance Scenarios**:

1. **Given** the dashboard is open, **When** the accountant views the Purchases, Waste, Expenses, or Staff Salary sections, **Then** each shows a "not yet tracked" status and no monetary value.
2. **Given** a date is selected, **When** the accountant compares the future-module sections across two different dates, **Then** both dates show the same "not yet tracked" status.

---

### User Story 3 - Manager oversight of the same dashboard (Priority: P3)

The manager can open the same dashboard and see exactly what the accountant sees, for any date, without being able to alter the figures.

**Why this priority**: Oversight is required for trust but does not add new capability; the accountant view alone already delivers the feature's value.

**Independent Test**: Log in as manager, open the dashboard, confirm the figures match what the accountant sees for the same date; confirm every other staff role is refused access.

**Acceptance Scenarios**:

1. **Given** a manager session, **When** the manager opens the dashboard, **Then** the same figures shown to the accountant for that date are displayed.
2. **Given** sessions for waiter, barista, kitchen, or cashier, **When** any of them attempts to open the dashboard, **Then** access is denied.
3. **Given** no session, **When** a visitor attempts to open the dashboard, **Then** they are redirected to the login screen and see no figures.

---

### Edge Cases

- A date with no completed sales shows a clear empty state ("no sales recorded") instead of broken or missing figures.
- Sales completed around midnight belong to the cafe's local calendar day, not the server's day; the day boundary is the cafe's local day.
- If completed sales records for a date are removed by a manager, the dashboard for that date reflects the removal (the dashboard always reports from current stored records).
- A very busy day (several hundred orders) must still display correctly with no truncated or rounded-away totals.
- If sales data is temporarily unavailable, the dashboard shows a clear error with a retry, never partial figures presented as complete.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The dashboard MUST display, for a selected date: total revenue from completed sales, number of completed orders, revenue split between drinks and food, and a ranked list of top-selling items with quantity and revenue.
- **FR-002**: The dashboard MUST default to today's local date and MUST allow navigation to any past date and any date up to today.
- **FR-003**: The dashboard MUST define a "day" as the cafe's local calendar day (cafeteria operating timezone), including for midnight-boundary sales.
- **FR-004**: The dashboard MUST show Purchases, Waste, Expenses, and Staff Salary sections with an explicit "not yet tracked" status and MUST NOT display any monetary amount for those sections until their modules exist.
- **FR-005**: Access MUST be limited to the accountant and manager roles, enforced before any figure is returned.
- **FR-006**: The dashboard MUST be read-only: it MUST NOT allow creation, editing, or deletion of any financial record.
- **FR-007**: Revenue figures MUST be derived from stored completed-sales records so that the displayed total always equals the sum of those records for the selected date.
- **FR-008**: The dashboard MUST NOT change the behavior or output of any existing report used by other roles.
- **FR-009**: The dashboard MUST provide a manual refresh so the accountant can pull the latest figures without reloading the whole application.

### Key Entities

- **Daily Finance View**: A read-only summary for one calendar date, composed of revenue totals, order count, category split, top items, and per-module tracking statuses. It is derived, not stored as an independent record.
- **Completed Sale**: The existing record of a closed, paid order (date/time, items, prices, totals) — the source of all revenue figures.
- **Module Status**: The tracking state of a financial module ("tracked" or "not yet tracked") for a given date.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The accountant sees the selected day's complete figures within 3 seconds of choosing the date on a normal cafe workload (up to 500 completed orders per day).
- **SC-002**: Displayed daily revenue matches the sum of that day's completed sales with zero discrepancy in 100% of reconciliation checks across sampled dates.
- **SC-003**: 100% of dashboard opens by the accountant or manager succeed, and 100% of attempts by every other role or by visitors are denied.
- **SC-004**: 0 monetary amounts are ever displayed in the Purchases, Waste, Expenses, or Staff Salary sections before those modules exist.
- **SC-005**: The accountant can move from today to any historical date and confirm correct figures in under 3 interactions.
- **SC-006**: On an empty date, 100% of visits show an explicit "no sales recorded" state with no error messages and no placeholder numbers.

## Assumptions

- Day boundaries use the cafe's local timezone (Asia/Tehran), consistent with how staff already read times in the application; the underlying record timestamps are not modified.
- Revenue comes only from sales completed through this system; manual or off-system sales are out of scope for v1.
- The dashboard is read-only; corrections to underlying sales happen through existing order/archive workflows, not from this screen.
- "Not yet tracked" sections are placeholders only — they reserve space for the future Purchases, Waste, Expenses, and Staff Salary modules and perform no calculations.
- Currency is displayed in the cafe's existing single currency and format; multi-currency support is out of scope.
- Existing manager and cashier reports continue to work unchanged; this dashboard is additive.
- Access control reuses the cafe's existing staff login; no new login method is introduced.
