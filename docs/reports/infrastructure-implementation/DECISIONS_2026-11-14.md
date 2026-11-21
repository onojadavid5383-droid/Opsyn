# Confirmed infrastructure decisions — 14 November 2026

Source: the user's replies during continuation, Africa/Lagos. These decisions
supersede the corresponding open questions; they are requirements, not evidence
that all related implementation has already been delivered.

| Topic | Confirmed answer | Implementation consequence |
|---|---|---|
| Customer/service cardinality | “No—one customer has exactly one service” | Enforce one customer to one service and unique service IDs within the organization. Conflicting imports remain reviewable; no SmartOLT overwrite automation. |
| Uncertain capacity | “Require a survey before reserving capacity” | Return survey-required and refuse reservation until survey evidence establishes usable capacity; manager approval alone is insufficient. |
| Shared whole-asset counts | “Yes—count once under an owning street” | Store one explicit owning street; other streets use dependency links. Do not double-count shared assets or infer connectivity from intersections. |

Updated current main-plan sections 6.4, 7.4, 8.4, 8.6 and 13, and complementary
requirements/dependencies. Canonical IF-0 planning snapshots remain frozen.
Cable-length apportionment, actual street polygons/acceptance boundaries,
department-specific evidence/exception rules, first equipment catalog,
supported clients/GIC and production arrangements remain discovery/configuration
items. Existing RBAC, approval, inventory and lifecycle services must be reused.
