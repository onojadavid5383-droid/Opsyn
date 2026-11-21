# System forms and schemas audit

Date: 2026-11-07 (Africa/Lagos). Scope: source inventory plus local development database metadata. Application code and database records were not changed. This is an inventory and integration audit; it does not certify browser behaviour, permissions or validation correctness.

## Main finding

Forms are distributed across three configurable form-definition systems and many forms defined directly in frontend code. The newer Form Builder does not currently serve as a registry of every application form. An API schema, database table and user-facing form are different records in this inventory; their counts must not be added together as a form count.

## Evidence and inventory

| Layer | Observed | Interpretation |
|---|---:|---|
| Frontend files with form/control markers | 84 | Candidates include business forms, dialogs, filters, shared controls and a development preview; not 84 distinct forms |
| HTML `<form>` marker matches | 25 | Includes a comment; does not count button-driven dialogs as forms |
| Backend Pydantic classes | 185 | Request, response and internal schemas; fields and bases recorded |
| Backend dataclasses | 65 | Includes engine configuration, validation results and internal records |
| Source ORM table models | 91 | Not the complete database schema |
| Local public database tables | 115 | Actual database catalogue, including tables not represented by inventoried ORM models |
| Local public column metadata entries | 1,390 | Catalogue rows, not submitted form values |
| Backend endpoint declarations | 425 | Local decorator paths and parameter signatures; registration/prefixes must be followed |
| TypeScript type/interface declarations | 724 | Domain, UI and API contracts, not exclusively forms |

Full evidence:

- [Source inventory](SOURCE_INVENTORY.md): frontend candidate files, backend schema names/fields, ORM models, endpoints, TypeScript declarations, routes and dataclasses.
- [Machine-readable source inventory](inventory.json): field types, defaults, source lines, control evidence and endpoint parameter signatures.
- [Database catalogue](DATABASE_CATALOGUE.md): tables, columns, nullability and RLS flags.
- [Database metadata](DATABASE_INVENTORY.json) and [configured form definitions](CONFIGURED_FORMS.json).

## Configurable form systems

| System | Frontend | API and storage | Observed relationship |
|---|---|---|---|
| General legacy forms | `pages/forms/FormBuilderPage.tsx`, `components/forms/DynamicForm.tsx` | `modules/forms/router.py`; `legacy_form_schemas`, `legacy_form_fields`, `legacy_form_field_dependencies`, `legacy_form_submissions` | Contexts: lead, task, project, onboarding. Routes remain registered. No consumer import of `DynamicForm` was found in the source search; source presence does not prove active use |
| Customer legacy forms | `pages/customers/CustomerFormBuilderPage.tsx` | `modules/customers/forms_router.py`; shared legacy schema records plus `legacy_field_definitions`, visibility rules, customer field values and customer submissions | Separate field vocabulary and department/stage rules; backward-compatible aliases retain old import names |
| Versioned Form Builder | `pages/form-builder/*`, `components/form-builder/FormRenderer.tsx` | `modules/form_builder/*`; `form_schemas`, `form_schema_versions`, `field_definitions`, `form_associations`, `form_submissions`, `schema_migration_history` | Published snapshots, associations, drafts, validation, approval/rejection, exports and schema-migration routes exist in source; correctness not exercised here |

Registration evidence: `backend/main.py:154–156,167–173`; frontend routes in `frontend/src/App.tsx:207–217`. Customer legacy routes must precede general legacy routes because they share the `/forms` namespace.

The new builder declares 24 field types: string, text, integer, float, boolean, date, datetime, time, email, phone, url, enum, multiselect, radio, file, image, coordinates, address, currency, rating, signature, lookup, computed and section_header. The two legacy systems use different names and smaller catalogues. A shared field name does not establish equivalent validation or storage.

## Forms by business area

This is a navigation guide to the exhaustive source catalogue, not a claim that all controls have been exercised.

