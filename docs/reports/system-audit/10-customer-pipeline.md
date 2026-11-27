# 10. Customer module and project pipeline

**Plan:** `docs/plans/docx_content.txt` (May 2026, 7 phases): customer creation, payment processing, cross-department
project routing, the coverage checker, and the dynamic form builder used by customers.

| Phase | Status | Evidence |
|---|---|---|
| 1 Migrations and seed | **Done** | `customers/models.py`; `projects.customer_id` (0065) |
| 2 Dynamic form backend | **Done**, shared with section 11 | `customers/router.py` `/schemas…`, `/fields…` |
| 3 Customer APIs | **Done** | 18 routes: list, create, get, fields, import, export, tasks |
| 4 Pipeline advancement and approvals | **Done** | `pipeline_service.py` (section 9) |
| 5 Frontend | **Done** | `pages/customers/CustomersPage.tsx` |
| 6 Coverage checker and external app integrations | **Done** | Coverage check in `customers/router.py` and the page; `external_router.py` (`/payment-confirm`) |
| 7 Security, testing, deployment | **Partial** | No customer tests (below) |

## Findings

1. **CU-1 (high): the customer module has no tests.** It's 2,154 lines and 18 routes, including **payment
   confirmation from an external source**, import and export. Nothing tests them beyond the 6.1 tenant sweep's
   isolation probes. A regression in payment handling would go unseen.
2. **CU-2 (medium): `/payment-confirm` is the one external write path into OpSyn's commercial data.** Its
   authentication, idempotency and replay protection need a dedicated review and tests. This audit didn't verify
   them beyond reading that the route exists.
