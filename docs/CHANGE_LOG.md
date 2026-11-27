# Change log

## 2026-11-25 — Field collection & as-built capture (branch feat/field-asbuilt)

Spec: `docs/Opsyn Field Collection & As-Built Capture — Specification.md`; plan and status: `docs/plans/Field_Collection_AsBuilt_Implementation_Plan.md`.

- Migration 0143: capture status and street on boxes, the ASBUILT_CAPTURE submission bundle, reviewer point moves, package assignments with a 48-hour grace window, published capture forms, the ASBUILT_DESIGN approval subject and revocation, and the permissions asbuilt.review / approve_design / approve_boq / revoke and fieldwork.assign.
- One locked ODK form per construction package (street → item list from a CSV attachment or a Central dataset), published through Central's draft with its attachments; package assignment to teams or collectors with Central access kept in step.
- Captures arrive as one bundle; Installed / Adjusted is worked out from the distance (7 m); Not installed and Added; review flags; map review with point moves, conflict picking and reroute approval.
- Added boxes are placed in their wing (cable between neighbours retired, two named cables drawn); as-built design approval applies points, places boxes and reroutes cables, then the as-built BOQ (proposed / as-built / difference) has its own approval; either can be revoked with a reason.
- Reassignment notices (in-app and email), arrivals in the grace window flagged, a Celery sweep closing windows; a progress view for team leads.
- Validation: backend lint and the full unit / integration / e2e suite on an isolated PostGIS stack; both form variants pass ODK Validate v1.21.0; frontend TypeScript and ESLint. Not run against a real ODK Central or ODK Collect.

## 2026-11-09 — Reflect saved product edits

- Product PATCH now commits the update and audit before returning success, ensuring subsequent list requests can read the saved data.
- The edit form uses the server's saved product to update cached lists, cancels older product requests, and waits for list invalidation/refetch before completing. Successful edits return to the details view showing the saved values.
- Added regression coverage for edited name/rate appearing in details, the list, and a reopened edit form, plus a backend unit check for committing the update before returning success.
- Validation: catalogue frontend tests (5), isolated backend unit tests (6), targeted ESLint, and frontend TypeScript check. Full database integration remains unverified.

## 2026-11-09 — Product details action cleanup

- Removed the duplicate footer Close button; the header close icon remains.
- Changed Edit product and Delete product to icon-only buttons with accessible labels, hover titles, and 44px click targets. Deletion confirmation controls remain explicit.
- Validation: existing catalogue details tests cover opening edit and confirming/cancelling deletion using accessible button names.

## 2026-11-09 — Admin product deletion

- Added `DELETE /catalogue/products/{id}` with the existing admin role dependency (level 5+), tenant-scoped lookup/deletion, and a deletion audit entry retaining the previous product data.
- Products referenced by BOQs or catalogue rules cannot be deleted: the API returns HTTP 409 with guidance to remove catalogue links or retire the product. Foreign-key conflicts roll back through a savepoint.
- Added `can_delete` to catalogue access and a frontend delete API method. The product details view shows admins a trash-icon Delete product action, followed by explicit confirmation and cancellation controls. Successful deletion refreshes the product list; errors remain visible in the details view.
- Added backend unit tests for admin authorization, successful deletion/auditing, and reference protection. Expanded frontend tests for confirmation, cancellation, success, conflict errors, and hidden delete controls for non-admins.

Validation: frontend regression tests (4 passed), TypeScript check, and targeted ESLint passed. Backend unit tests (5 passed) ran with `--confcutdir=tests/unit` and process-local test settings because the full backend conftest imports missing `geoalchemy2`. Database integration was not run.

## 2026-11-09 — Product catalogue details view

Request: clicking an existing catalogue product should show its details before editing.

- `frontend/src/pages/catalogue/CataloguePage.tsx`: product rows now open a read-only details modal for both managers and viewers. The modal shows name, class, code, unit, category, rate, rate date, state, description, supplier, lead time, and last updated date. Managers can open the existing edit form using the Edit product button with a pencil icon. New product creation keeps its existing flow.
- `frontend/src/pages/catalogue/Catalogue.module.css`: added responsive details layout, preserving line breaks and wrapping long values.
- `frontend/src/__tests__/catalogue-details.test.tsx`: added regression coverage for details-first navigation, the explicit edit action, and viewer access without edit controls.

Validation:

- Catalogue details regression tests: 2 passed.
- Frontend TypeScript check (`npm.cmd run typecheck`): passed.
- ESLint for the changed TSX files: passed.

Existing unrelated workspace changes were preserved. No backend or environment configuration changes were needed.