| Area | Forms and inputs found | Backend schema or contract locations | Builder relationship |
|---|---|---|---|
| Authentication | Login and activation/password setup | `auth/router.py`; tenant/auth schemas | Defined directly in code |
| Workspace setup | First-run organisation, team/setup steps | `tenants/schemas.py`, `settings/router.py`, onboarding services | Defined directly in code; legacy onboarding context also exists |
| Tasks | Internal/external creation; assignment/forwarding; department forwarding/return; blocking; pushback; escalation; comments; deletion | `tasks/router.py` request models and `tasks/models.py` | Direct forms; legacy task context is separate |
| Projects | Project creation; network project creation; pipeline advance/pushback; stage comments | `projects/router.py`, `projects/schemas.py`, project models | Direct core inputs plus new-builder stage forms |
| Customers | Create/edit customer; customer field values; customer schema editor; associated dynamic forms | `customers/router.py`, `customers/forms_router.py`, customer models/service | Both legacy customer definitions and new-builder panel coexist |
| Staff | Create staff, organisational assignment and staff management | `staff/schemas.py`, `staff/router.py` | Direct forms |
| Roles and organisation | Roles, departments, regions, feature grants; workflow and edge configuration | `settings/router.py`, `organisation/workflow_router.py`, roles routes | Direct controls; not a builder schema per setting |
| Shifts | Shift creation, assignment, handover, swaps and reassignment requests/decisions | `shifts/router.py` request models | Direct scheduler inputs and API contracts |
| Infrastructure | Asset administration, settings, upload validation/commit, deletion validation/commit, associated forms | `infrastructure/router.py`, `schemas.py`, upload/deletion services | Direct asset/import workflows plus new-builder panel and upload-service validation references |
| FTTx design | Run creation, layer upload, design parameters and rerun | `fttx_designer/router.py`, `engine/config.py` | Direct wizard/configuration. `FTTXConfig` declares 58 annotated fields; not stored as 58 builder definitions |
| Manual/network design | Design creation, attributes, equipment, routing parameters, version saving, review, deployment and existing-asset proposals | `design/schemas.py`, design routes/services, deployment request models | Direct workspace forms with engineering-specific rules |
| Network operations | Asset details/lifecycle, cables, connections, fibre status and capacity views | `network/schemas.py`, network routes/models | Direct inspector and topology forms |
| BOQ and catalogue | Products, templates, mappings, length classes, BOQ manual items/adjustments and approval | `catalogue/router.py`, catalogue service, design BOQ services, approval requests | Direct forms; some endpoints accept dictionaries instead of named Pydantic models |
| Outages | Outage reporting/management inputs and filters | `outage/router.py` and related service contracts | Direct controls/API contracts; no builder consumer found |
| Settings and integrations | Organisation/branding, pipelines, SmartOLT, integration configuration, notification rules, monitoring and alerts | `settings/router.py` request models | Direct controls/API contracts |
| Timeline and notifications | Comments, notification preferences/actions | Activity/notification routes and timeline component | Direct inputs; distinguish actions from data-entry forms |
| Search/reporting | Task, staff, infrastructure, audit, activity, reporting, map and dashboard filters | Query parameters across relevant routers | Filter/search controls; not submission schemas |

See source inventory for exact filenames and declared field lists. Dictionary bodies, multipart uploads, query parameters and service validation are included through endpoint signatures; counting only `schemas.py` files would miss them.

## What is actually configured locally

The configured system database connection can see four tenants. In a transaction explicitly set to read-only:

- New builder: one schema, **Test Customer Form**, module `customer`, published version 1, not deleted.
- Its five fields: `full_name` (required string), `age` (optional integer), `email` (required email), `account_type` (required enum), `installation_date` (optional date).
- One version snapshot and **zero associations**; consequently no configured association can currently select a form for the customer, infrastructure or project-stage panels in this database snapshot.
- Eight legacy schemas: Lead Capture Form, Task Submission Form, Project Initiation Form and Staff Onboarding Form, each repeated across two tenants. All eight are unpublished and inactive.
- Zero general legacy field records and zero customer legacy field-definition records.
- Zero schema-migration history records. This says nothing about whether migration execution code works.

These observations apply to the local database, not production. No submitted values, passwords or customer/staff row values were queried.

## Integration gaps to carry into the Form Builder review

1. **No complete central form registry.** Builder schema lists omit the task, staff, engineering, catalogue and settings forms defined in code. Decide whether a future registry should describe fixed forms, configurable extensions, or both before proposing migration into the builder.
2. **Three independent definition/validation systems remain reachable.** Legacy labels are insufficient to declare them retired: both legacy API routers and builder pages remain registered. Define ownership and compatibility after tracing consumers and historical records.
3. **Configured schemas are not connected to business contexts locally.** Builder context panels exist, but association data is empty. Publishing the test schema alone does not connect it to a customer or project.
4. **Potential module-context ambiguity in source.** Both customer and infrastructure panels call `getContextSchemas('module', entityId)`. The context endpoint selects by context type plus exact/null context ID and does not filter `FormSchema.module`. A global module association could therefore surface across both areas. This is a source-level concern; there are no local associations to reproduce it with in this audit.
5. **Domain contracts extend beyond Pydantic schemas.** Catalogue dictionary payloads, upload validation, engine dataclasses and GIS attribute rules need explicit coverage. A generic form editor must preserve their service-level constraints and engineering approval gates.
6. **Legacy renderer reachability needs confirmation.** `DynamicForm` exists but no importing consumer was found. Validate intended use before retaining, reconnecting or retiring it.

## Verification and limits

Python source parsed without syntax errors during extraction. Database evidence was obtained with `SET TRANSACTION READ ONLY` and transactions rolled back. No tests, builds, migrations, schema publication or browser submissions were run, to avoid modifying the active agent's application state.

Frontend matching is heuristic and includes filters/shared components/comments; indirect custom controls can escape matching. Static class inheritance was matched by name and can be ambiguous between modules. Database catalogue contains column structure and RLS flags, not a complete constraint/index or permission audit. No claim of one-to-one UI/API/database mapping is made for every control. Runtime role access, end-to-end field validation, uploads, exports, immutable snapshots and association behaviour remain to be tested during the focused Form Builder review.
