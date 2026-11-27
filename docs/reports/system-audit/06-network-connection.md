# 6. Network connection and core allocation

**Plan:** `docs/plans/NETWORK_CONNECTION_IMPLEMENTATION.md` (2026-11-20). It extends the virtual cabinet's guided
connection. It has six sections, each with a behavioural test, and the plan requires the release acceptance scenario
as a gate.

**Session:** offline. Code is in main: `network/connection_work.py`, migration 0139, `AddConnectionForm.tsx`, and
`POST /network/connections/preview` and `/confirm`.

| § | Section | Implemented | Its behavioural test |
|---|---|---|---|
| 1 | Connection form: search, direction, cable, buffer, core, endpoint ports; ONU without a cable allowed, a closure without one refused | **Yes** | **Partial:** `connection-allocation.e2e.ts` covers both ends and the saved core after a reload. Not covered: the "is fed by / feeds" switch, clearing incompatible choices, the cableless ONU allowed and closure refused |
| 2 | Cable eligibility and reuse: counts, unavailable reasons, reuse of a span with capacity left | **Yes** | **Missing:** no test of the 8-used / 2-reserved / 2-free span, reuse, or blocking of the last core |
| 3 | Two-ended allocation: far-end substitution, patch requirements, preview writes nothing | **Yes** | **Partial:** `test_fibre_paths_db.py::test_guided_connection_saves_the_two_ends_and_rolls_back_a_partial_write` covers saving both ends and rollback. Not covered: substitution around occupied far-end trays, "preview creates no claims", a withheld patch blocking, the insufficient-capacity variant |
| 4 | Backend contract: competing saves, idempotent replay, rollback, tenant isolation | **Yes** | **Partial:** rollback yes (above). Tenant isolation via the 6.1 sweep (routes probed as another tenant). **Missing:** concurrent confirmations (exactly one succeeds), replay with the original idempotency key (`net_connection_operations`) |
| 5 | Delivery and upgrade of a mixed inventory | **Yes** (0139) | **Partial:** the 6.3 rehearsal proves the database half (the cableless link and the incomplete cable survive, nothing inferred). Not covered: the browser half (reconciliation state shown; a new cableless non-ONU link refused while the legacy one stays) |
| 6 | Release acceptance: commission and trace the whole path, both directions, stored routes, audit | **Yes** | **Missing:** no end-to-end release-gate run. The plan asks for its Playwright command, fixture ids and results on record |

## Findings

1. **NC-1 (high): shipped and in use, but most of its acceptance tests are missing.** In particular concurrency and
   idempotency (§4), and the release gate (§6) the plan made mandatory. This is the first build item after the audit,
   by the user's decision.
2. **NC-2 (info):** splice editing, which these screens use, answered 500 for every edit (U45). Fixed and guarded
   during this audit.
