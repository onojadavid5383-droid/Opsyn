# Module restructuring: classification scope correction

Review date: 2026-11-07 (Africa/Lagos).
Status: Required planning scope restored; implementation assessment and scheduling pending.

## Required product structure

```text
Tasks
  Internal tasks
  External tasks
Engineering
  Infrastructure
  Projects
    Design
      Auto design
      Manual design
    BOQ
    Deployment
    As-built
```

Projects is a collection; Design, BOQ, Deployment and As-built belong to the selected engineering project. Auto and Manual are creation/editing methods within the shared project design workspace and model. Import continues to use that same model and validation.

Infrastructure presents operational inventory and its management. Project proposals reference existing infrastructure; accepted changes reach inventory through controlled handover. Moving navigation must not duplicate assets or bypass approval.

Internal and External remain visible classifications under Tasks. Assess existing `task_scope` values, creation flows, lists, boards, routes and permissions before selecting changes. Do not infer scope from department, contractor assignment or project membership. Document the existing business meaning and resolve ambiguous legacy records with the user before reclassification.

Tasks may link to engineering projects and their domain records. Completing a task does not approve a design or BOQ, accept installation, or publish infrastructure.

## Correction to earlier planning decisions

The earlier review concentrated on GIS lifecycle correctness and treated the requested module organisation as superseded or outside the programme. That does not satisfy the original restructuring requirement.

This addendum supersedes the classification exclusions in `plan-reconciliation.md` section 1 (original plan sections 2.1, 3.1 and 3.2.1), section 2 (phases 6–19), and DC-4 where they exclude the required Tasks/Engineering organisation. Existing tables and working capabilities should still be reused. Existing projects must not be bulk reclassified merely to change navigation.

The original review plan's section 4 suggestion to reassess visible Internal/External terminology is replaced by the requirement to retain those categories. Its section 12 navigation must be reconciled with the structure above. Keep lifecycle controls, tenant isolation, shared design behaviour, revision history and completed engineering work.

## Planning work required before implementation

1. Inventory current sidebar entries, routes, task scopes, project types, record ownership and permission checks. Distinguish already working behaviour from missing organisation.
2. Specify navigation and redirects, project selection/context, task filters and creation defaults, and project links. Preserve existing bookmarked routes through compatible routing where needed.
3. Map legacy records without inventing project history. Separate navigation changes from any necessary data migration; document ambiguous classifications and rollback.
4. Add small implementation chunks to the ledger with dependencies and evidence. Reconcile DC-4 and the historical-plan verdicts explicitly rather than silently retaining the exclusions.
5. Define acceptance journeys: both task categories are accessible under Tasks; Infrastructure and Projects appear under Engineering; a selected project exposes both design methods and its BOQ/deployment/as-built records; permissions and tenant boundaries hold; existing links and lifecycle gates continue working.

This document does not claim that these journeys pass or prescribe new schema before assessment. Coordinate scheduling with the active implementation agent and preserve its current work.
