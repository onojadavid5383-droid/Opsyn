# Change log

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
