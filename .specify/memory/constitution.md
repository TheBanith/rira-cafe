# Rira Cafe Management System Constitution

## Core Principles

### I. Financial Data Integrity (NON-NEGOTIABLE)

All financial records MUST be traceable and auditable.

- Every money event MUST record who entered it and when (`created_by`, `created_at`).
- Recorded financial history MUST NOT be silently edited or deleted. Corrections MUST be recorded as reversal/adjustment entries that reference the original entry.
- Derived values (totals, margins, balances, cost of goods) MUST be computed from stored records, never stored as the sole source of truth.
- Money amounts MUST use a consistent numeric representation across the system and MUST be rounded only at defined display/reporting boundaries.

Rationale: Accounting data is the legal and operational record of the business. Silent mutations destroy trust and make reconciliation impossible.

### II. Role Separation and Least Privilege

Access MUST be enforced on the server, not only in the UI.

- Every new page and API endpoint MUST declare an explicit allowed-role set; unauthenticated or unauthorized access MUST be rejected server-side.
- The `accountant` role owns finance data entry and financial reporting. Operational roles (waiter, barista, kitchen, cashier) MUST NOT gain finance write access.
- The `manager` role retains oversight access. Any expansion or reduction of a role's permissions MUST be explicitly documented in the feature specification.
- New roles MUST be added through the existing `RolePin` mechanism and the existing session model; no parallel auth system may be introduced.

Rationale: The system now handles payroll, purchases, and expenses. Weak or UI-only authorization would let operational staff alter financial records.

### III. Spec-Before-Code for Financial Features

Every change that touches money, inventory value, or reporting MUST go through the Spec Kit workflow.

- A feature MUST NOT be implemented until its specification and plan exist under `specs/`.
- The specification MUST state for each requirement: the actor, the inputs, the recorded output, and the measurable success criterion.
- Backward compatibility boundaries MUST be stated explicitly (existing endpoints, pages, and data must keep working).

Rationale: Financial logic is easy to get subtly wrong; written contracts keep scope honest and reviews meaningful.

### IV. Append-Only Ledger as the Financial Backbone

Financial events MUST be represented as append-only ledger entries.

- Each ledger entry MUST capture: event type, amount, direction (in/out), category, timestamp, actor, and a reference to its source record.
- Area-specific records (purchases, waste, expenses, payroll) MUST reference their corresponding ledger entry rather than redefining money movement.
- Reports MUST be derivable from the ledger plus source records; no report may require data that cannot be reconstructed.

Rationale: A single ledger makes totals, audits, and future reporting consistent instead of scattering accounting logic across features.

### V. Inventory and Cost Traced to Money

Inventory quantity changes MUST have an accounting consequence.

- Receiving stock, waste, and sales consumption MUST each be recorded as inventory movements with cost impact.
- Inventory valuation MUST use a single, documented costing method across the system.
- Stock quantities MUST NOT be adjusted without a corresponding documented reason.

Rationale: Untracked stock changes silently corrupt margin and cost-of-goods figures.

## Additional Constraints

- Technology stack is fixed to the existing application: FastAPI, SQLAlchemy, PostgreSQL, static HTML/CSS/JS served by the app. New features MUST reuse these rather than introducing a parallel stack.
- Database schema changes MUST be additive and MUST NOT drop or rewrite existing production columns or tables without an explicit, documented migration and rollback plan.
- Existing operational behavior (ordering, kitchen, barista, cashier, archive, PIN login) MUST remain working and unchanged unless the feature specification explicitly says otherwise.
- Currency amounts are stored as numbers in the cafe's existing currency; features MUST NOT assume a different currency or introduce mixed-currency handling unless specified.
- All timestamps MUST be stored and compared consistently (UTC) and converted only at the display boundary.

## Development Workflow

- Change flow: `/speckit.specify` → `/speckit.clarify` (when ambiguous) → `/speckit.plan` → `/speckit.tasks` → `/speckit.analyze` → `/speckit.implement` → `/speckit.converge`.
- Each feature MUST live in its own directory under `specs/` and MUST be independently reviewable.
- Financial features MUST include verification steps (manual reconciliation walkthrough or automated checks) before being considered done.
- Any deviation from these principles MUST be justified in the plan and approved by the project owner.

## Governance

- This constitution supersedes ad-hoc practices for this repository.
- Amendments require: a written amendment, the version bump rationale, and the project owner's approval before merge.
- Versioning follows semantic versioning: MAJOR for incompatible governance changes, MINOR for new or materially expanded principles, PATCH for clarifications.
- Every specification and plan MUST be checked against this constitution; unresolved conflicts block implementation.

**Version**: 1.0.0 | **Ratified**: 2026-09-22 | **Last Amended**: 2026-09-22