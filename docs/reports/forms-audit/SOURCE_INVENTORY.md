# Forms and schemas: source inventory

Date: 2026-11-07 (Africa/Lagos). Static source snapshot; concurrent edits may change the inventory.

Scope: frontend TypeScript/TSX and backend/app Python. Excludes tests, snapshots, dependencies and compiled caches. Routes and models indicate source presence, not verified live deployment or active tenant configuration.

Counts: 84 frontend files with form/control markers; 25 HTML form marker matches (including comments); 185 Pydantic schema classes; 91 ORM table models; 425 endpoint declarations; 724 TypeScript type/interface declarations.

## Frontend form and control candidates

Includes filters, search controls and reusable field components; a row is a file, not necessarily one business form. Dialogs using only buttons or indirect control components may require manual tracing.

| File | HTML forms | Marker lines | API/hook/form imports |
|---|---:|---:|---|
| [frontend/src/components/form-builder/FormRenderer.tsx:196](../../../frontend/src/components/form-builder/FormRenderer.tsx#L196) | 0 | 21 |  |
| [frontend/src/components/forms/CoordinatesField.tsx:108](../../../frontend/src/components/forms/CoordinatesField.tsx#L108) | 0 | 3 |  |
| [frontend/src/components/forms/FormFieldRenderer.tsx:61](../../../frontend/src/components/forms/FormFieldRenderer.tsx#L61) | 0 | 9 |  |
| [frontend/src/components/fttx/FttxConfigFields.tsx:80](../../../frontend/src/components/fttx/FttxConfigFields.tsx#L80) | 0 | 12 |  |
| [frontend/src/components/glass/GlassCommandPalette.tsx:111](../../../frontend/src/components/glass/GlassCommandPalette.tsx#L111) | 0 | 1 |  |
| [frontend/src/components/glass/GlassSelect.tsx:3](../../../frontend/src/components/glass/GlassSelect.tsx#L3) | 0 | 2 |  |
| [frontend/src/components/projects/AdvanceStageModal.tsx:80](../../../frontend/src/components/projects/AdvanceStageModal.tsx#L80) | 0 | 2 |  |
| [frontend/src/components/projects/PushBackModal.tsx:73](../../../frontend/src/components/projects/PushBackModal.tsx#L73) | 0 | 2 |  |
| [frontend/src/components/timeline/TimelineCommentForm.tsx:114](../../../frontend/src/components/timeline/TimelineCommentForm.tsx#L114) | 0 | 1 | ../../hooks/index |
| [frontend/src/components/ui/Button.tsx:55](../../../frontend/src/components/ui/Button.tsx#L55) | 1 | 1 |  |
| [frontend/src/components/ui/DataTable.tsx:212](../../../frontend/src/components/ui/DataTable.tsx#L212) | 0 | 4 | ../../hooks/useMediaQuery |
| [frontend/src/components/ui/Input.tsx:78](../../../frontend/src/components/ui/Input.tsx#L78) | 0 | 2 |  |
| [frontend/src/components/ui/Pagination.tsx:38](../../../frontend/src/components/ui/Pagination.tsx#L38) | 0 | 1 |  |
| [frontend/src/components/ui/Select.tsx:4](../../../frontend/src/components/ui/Select.tsx#L4) | 0 | 2 |  |
| [frontend/src/dev/GlassPreview.tsx:120](../../../frontend/src/dev/GlassPreview.tsx#L120) | 0 | 6 |  |
| [frontend/src/features/network-map/AssetInspector.tsx:67](../../../frontend/src/features/network-map/AssetInspector.tsx#L67) | 2 | 7 | ../../api/client, ../../api/network.api, ./attributeFormat |
| [frontend/src/features/network-map/AttributeFields.tsx:55](../../../frontend/src/features/network-map/AttributeFields.tsx#L55) | 0 | 2 | ./attributeFormat |
| [frontend/src/features/network-map/design/DeploymentDrawer.tsx:126](../../../frontend/src/features/network-map/design/DeploymentDrawer.tsx#L126) | 0 | 4 | ../../../api/design.api, ./designFormat |
| [frontend/src/features/network-map/design/DesignPanel.tsx:94](../../../frontend/src/features/network-map/design/DesignPanel.tsx#L94) | 0 | 2 |  |
| [frontend/src/features/network-map/design/ManualToolbar.tsx:118](../../../frontend/src/features/network-map/design/ManualToolbar.tsx#L118) | 0 | 1 | ./designFormat |
| [frontend/src/features/network-map/design/PricedBoq.tsx:177](../../../frontend/src/features/network-map/design/PricedBoq.tsx#L177) | 2 | 7 | ../../../api/design.api, ../../../api/catalogue.api, ./designFormat, ./boqFormat |
| [frontend/src/features/network-map/design/ProjectDesigns.tsx:64](../../../frontend/src/features/network-map/design/ProjectDesigns.tsx#L64) | 1 | 2 | ./designFormat |
| [frontend/src/features/network-map/design/ReviewDrawer.tsx:87](../../../frontend/src/features/network-map/design/ReviewDrawer.tsx#L87) | 0 | 4 | ../../../api/design.api, ./designFormat |
| [frontend/src/features/network-map/design/VersionsDrawer.tsx:78](../../../frontend/src/features/network-map/design/VersionsDrawer.tsx#L78) | 1 | 2 | ./designFormat |
| [frontend/src/features/network-map/EquipmentTools.tsx:70](../../../frontend/src/features/network-map/EquipmentTools.tsx#L70) | 0 | 4 | ./design/designFormat |
| [frontend/src/features/network-map/FttxRunPreview.tsx:88](../../../frontend/src/features/network-map/FttxRunPreview.tsx#L88) | 0 | 3 | ../../api/fttx-designer.api, ./design/designFormat |
| [frontend/src/features/network-map/LayerPanel.tsx:43](../../../frontend/src/features/network-map/LayerPanel.tsx#L43) | 0 | 2 |  |
| [frontend/src/features/network-map/LiveAssetChange.tsx:125](../../../frontend/src/features/network-map/LiveAssetChange.tsx#L125) | 2 | 6 |  |
| [frontend/src/features/network-map/MapSearch.tsx:66](../../../frontend/src/features/network-map/MapSearch.tsx#L66) | 0 | 2 | ../../api/network.api |
| [frontend/src/features/network-map/NetworkRegister.tsx:108](../../../frontend/src/features/network-map/NetworkRegister.tsx#L108) | 0 | 3 |  |
| [frontend/src/features/network-map/TopologySections.tsx:138](../../../frontend/src/features/network-map/TopologySections.tsx#L138) | 2 | 7 | ../../api/client |
| [frontend/src/layouts/SectionMenu.tsx:21](../../../frontend/src/layouts/SectionMenu.tsx#L21) | 0 | 1 |  |
| [frontend/src/pages/activity/ActivityPage.tsx:79](../../../frontend/src/pages/activity/ActivityPage.tsx#L79) | 0 | 1 | ../../api/index |
| [frontend/src/pages/audit/AuditPage.tsx:124](../../../frontend/src/pages/audit/AuditPage.tsx#L124) | 0 | 1 | ../../api/index |
| [frontend/src/pages/auth/ActivatePage.tsx:155](../../../frontend/src/pages/auth/ActivatePage.tsx#L155) | 1 | 3 | ../../api/index |
| [frontend/src/pages/auth/LoginPage.tsx:115](../../../frontend/src/pages/auth/LoginPage.tsx#L115) | 1 | 3 | ../../api/index |
| [frontend/src/pages/boq/BoqListPage.tsx:39](../../../frontend/src/pages/boq/BoqListPage.tsx#L39) | 0 | 2 | ../../api/boq.api, ../../features/network-map/design/boqFormat |
| [frontend/src/pages/catalogue/CataloguePage.tsx:104](../../../frontend/src/pages/catalogue/CataloguePage.tsx#L104) | 4 | 32 | ../../api/catalogue.api |
| [frontend/src/pages/customers/CustomerDetailPage.tsx:114](../../../frontend/src/pages/customers/CustomerDetailPage.tsx#L114) | 1 | 5 | ../../hooks/useCustomers, ../../api/form-builder.api, ../../components/form-builder/FormRenderer |
| [frontend/src/pages/customers/CustomerFormBuilderPage.tsx:97](../../../frontend/src/pages/customers/CustomerFormBuilderPage.tsx#L97) | 2 | 15 | ../../api/customers.api |
| [frontend/src/pages/customers/CustomersPage.tsx:89](../../../frontend/src/pages/customers/CustomersPage.tsx#L89) | 1 | 10 | ../../api/customers.api, ../../hooks/useCustomers, ../../hooks/useUrlTab |
| [frontend/src/pages/dashboard/DashboardPage.tsx:34](../../../frontend/src/pages/dashboard/DashboardPage.tsx#L34) | 0 | 1 |  |
| [frontend/src/pages/form-builder/FormBuilderNewPage.tsx:911](../../../frontend/src/pages/form-builder/FormBuilderNewPage.tsx#L911) | 0 | 27 | ../../api/client, ../../components/form-builder/SchemaChangeReview |
| [frontend/src/pages/form-builder/FormPreviewPage.tsx:96](../../../frontend/src/pages/form-builder/FormPreviewPage.tsx#L96) | 0 | 1 | ../../components/form-builder/FormRenderer, ../../api/form-builder.api |
| [frontend/src/pages/form-builder/FormSubmissionsPage.tsx:150](../../../frontend/src/pages/form-builder/FormSubmissionsPage.tsx#L150) | 0 | 3 | ../../api/form-builder.api, ../../components/form-builder/FormRenderer |
| [frontend/src/pages/form-builder/SchemaMigrationsPage.tsx:390](../../../frontend/src/pages/form-builder/SchemaMigrationsPage.tsx#L390) | 0 | 1 | ../../api/client |
| [frontend/src/pages/forms/FormBuilderPage.tsx:51](../../../frontend/src/pages/forms/FormBuilderPage.tsx#L51) | 0 | 2 | ../../api/index, ../../api/client |
| [frontend/src/pages/fttx-designer/FttxDesignerWizardPage.tsx:145](../../../frontend/src/pages/fttx-designer/FttxDesignerWizardPage.tsx#L145) | 0 | 3 | ../../api/client |
| [frontend/src/pages/infrastructure/InfrastructureAuditPage.tsx:273](../../../frontend/src/pages/infrastructure/InfrastructureAuditPage.tsx#L273) | 0 | 4 | ../../api/index |
| [frontend/src/pages/infrastructure/InfrastructureDeletionPage.tsx:255](../../../frontend/src/pages/infrastructure/InfrastructureDeletionPage.tsx#L255) | 0 | 1 | ../../api/index, ../../api/client |
| [frontend/src/pages/infrastructure/InfrastructurePage.tsx:182](../../../frontend/src/pages/infrastructure/InfrastructurePage.tsx#L182) | 0 | 20 | ../../api/index, ../../api/form-builder.api, ../../components/form-builder/FormRenderer, ../../api/client, ../../hooks/useUrlTab |
| [frontend/src/pages/infrastructure/InfrastructureSettingsPage.tsx:47](../../../frontend/src/pages/infrastructure/InfrastructureSettingsPage.tsx#L47) | 0 | 6 | ../../api/index |
| [frontend/src/pages/infrastructure/InfrastructureUploadPage.tsx:296](../../../frontend/src/pages/infrastructure/InfrastructureUploadPage.tsx#L296) | 0 | 1 | ../../api/index, ../../api/network.api, ../../api/client |
| [frontend/src/pages/infrastructure/map/LayerPanel.tsx:21](../../../frontend/src/pages/infrastructure/map/LayerPanel.tsx#L21) | 0 | 1 | ./mapIcons |
| [frontend/src/pages/infrastructure/map/MapSearch.tsx:43](../../../frontend/src/pages/infrastructure/map/MapSearch.tsx#L43) | 0 | 1 | ./mapIcons |
| [frontend/src/pages/notifications/NotificationsPage.tsx:435](../../../frontend/src/pages/notifications/NotificationsPage.tsx#L435) | 0 | 2 | ../../api/index, ../../api/staff.api |
| [frontend/src/pages/onboarding/FirstRunWizard.tsx:74](../../../frontend/src/pages/onboarding/FirstRunWizard.tsx#L74) | 3 | 16 | ../../api/index |
| [frontend/src/pages/onboarding/OnboardingPage.tsx:219](../../../frontend/src/pages/onboarding/OnboardingPage.tsx#L219) | 0 | 7 | ../../api/index, ../../api/client |
| [frontend/src/pages/org/components/EdgeConfigPanel.tsx:111](../../../frontend/src/pages/org/components/EdgeConfigPanel.tsx#L111) | 0 | 5 | ../../../hooks/useWorkflows |
| [frontend/src/pages/org/components/WorkflowCanvas.tsx:187](../../../frontend/src/pages/org/components/WorkflowCanvas.tsx#L187) | 0 | 2 | ../../../hooks/useWorkflows |
| [frontend/src/pages/org/WorkflowBuilderPage.tsx:339](../../../frontend/src/pages/org/WorkflowBuilderPage.tsx#L339) | 0 | 2 | ../../hooks, ../../hooks/usePermissions |
| [frontend/src/pages/outage/OutagePage.tsx:210](../../../frontend/src/pages/outage/OutagePage.tsx#L210) | 0 | 5 | ../../api/index, ../../api/client, ../../hooks/useUrlTab |
| [frontend/src/pages/projects/ProjectDetailPage.tsx:369](../../../frontend/src/pages/projects/ProjectDetailPage.tsx#L369) | 0 | 1 | ../../hooks/useProjects, ../../api/index, ../../api/client, ../../hooks/useUrlTab |
| [frontend/src/pages/projects/ProjectPipelinePage.tsx:92](../../../frontend/src/pages/projects/ProjectPipelinePage.tsx#L92) | 0 | 3 | ../../api/form-builder.api, ../../components/form-builder/FormRenderer |
| [frontend/src/pages/projects/ProjectsPage.tsx:127](../../../frontend/src/pages/projects/ProjectsPage.tsx#L127) | 1 | 6 | ../../api/index |
| [frontend/src/pages/reports/ReportsPage.tsx:164](../../../frontend/src/pages/reports/ReportsPage.tsx#L164) | 0 | 2 | ../../api/index |
| [frontend/src/pages/roles/RolesPage.tsx:216](../../../frontend/src/pages/roles/RolesPage.tsx#L216) | 0 | 3 | ../../api/index, ../../api/client |
| [frontend/src/pages/settings/SettingsPage.tsx:359](../../../frontend/src/pages/settings/SettingsPage.tsx#L359) | 0 | 27 | ../../api/index, ../../api/client, ../../hooks/useUrlTab |
| [frontend/src/pages/shifts/ShiftSchedulerPage.tsx:55](../../../frontend/src/pages/shifts/ShiftSchedulerPage.tsx#L55) | 0 | 4 | ../../api/index, ../../api/staff.api, ../../api/client |
| [frontend/src/pages/staff/StaffCreatePage.tsx:167](../../../frontend/src/pages/staff/StaffCreatePage.tsx#L167) | 0 | 13 | ../../api/index, ../../api/client |
| [frontend/src/pages/staff/StaffListPage.tsx:179](../../../frontend/src/pages/staff/StaffListPage.tsx#L179) | 0 | 2 | ../../api/staff.api, ../../api/index, ../../api/client |
| [frontend/src/pages/tasks/AssignmentAnalyticsPage.tsx:58](../../../frontend/src/pages/tasks/AssignmentAnalyticsPage.tsx#L58) | 0 | 2 | ../../api/tasks.api |
| [frontend/src/pages/tasks/components/AdminDeleteModal.tsx:74](../../../frontend/src/pages/tasks/components/AdminDeleteModal.tsx#L74) | 0 | 2 |  |
| [frontend/src/pages/tasks/components/BlockReasonModal.tsx:41](../../../frontend/src/pages/tasks/components/BlockReasonModal.tsx#L41) | 0 | 1 |  |
| [frontend/src/pages/tasks/components/EscalateModal.tsx:55](../../../frontend/src/pages/tasks/components/EscalateModal.tsx#L55) | 0 | 1 |  |
| [frontend/src/pages/tasks/components/ForwardDeptModal.tsx:58](../../../frontend/src/pages/tasks/components/ForwardDeptModal.tsx#L58) | 0 | 3 | ../../../api/index |
| [frontend/src/pages/tasks/components/ForwardModal.tsx:55](../../../frontend/src/pages/tasks/components/ForwardModal.tsx#L55) | 0 | 3 | ../../../api/tasks.api |
| [frontend/src/pages/tasks/components/NewTaskModal.tsx:89](../../../frontend/src/pages/tasks/components/NewTaskModal.tsx#L89) | 0 | 12 | ../../../api/tasks.api, ../../../api/index, ../../../api/client |
| [frontend/src/pages/tasks/components/PushBackModal.tsx:66](../../../frontend/src/pages/tasks/components/PushBackModal.tsx#L66) | 0 | 2 | ../../../api/tasks.api |
| [frontend/src/pages/tasks/components/ReturnDeptModal.tsx:79](../../../frontend/src/pages/tasks/components/ReturnDeptModal.tsx#L79) | 0 | 1 | ../../../api/tasks.api |
| [frontend/src/pages/tasks/components/TaskDetailModal.tsx:861](../../../frontend/src/pages/tasks/components/TaskDetailModal.tsx#L861) | 0 | 1 | ../../../api/tasks.api, ../../../hooks/usePermissions, ../../../api/client |
| [frontend/src/pages/tasks/components/TaskFilters.tsx:63](../../../frontend/src/pages/tasks/components/TaskFilters.tsx#L63) | 0 | 5 |  |
| [frontend/src/pages/tasks/DeptInboxPage.tsx:249](../../../frontend/src/pages/tasks/DeptInboxPage.tsx#L249) | 0 | 2 | ../../api/tasks.api, ../../api/client |
| [frontend/src/pages/tasks/TasksPage.tsx:196](../../../frontend/src/pages/tasks/TasksPage.tsx#L196) | 0 | 1 | ../../api/tasks.api, ../../api/index, ../../api/client |

## Backend validation schemas

Fields are declared on this class; inherited fields require following its bases. Request, response and internal schemas are included and are not all user-facing forms.

| Class | Source | Bases / table | Declared fields |
|---|---|---|---|
| Settings | [backend/app/core/config.py:25](../../../backend/app/core/config.py#L25) | BaseSettings | APP_NAME, ENVIRONMENT, DEBUG, PLATFORM_ADMIN_USER_IDS, DATABASE_URL, SYSTEM_DATABASE_URL, REDIS_URL, CELERY_BROKER_URL, SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS, JWT_ISSUER, JWT_AUDIENCE, SESSION_IDLE_TIMEOUT_MINUTES, SESSION_ABSOLUTE_TIMEOUT_DAYS, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL, FROM_NAME, FRONTEND_URL, ALLOWED_ORIGINS_STR, BCRYPT_ROUNDS, LOGIN_RATE_LIMIT_ATTEMPTS, LOGIN_RATE_LIMIT_WINDOW, TOKEN_REDEEM_RATE_LIMIT_ATTEMPTS, TOKEN_REDEEM_RATE_LIMIT_WINDOW, EXPORT_MAX_ROWS, EXPORT_RATE_LIMIT, EXPORT_MAX_CONCURRENT, EXPORT_MAX_DURATION_SECONDS, EXPORT_STATEMENT_TIMEOUT_MS, EXPORT_ALERT_REPEAT_COUNT, SENTRY_DSN, ENABLE_DYNAMIC_MIGRATIONS, DYNAMIC_TABLE_PREFIX, DYNAMIC_TABLE_SUFFIX, MAX_MIGRATION_DURATION_SECONDS, MIGRATION_WARNING_ROW_COUNT, ENABLE_MOBILE_FORM_EXPORT, ENABLE_MIGRATION_ROLLBACK |
| TimelineCommentRequest | [backend/app/modules/activity/router.py:25](../../../backend/app/modules/activity/router.py#L25) | BaseModel | body, meta, mentions, parent_id |
| OrgRequest | [backend/app/modules/all_modules.py:40](../../../backend/app/modules/all_modules.py#L40) | BaseModel | name, head_user_id, parent_id, department_id, lead_user_id, code |
| RoleCreateRequest | [backend/app/modules/all_modules.py:132](../../../backend/app/modules/all_modules.py#L132) | BaseModel | name, level, description |
| AssignRoleRequest | [backend/app/modules/all_modules.py:135](../../../backend/app/modules/all_modules.py#L135) | BaseModel | user_id |
| AssignScopeRequest | [backend/app/modules/all_modules.py:138](../../../backend/app/modules/all_modules.py#L138) | BaseModel | user_id, scope_type, scope_reference_id |
| LogOutageRequest | [backend/app/modules/all_modules.py:240](../../../backend/app/modules/all_modules.py#L240) | BaseModel | title, severity, description, region_id, olt_reference, affected_subscribers |
| SubmitOnboardingRequest | [backend/app/modules/all_modules.py:443](../../../backend/app/modules/all_modules.py#L443) | BaseModel | proposed_first_name, proposed_last_name, proposed_email, proposed_role_id, department_id, team_id, justification |
| RejectOnboardingRequest | [backend/app/modules/all_modules.py:570](../../../backend/app/modules/all_modules.py#L570) | BaseModel | reason |
| CreateProjectRequest | [backend/app/modules/all_modules.py:701](../../../backend/app/modules/all_modules.py#L701) | BaseModel | name, project_type, owner_id, description, department_id, due_date |
| ApproveStageRequest | [backend/app/modules/all_modules.py:862](../../../backend/app/modules/all_modules.py#L862) | BaseModel | notes |
| SubmitRequest | [backend/app/modules/approval/router.py:38](../../../backend/app/modules/approval/router.py#L38) | BaseModel | note |
| DecideRequest | [backend/app/modules/approval/router.py:42](../../../backend/app/modules/approval/router.py#L42) | BaseModel | decision, comment, step_no |
| CommentRequest | [backend/app/modules/approval/router.py:49](../../../backend/app/modules/approval/router.py#L49) | BaseModel | body, asset_id, cable_id, lng, lat |
| ResolveRequest | [backend/app/modules/approval/router.py:57](../../../backend/app/modules/approval/router.py#L57) | BaseModel | resolved |
| LoginRequest | [backend/app/modules/auth/router.py:193](../../../backend/app/modules/auth/router.py#L193) | BaseModel | email, password |
| TokenResponse | [backend/app/modules/auth/router.py:197](../../../backend/app/modules/auth/router.py#L197) | BaseModel | access_token, token_type, expires_in |
| ActivateRequest | [backend/app/modules/auth/router.py:354](../../../backend/app/modules/auth/router.py#L354) | BaseModel | token, password |
| ResetRequest | [backend/app/modules/auth/router.py:359](../../../backend/app/modules/auth/router.py#L359) | BaseModel | token, new_password |
| RegisterTenantRequest | [backend/app/modules/auth/router.py:483](../../../backend/app/modules/auth/router.py#L483) | BaseModel | org_name, slug, first_name, last_name, email, password |
| SchemaCreate | [backend/app/modules/customers/forms_router.py:187](../../../backend/app/modules/customers/forms_router.py#L187) | BaseModel | context, title, description, department_id |
| SchemaUpdate | [backend/app/modules/customers/forms_router.py:209](../../../backend/app/modules/customers/forms_router.py#L209) | BaseModel | title, description, department_id |
| VisibilityRuleIn | [backend/app/modules/customers/forms_router.py:215](../../../backend/app/modules/customers/forms_router.py#L215) | BaseModel | stage_order, department_id, is_required_to_advance |
| FieldCreate | [backend/app/modules/customers/forms_router.py:221](../../../backend/app/modules/customers/forms_router.py#L221) | BaseModel | key, label, field_type, is_required, validation_rules, owner_department_id, visible_from_stage_order, roles_can_edit, field_order, visibility_rules |
| FieldUpdate | [backend/app/modules/customers/forms_router.py:249](../../../backend/app/modules/customers/forms_router.py#L249) | BaseModel | label, is_required, validation_rules, owner_department_id, visible_from_stage_order, roles_can_edit, field_order, visibility_rules |
| CustomerCreate | [backend/app/modules/customers/router.py:84](../../../backend/app/modules/customers/router.py#L84) | BaseModel | first_name, last_name, email, phone, address, source_app, external_ref_id, assigned_department_id, amount, currency |
| FieldSubmission | [backend/app/modules/customers/router.py:111](../../../backend/app/modules/customers/router.py#L111) | BaseModel | fields, stage_order |
| ImportRow | [backend/app/modules/customers/router.py:328](../../../backend/app/modules/customers/router.py#L328) | BaseModel | first_name, last_name, email, phone, address, source_app, external_ref_id, assigned_department_id, amount, currency |
| ImportRequest | [backend/app/modules/customers/router.py:341](../../../backend/app/modules/customers/router.py#L341) | BaseModel | rows |
| DeployRequest | [backend/app/modules/deployment/router.py:29](../../../backend/app/modules/deployment/router.py#L29) | BaseModel | note |
| Item | [backend/app/modules/deployment/router.py:33](../../../backend/app/modules/deployment/router.py#L33) | BaseModel | kind, id |
| ProgressRequest | [backend/app/modules/deployment/router.py:38](../../../backend/app/modules/deployment/router.py#L38) | BaseModel | items, action, note |
| AsBuiltRequest | [backend/app/modules/deployment/router.py:44](../../../backend/app/modules/deployment/router.py#L44) | BaseModel | kind, id, geometry |
| DesignCreate | [backend/app/modules/design/schemas.py:16](../../../backend/app/modules/design/schemas.py#L16) | BaseModel | name, description, engine_config |
| BoundaryGeometry | [backend/app/modules/design/schemas.py:30](../../../backend/app/modules/design/schemas.py#L30) | BaseModel | type, coordinates |
| DesignUpdate | [backend/app/modules/design/schemas.py:35](../../../backend/app/modules/design/schemas.py#L35) | BaseModel | name, description, status, boundary, engine_config |
| VersionRef | [backend/app/modules/design/schemas.py:52](../../../backend/app/modules/design/schemas.py#L52) | BaseModel | id, version_no, label, creation_method, created_at |
| DesignOut | [backend/app/modules/design/schemas.py:60](../../../backend/app/modules/design/schemas.py#L60) | BaseModel | id, project_id, project_name, name, description, status, boundary, bbox, engine_config, current_version, input_counts, created_at, updated_at |
| RouteEnd | [backend/app/modules/design/schemas.py:77](../../../backend/app/modules/design/schemas.py#L77) | BaseModel | asset_id, lng, lat |
| RouteRequest | [backend/app/modules/design/schemas.py:83](../../../backend/app/modules/design/schemas.py#L83) | BaseModel | start, end |
| GenerateRequest | [backend/app/modules/design/schemas.py:90](../../../backend/app/modules/design/schemas.py#L90) | BaseModel | engine_config, replace |
| ImportRunRequest | [backend/app/modules/design/schemas.py:98](../../../backend/app/modules/design/schemas.py#L98) | BaseModel | run_id, replace |
| SnapRequest | [backend/app/modules/design/schemas.py:103](../../../backend/app/modules/design/schemas.py#L103) | BaseModel | lng, lat, radius_m, targets |
| SaveVersionRequest | [backend/app/modules/design/schemas.py:110](../../../backend/app/modules/design/schemas.py#L110) | BaseModel | label |
| FieldChangeRequest | [backend/app/modules/form_builder/migration_router.py:66](../../../backend/app/modules/form_builder/migration_router.py#L66) | BaseModel | action, field_id, from_type, from_options |
| MigrationPreviewRequest | [backend/app/modules/form_builder/migration_router.py:77](../../../backend/app/modules/form_builder/migration_router.py#L77) | BaseModel | changes |
| SchemaCreate | [backend/app/modules/form_builder/router.py:215](../../../backend/app/modules/form_builder/router.py#L215) | BaseModel | name, machine_name, description, module, icon, color |
| SchemaUpdate | [backend/app/modules/form_builder/router.py:240](../../../backend/app/modules/form_builder/router.py#L240) | BaseModel | name, description, icon, color, module |
| PublishRequest | [backend/app/modules/form_builder/router.py:255](../../../backend/app/modules/form_builder/router.py#L255) | BaseModel | changelog |
| FieldCreate | [backend/app/modules/form_builder/router.py:570](../../../backend/app/modules/form_builder/router.py#L570) | BaseModel | field_key, label, field_type, placeholder, help_text, display_order, is_required, is_unique, is_readonly, is_hidden, default_value, validation_rules, options, conditional_logic, role_visibility, role_editable, stage_visible_from, stage_required_at, department_owner, width, section_group |
| FieldUpdate | [backend/app/modules/form_builder/router.py:617](../../../backend/app/modules/form_builder/router.py#L617) | BaseModel | label, placeholder, help_text, display_order, is_required, is_unique, is_readonly, is_hidden, default_value, validation_rules, options, conditional_logic, role_visibility, role_editable, stage_visible_from, stage_required_at, department_owner, width, section_group |
| ReorderRequest | [backend/app/modules/form_builder/router.py:646](../../../backend/app/modules/form_builder/router.py#L646) | BaseModel | order |
| AssociationCreate | [backend/app/modules/form_builder/submission_router.py:265](../../../backend/app/modules/form_builder/submission_router.py#L265) | BaseModel | schema_id, schema_version_id, context_type, context_id, context_label, is_mandatory, display_order, trigger_event, auto_populate_fields |
| AssociationUpdate | [backend/app/modules/form_builder/submission_router.py:291](../../../backend/app/modules/form_builder/submission_router.py#L291) | BaseModel | context_label, is_mandatory, display_order, trigger_event, auto_populate_fields |
| SubmitRequest | [backend/app/modules/form_builder/submission_router.py:498](../../../backend/app/modules/form_builder/submission_router.py#L498) | BaseModel | schema_id, entity_type, entity_id, association_id, data, draft_id, pipeline_stage_order |
| DraftSaveRequest | [backend/app/modules/form_builder/submission_router.py:508](../../../backend/app/modules/form_builder/submission_router.py#L508) | BaseModel | schema_id, entity_type, entity_id, association_id, data, draft_id, pipeline_stage_order |
| ValidateRequest | [backend/app/modules/form_builder/submission_router.py:518](../../../backend/app/modules/form_builder/submission_router.py#L518) | BaseModel | schema_id, data, pipeline_stage_order, is_draft |
| RejectRequest | [backend/app/modules/form_builder/submission_router.py:525](../../../backend/app/modules/form_builder/submission_router.py#L525) | BaseModel | reason |
| FieldCreate | [backend/app/modules/forms/router.py:131](../../../backend/app/modules/forms/router.py#L131) | BaseModel | field_key, field_type, label, placeholder, help_text, required, field_order, options, validation_rules |
| FieldUpdate | [backend/app/modules/forms/router.py:157](../../../backend/app/modules/forms/router.py#L157) | BaseModel | label, placeholder, help_text, required, field_order, options, validation_rules |
| ReorderRequest | [backend/app/modules/forms/router.py:167](../../../backend/app/modules/forms/router.py#L167) | BaseModel | order |
| DependencyCreate | [backend/app/modules/forms/router.py:301](../../../backend/app/modules/forms/router.py#L301) | BaseModel | source_field_key, target_field_key, condition_operator, condition_value, action |
| SubmitFormRequest | [backend/app/modules/forms/router.py:380](../../../backend/app/modules/forms/router.py#L380) | BaseModel | context, entity_type, entity_id, submitted_data |
| RunCreate | [backend/app/modules/fttx_designer/router.py:60](../../../backend/app/modules/fttx_designer/router.py#L60) | BaseModel | name, config |
| RunRerunIn | [backend/app/modules/fttx_designer/router.py:65](../../../backend/app/modules/fttx_designer/router.py#L65) | BaseModel | config_overrides |
| RunOut | [backend/app/modules/fttx_designer/router.py:69](../../../backend/app/modules/fttx_designer/router.py#L69) | BaseModel | id, tenant_id, name, status, config, progress_pct, progress_message, error_message, celery_task_id, result_summary, created_by, created_at, updated_at, started_at, completed_at, uploaded_layer_keys |
| RunStatusOut | [backend/app/modules/fttx_designer/router.py:112](../../../backend/app/modules/fttx_designer/router.py#L112) | BaseModel | id, status, progress_pct, progress_message, error_message, result_summary |
| LayerUploadIn | [backend/app/modules/fttx_designer/router.py:121](../../../backend/app/modules/fttx_designer/router.py#L121) | BaseModel | layer_key, original_filename, geojson |
| LayerOut | [backend/app/modules/fttx_designer/router.py:147](../../../backend/app/modules/fttx_designer/router.py#L147) | BaseModel | id, run_id, layer_key, original_filename, feature_count, uploaded_at, property_keys |
| ResultsOut | [backend/app/modules/fttx_designer/router.py:172](../../../backend/app/modules/fttx_designer/router.py#L172) | BaseModel | run_id, output_layers, boq_rows, boq_fdt_rows, optical_loss_summary, project_identity, created_at |
| DedReportOut | [backend/app/modules/fttx_designer/router.py:197](../../../backend/app/modules/fttx_designer/router.py#L197) | BaseModel | filename, docx_base64, warnings_filename, warnings_text |
| SiteCreate | [backend/app/modules/infrastructure/router.py:47](../../../backend/app/modules/infrastructure/router.py#L47) | BaseModel | name, site_type, address, latitude, longitude, region_id, status, notes |
| SiteUpdate | [backend/app/modules/infrastructure/router.py:58](../../../backend/app/modules/infrastructure/router.py#L58) | BaseModel | name, site_type, address, latitude, longitude, region_id, status, notes |
| SiteOut | [backend/app/modules/infrastructure/router.py:69](../../../backend/app/modules/infrastructure/router.py#L69) | BaseModel | id, tenant_id, name, site_type, address, latitude, longitude, region_id, status, notes, created_by, created_at, updated_at |
| NodeCreate | [backend/app/modules/infrastructure/router.py:101](../../../backend/app/modules/infrastructure/router.py#L101) | BaseModel | name, node_type, site_id, manufacturer, model, ip_address, port_count, status, meta |
| NodeUpdate | [backend/app/modules/infrastructure/router.py:113](../../../backend/app/modules/infrastructure/router.py#L113) | BaseModel | name, node_type, site_id, manufacturer, model, ip_address, port_count, status, meta |
| NodeOut | [backend/app/modules/infrastructure/router.py:125](../../../backend/app/modules/infrastructure/router.py#L125) | BaseModel | id, tenant_id, site_id, name, node_type, manufacturer, model, ip_address, port_count, status, meta, created_by, created_at, updated_at |
| RouteCreate | [backend/app/modules/infrastructure/router.py:157](../../../backend/app/modules/infrastructure/router.py#L157) | BaseModel | from_node_id, to_node_id, cable_type, length_km, capacity_gbps, status, installed_at, notes |
| RouteUpdate | [backend/app/modules/infrastructure/router.py:168](../../../backend/app/modules/infrastructure/router.py#L168) | BaseModel | cable_type, length_km, capacity_gbps, status, installed_at, notes |
| RouteOut | [backend/app/modules/infrastructure/router.py:177](../../../backend/app/modules/infrastructure/router.py#L177) | BaseModel | id, tenant_id, from_node_id, to_node_id, cable_type, length_km, capacity_gbps, status, installed_at, notes, created_by, created_at |
| PortCreate | [backend/app/modules/infrastructure/router.py:710](../../../backend/app/modules/infrastructure/router.py#L710) | BaseModel | node_id, port_number, port_type, total_capacity, used_capacity, status |
| PortUpdate | [backend/app/modules/infrastructure/router.py:719](../../../backend/app/modules/infrastructure/router.py#L719) | BaseModel | port_type, total_capacity, used_capacity, status |
| RowError | [backend/app/modules/infrastructure/schemas.py:16](../../../backend/app/modules/infrastructure/schemas.py#L16) | BaseModel | row, field, value, error |
| FileValidationResult | [backend/app/modules/infrastructure/schemas.py:25](../../../backend/app/modules/infrastructure/schemas.py#L25) | BaseModel | valid, errors |
| HeaderValidationResult | [backend/app/modules/infrastructure/schemas.py:30](../../../backend/app/modules/infrastructure/schemas.py#L30) | BaseModel | valid, missing_columns |
| RowValidationResult | [backend/app/modules/infrastructure/schemas.py:37](../../../backend/app/modules/infrastructure/schemas.py#L37) | BaseModel | valid, errors, warnings, is_duplicate |
| DuplicateRef | [backend/app/modules/infrastructure/schemas.py:46](../../../backend/app/modules/infrastructure/schemas.py#L46) | BaseModel | row, key |
| ValidationSummary | [backend/app/modules/infrastructure/schemas.py:51](../../../backend/app/modules/infrastructure/schemas.py#L51) | BaseModel | session_id, asset_type, status, total_rows, valid_rows, duplicate_rows, error_rows, warnings, errors, duplicates |
| CommitResult | [backend/app/modules/infrastructure/schemas.py:66](../../../backend/app/modules/infrastructure/schemas.py#L66) | BaseModel | session_id, committed_rows, status, error |
| DeletionValidationResult | [backend/app/modules/infrastructure/schemas.py:75](../../../backend/app/modules/infrastructure/schemas.py#L75) | BaseModel | valid, asset_type, total_rows, errors, keys |
| MatchResult | [backend/app/modules/infrastructure/schemas.py:83](../../../backend/app/modules/infrastructure/schemas.py#L83) | BaseModel | key, status, asset_id, reason |
| DeletionResult | [backend/app/modules/infrastructure/schemas.py:90](../../../backend/app/modules/infrastructure/schemas.py#L90) | BaseModel | session_id, deleted_rows, cascaded_rows, status, error |
| PointGeometry | [backend/app/modules/network/schemas.py:21](../../../backend/app/modules/network/schemas.py#L21) | BaseModel | type, coordinates |
| AssetCreate | [backend/app/modules/network/schemas.py:52](../../../backend/app/modules/network/schemas.py#L52) | BaseModel | asset_code, asset_type, name, description, geometry, lifecycle_status, attributes, capacity, used_capacity, parent_id, project_id |
| AssetUpdate | [backend/app/modules/network/schemas.py:84](../../../backend/app/modules/network/schemas.py#L84) | BaseModel | asset_code, name, description, geometry, lifecycle_status, attributes, capacity, used_capacity, parent_id, project_id |
| AssetRef | [backend/app/modules/network/schemas.py:113](../../../backend/app/modules/network/schemas.py#L113) | BaseModel | id, asset_code, asset_type, name |
| AssetSummary | [backend/app/modules/network/schemas.py:120](../../../backend/app/modules/network/schemas.py#L120) | BaseModel | id, asset_code, asset_type, name, lifecycle_status, lng, lat |
| AssetOut | [backend/app/modules/network/schemas.py:131](../../../backend/app/modules/network/schemas.py#L131) | BaseModel | id, asset_code, asset_type, name, description, lifecycle_status, creation_method, geometry, lng, lat, attributes, capacity, used_capacity, parent, children_count, project_id, design_id, lineage_id, source_table, allowed_transitions, created_at, updated_at |
| BackfillOut | [backend/app/modules/network/schemas.py:156](../../../backend/app/modules/network/schemas.py#L156) | BaseModel | mirrored, skipped |
| LineGeometry | [backend/app/modules/network/schemas.py:163](../../../backend/app/modules/network/schemas.py#L163) | BaseModel | type, coordinates |
| CableCreate | [backend/app/modules/network/schemas.py:186](../../../backend/app/modules/network/schemas.py#L186) | BaseModel | asset_code, cable_category, name, description, geometry, route_method, fiber_count, installation_type, lifecycle_status, source_asset_id, dest_asset_id, attributes |
| CableUpdate | [backend/app/modules/network/schemas.py:227](../../../backend/app/modules/network/schemas.py#L227) | BaseModel | asset_code, name, description, geometry, fiber_count, installation_type, lifecycle_status, source_asset_id, dest_asset_id, attributes |
| CableSummary | [backend/app/modules/network/schemas.py:253](../../../backend/app/modules/network/schemas.py#L253) | BaseModel | id, asset_code, cable_category, name, lifecycle_status, length_m, fiber_count |
| CableOut | [backend/app/modules/network/schemas.py:263](../../../backend/app/modules/network/schemas.py#L263) | BaseModel | id, asset_code, cable_category, name, description, lifecycle_status, creation_method, route_method, installation_type, fiber_count, length_m, geometry, midpoint, bbox, source, dest, attributes, project_id, design_id, lineage_id, source_table, allowed_transitions, created_at, updated_at |
| ConnectionCreate | [backend/app/modules/network/schemas.py:292](../../../backend/app/modules/network/schemas.py#L292) | BaseModel | source_asset_id, dest_asset_id, connection_type, via_cable_id |
| CableRef | [backend/app/modules/network/schemas.py:308](../../../backend/app/modules/network/schemas.py#L308) | BaseModel | id, asset_code, cable_category, length_m |
| ConnectionOut | [backend/app/modules/network/schemas.py:315](../../../backend/app/modules/network/schemas.py#L315) | BaseModel | id, connection_type, lifecycle_status, derived_from, peer, via_cable |
| AssetConnections | [backend/app/modules/network/schemas.py:325](../../../backend/app/modules/network/schemas.py#L325) | BaseModel | upstream, downstream |
| TraceAsset | [backend/app/modules/network/schemas.py:330](../../../backend/app/modules/network/schemas.py#L330) | BaseModel | id, asset_code, asset_type, name, lifecycle_status, lng, lat |
| TraceHop | [backend/app/modules/network/schemas.py:340](../../../backend/app/modules/network/schemas.py#L340) | BaseModel | asset, depth, from_id, connection_type, via_cable |
| TraceOut | [backend/app/modules/network/schemas.py:348](../../../backend/app/modules/network/schemas.py#L348) | BaseModel | direction, start_id, hops, path_ids, root, reached_root, path_length_m, counts_by_type, customers, truncated, geometry |
| UtilisationOut | [backend/app/modules/network/schemas.py:363](../../../backend/app/modules/network/schemas.py#L363) | BaseModel | capacity, used, available, pct, state, basis, capacity_label |
| FibreOut | [backend/app/modules/network/schemas.py:373](../../../backend/app/modules/network/schemas.py#L373) | BaseModel | fiber_no, tube_no, position, colour, colour_hex, tube_colour, tube_colour_hex, status, recorded |
| FibreUpdate | [backend/app/modules/network/schemas.py:385](../../../backend/app/modules/network/schemas.py#L385) | BaseModel | status |
| CreateWorkflowRequest | [backend/app/modules/organisation/workflow_router.py:27](../../../backend/app/modules/organisation/workflow_router.py#L27) | BaseModel | name, description, trigger_dept_id |
| UpdateWorkflowRequest | [backend/app/modules/organisation/workflow_router.py:33](../../../backend/app/modules/organisation/workflow_router.py#L33) | BaseModel | name, description |
| AddEdgeRequest | [backend/app/modules/organisation/workflow_router.py:38](../../../backend/app/modules/organisation/workflow_router.py#L38) | BaseModel | from_dept_id, to_dept_id, edge_order, label, is_parallel, parallel_group_id, gate_requires_group, can_push_back, expected_days |
| UpdateEdgeRequest | [backend/app/modules/organisation/workflow_router.py:50](../../../backend/app/modules/organisation/workflow_router.py#L50) | BaseModel | label, is_parallel, parallel_group_id, gate_requires_group, can_push_back, expected_days, edge_order |
| PipelineTemplateStageCreate | [backend/app/modules/projects/schemas.py:14](../../../backend/app/modules/projects/schemas.py#L14) | BaseModel | stage_order, stage_name, department_id, is_required, is_parallel, parallel_gate_stage_order, expected_duration_days |
| PipelineTemplateCreate | [backend/app/modules/projects/schemas.py:24](../../../backend/app/modules/projects/schemas.py#L24) | BaseModel | name, description, stages |
| PipelineTemplateStageResponse | [backend/app/modules/projects/schemas.py:30](../../../backend/app/modules/projects/schemas.py#L30) | BaseModel | id, template_id, stage_order, stage_name, department_id, department_name, is_required, is_parallel, parallel_gate_stage_order, expected_duration_days |
| PipelineTemplateResponse | [backend/app/modules/projects/schemas.py:45](../../../backend/app/modules/projects/schemas.py#L45) | BaseModel | id, name, description, is_active, stages, created_at |
| ProjectPipelineStageResponse | [backend/app/modules/projects/schemas.py:57](../../../backend/app/modules/projects/schemas.py#L57) | BaseModel | id, project_id, stage_order, stage_name, department_id, department_name, status, assigned_to_user_id, entered_at, exited_at, pushed_back_reason, duration_days, comments |
| AdvanceStageRequest | [backend/app/modules/projects/schemas.py:76](../../../backend/app/modules/projects/schemas.py#L76) | BaseModel | comment |
| PushBackRequest | [backend/app/modules/projects/schemas.py:80](../../../backend/app/modules/projects/schemas.py#L80) | BaseModel | reason, comment |
| StageCommentCreate | [backend/app/modules/projects/schemas.py:86](../../../backend/app/modules/projects/schemas.py#L86) | BaseModel | body, comment_type |
| ProjectStageCommentResponse | [backend/app/modules/projects/schemas.py:91](../../../backend/app/modules/projects/schemas.py#L91) | BaseModel | id, stage_id, author_user_id, author_name, body, comment_type, created_at |
| ProjectPipelineResponse | [backend/app/modules/projects/schemas.py:104](../../../backend/app/modules/projects/schemas.py#L104) | BaseModel | project_id, project_name, pipeline_template_id, pipeline_template_name, pipeline_status, current_stage, all_stages, can_advance, can_push_back, current_stage_approval, stage_requires_approval, missing_required_fields |
| DeptCreate | [backend/app/modules/settings/router.py:33](../../../backend/app/modules/settings/router.py#L33) | BaseModel | name, parent_id, head_user_id |
| DeptUpdate | [backend/app/modules/settings/router.py:39](../../../backend/app/modules/settings/router.py#L39) | BaseModel | name, parent_id, head_user_id |
| DeptFeatureGrant | [backend/app/modules/settings/router.py:45](../../../backend/app/modules/settings/router.py#L45) | BaseModel | feature_key, min_role_level |
| RoleCreate | [backend/app/modules/settings/router.py:50](../../../backend/app/modules/settings/router.py#L50) | BaseModel | name, level, description |
| RegionCreate | [backend/app/modules/settings/router.py:56](../../../backend/app/modules/settings/router.py#L56) | BaseModel | name, code, parent_id |
| OrgSettingsUpdate | [backend/app/modules/settings/router.py:62](../../../backend/app/modules/settings/router.py#L62) | BaseModel | name, timezone, logo_url |
| OrgBrandUpdate | [backend/app/modules/settings/router.py:68](../../../backend/app/modules/settings/router.py#L68) | BaseModel | primary_color, logo_url, favicon_url, company_tagline |
| PipelineCreate | [backend/app/modules/settings/router.py:75](../../../backend/app/modules/settings/router.py#L75) | BaseModel | name, description |
| PipelineStageUpsert | [backend/app/modules/settings/router.py:80](../../../backend/app/modules/settings/router.py#L80) | BaseModel | stage_order, stage_name, department_id, is_required, is_parallel, expected_duration_days |
| PipelineStagesUpdate | [backend/app/modules/settings/router.py:89](../../../backend/app/modules/settings/router.py#L89) | BaseModel | stages |
| SmartOLTConfigUpdate | [backend/app/modules/settings/router.py:617](../../../backend/app/modules/settings/router.py#L617) | BaseModel | api_key, api_url, webhook_secret, polling_enabled, polling_interval_secs, severity_thresholds |
| OltMapCreate | [backend/app/modules/settings/router.py:626](../../../backend/app/modules/settings/router.py#L626) | BaseModel | smartolt_olt_id, olt_name, region_id, latitude, longitude |
| IntegrationConfigSave | [backend/app/modules/settings/router.py:791](../../../backend/app/modules/settings/router.py#L791) | BaseModel | config |
| NotificationRuleCreate | [backend/app/modules/settings/router.py:868](../../../backend/app/modules/settings/router.py#L868) | BaseModel | name, min_severity, min_subscribers, channels, message_template, is_auto, is_active |
| NotificationRuleUpdate | [backend/app/modules/settings/router.py:878](../../../backend/app/modules/settings/router.py#L878) | BaseModel | name, min_severity, min_subscribers, channels, message_template, is_auto, is_active |
| MonitoringConfigCreate | [backend/app/modules/settings/router.py:997](../../../backend/app/modules/settings/router.py#L997) | BaseModel | entity_type, entity_id, warn_threshold_pct, critical_threshold_pct, check_interval_minutes, alert_channels, assigned_role_level, is_active |
| MonitoringConfigUpdate | [backend/app/modules/settings/router.py:1008](../../../backend/app/modules/settings/router.py#L1008) | BaseModel | warn_threshold_pct, critical_threshold_pct, check_interval_minutes, alert_channels, assigned_role_level, is_active |
| AlertRuleCreate | [backend/app/modules/settings/router.py:1017](../../../backend/app/modules/settings/router.py#L1017) | BaseModel | name, condition_field, operator, threshold_value, severity, action_type, action_params, is_active |
| AlertRuleUpdate | [backend/app/modules/settings/router.py:1028](../../../backend/app/modules/settings/router.py#L1028) | BaseModel | name, condition_field, operator, threshold_value, severity, action_type, action_params, is_active |
| ShiftCreate | [backend/app/modules/shifts/router.py:33](../../../backend/app/modules/shifts/router.py#L33) | BaseModel | name, shift_type, start_time, end_time, color |
| AssignmentCreate | [backend/app/modules/shifts/router.py:41](../../../backend/app/modules/shifts/router.py#L41) | BaseModel | shift_id, user_id, date, notes |
| AssignmentStatusUpdate | [backend/app/modules/shifts/router.py:48](../../../backend/app/modules/shifts/router.py#L48) | BaseModel | status |
| HandoverCommentCreate | [backend/app/modules/shifts/router.py:52](../../../backend/app/modules/shifts/router.py#L52) | BaseModel | body |
| SwapRequestCreate | [backend/app/modules/shifts/router.py:56](../../../backend/app/modules/shifts/router.py#L56) | BaseModel | from_assignment_id, to_user_id, reason |
| SwapRequestRespond | [backend/app/modules/shifts/router.py:62](../../../backend/app/modules/shifts/router.py#L62) | BaseModel | status |
| ReassignmentRequestCreate | [backend/app/modules/shifts/router.py:66](../../../backend/app/modules/shifts/router.py#L66) | BaseModel | reason |
| ReassignmentDecision | [backend/app/modules/shifts/router.py:70](../../../backend/app/modules/shifts/router.py#L70) | BaseModel | status, review_reason, new_assignee_id |
| RoleOut | [backend/app/modules/staff/schemas.py:13](../../../backend/app/modules/staff/schemas.py#L13) | BaseModel | id, name, level, is_system_role |
| DeptOut | [backend/app/modules/staff/schemas.py:22](../../../backend/app/modules/staff/schemas.py#L22) | BaseModel | id, name |
| TeamOut | [backend/app/modules/staff/schemas.py:29](../../../backend/app/modules/staff/schemas.py#L29) | BaseModel | id, name, department_id |
| RegionOut | [backend/app/modules/staff/schemas.py:37](../../../backend/app/modules/staff/schemas.py#L37) | BaseModel | id, name, code |
| StaffSummary | [backend/app/modules/staff/schemas.py:45](../../../backend/app/modules/staff/schemas.py#L45) | BaseModel | id, staff_code, first_name, last_name |
| StaffProfileOut | [backend/app/modules/staff/schemas.py:58](../../../backend/app/modules/staff/schemas.py#L58) | BaseModel | id, user_id, staff_code, first_name, last_name, phone, job_title, skill_category, specialization, employment_type, status, olt_domain, work_location, outage_responsibility, mec_responsibility, approval_authority_level, notes, joined_at, end_date, created_at, role, department, team, region, username, email, last_login_at, is_active |
| CreateStaffRequest | [backend/app/modules/staff/schemas.py:95](../../../backend/app/modules/staff/schemas.py#L95) | BaseModel | first_name, last_name, email, phone, username, staff_code, invite_method, temporary_password, department_id, team_id, manager_user_id, role_id, job_title, employment_type, permission_profile, scope_level, allowed_dashboards, region_id, olt_domain, project_unit, outage_responsibility, mec_responsibility, approval_authority_level, work_location, specialization, notes, status, joined_at, end_date |
| UpdateStaffRequest | [backend/app/modules/staff/schemas.py:193](../../../backend/app/modules/staff/schemas.py#L193) | BaseModel | role_id, department_id, employment_type, phone, job_title, skill_category, specialization, team_id, manager_user_id, region_id, olt_domain, work_location, outage_responsibility, mec_responsibility, approval_authority_level, notes, joined_at, end_date |
| UpdateStatusRequest | [backend/app/modules/staff/schemas.py:222](../../../backend/app/modules/staff/schemas.py#L222) | BaseModel | status |
| StaffResponse | [backend/app/modules/staff/schemas.py:234](../../../backend/app/modules/staff/schemas.py#L234) | BaseModel | success, data |
| StaffListResponse | [backend/app/modules/staff/schemas.py:241](../../../backend/app/modules/staff/schemas.py#L241) | BaseModel | success, data |
| CreateTaskRequest | [backend/app/modules/tasks/router.py:51](../../../backend/app/modules/tasks/router.py#L51) | BaseModel | title, task_scope, description, priority, status, deadline, department_id, project_id, assignee_user_id, responsible_user_id, pipeline_id, stage_id, dependent_task_ids, tags, estimated_hours, source_app, archive_refs |
| BlockRequest | [backend/app/modules/tasks/router.py:102](../../../backend/app/modules/tasks/router.py#L102) | BaseModel | block_reason |
| UpdateStatusRequest | [backend/app/modules/tasks/router.py:106](../../../backend/app/modules/tasks/router.py#L106) | BaseModel | status |
| AddCommentRequest | [backend/app/modules/tasks/router.py:110](../../../backend/app/modules/tasks/router.py#L110) | BaseModel | body, type, mentions, parent_id |
| TransitionRequest | [backend/app/modules/tasks/router.py:123](../../../backend/app/modules/tasks/router.py#L123) | BaseModel | to_status, comment, to_stage_id |
| AddDependencyRequest | [backend/app/modules/tasks/router.py:129](../../../backend/app/modules/tasks/router.py#L129) | BaseModel | depends_on_task_id |
| AssignRequest | [backend/app/modules/tasks/router.py:133](../../../backend/app/modules/tasks/router.py#L133) | BaseModel | assignee_user_id, note, skill_match |
| ReassignRequest | [backend/app/modules/tasks/router.py:139](../../../backend/app/modules/tasks/router.py#L139) | BaseModel | to_user_id, reason |
| ForwardRequest | [backend/app/modules/tasks/router.py:144](../../../backend/app/modules/tasks/router.py#L144) | BaseModel | to_user_id, note |
| ForwardDeptRequest | [backend/app/modules/tasks/router.py:149](../../../backend/app/modules/tasks/router.py#L149) | BaseModel | to_dept_id, note |
| PushBackRequest | [backend/app/modules/tasks/router.py:154](../../../backend/app/modules/tasks/router.py#L154) | BaseModel | to_user_id, reason |
| ReturnDeptRequest | [backend/app/modules/tasks/router.py:159](../../../backend/app/modules/tasks/router.py#L159) | BaseModel | reason |
| EscalateRequest | [backend/app/modules/tasks/router.py:163](../../../backend/app/modules/tasks/router.py#L163) | BaseModel | note |
| RejectDoneRequest | [backend/app/modules/tasks/router.py:167](../../../backend/app/modules/tasks/router.py#L167) | BaseModel | reason |
| SoftDeleteRequest | [backend/app/modules/tasks/router.py:171](../../../backend/app/modules/tasks/router.py#L171) | BaseModel | reason |
| TenantRegisterRequest | [backend/app/modules/tenants/schemas.py:20](../../../backend/app/modules/tenants/schemas.py#L20) | BaseModel | org_name, admin_email, admin_password, plan |
| TenantResponse | [backend/app/modules/tenants/schemas.py:39](../../../backend/app/modules/tenants/schemas.py#L39) | BaseModel | id, name, slug, plan, max_users, is_active |
| TenantSettingsUpdate | [backend/app/modules/tenants/schemas.py:50](../../../backend/app/modules/tenants/schemas.py#L50) | BaseModel | name, plan, settings |
| CreateKeyRequest | [backend/app/modules/webhooks/router.py:129](../../../backend/app/modules/webhooks/router.py#L129) | BaseModel | app_name |

## Database table models

Fields are declared on this class; inherited fields require following its bases. Request, response and internal schemas are included and are not all user-facing forms.

| Class | Source | Bases / table | Declared fields |
|---|---|---|---|
| ActivityTimeline | [backend/app/modules/activity/models.py:18](../../../backend/app/modules/activity/models.py#L18) | activity_timeline | id, tenant_id, entity_type, entity_id, event_type, actor_id, body, from_state, to_state, meta, created_at |
| Role | [backend/app/modules/all_modules.py:96](../../../backend/app/modules/all_modules.py#L96) | roles | id, tenant_id, name, level, is_system_role, description, users |
| UserScope | [backend/app/modules/all_modules.py:108](../../../backend/app/modules/all_modules.py#L108) | user_scopes | id, tenant_id, user_id, scope_type, scope_reference_id, granted_by, created_at, user |
| UserRoleHistory | [backend/app/modules/all_modules.py:121](../../../backend/app/modules/all_modules.py#L121) | user_role_history | id, user_id, old_role_id, new_role_id, changed_by, changed_at |
| OutageIncident | [backend/app/modules/all_modules.py:213](../../../backend/app/modules/all_modules.py#L213) | outage_incidents | id, tenant_id, reference, title, description, severity, status, region_id, olt_reference, reported_by, resolved_at, created_at, updated_at, source, smartolt_event_id, affected_customer_ids, affected_subscribers, sla_deadline, breached_sla, linked_task_id |
| StaffOnboardingRequest | [backend/app/modules/all_modules.py:420](../../../backend/app/modules/all_modules.py#L420) | staff_onboarding_requests | id, tenant_id, requested_by, proposed_first_name, proposed_last_name, proposed_email, proposed_role_id, department_id, team_id, justification, approval_status, manager_approved_by, manager_approved_at, manager_rejection_reason, approved_by, approved_at, provisioned_user_id, created_at |
| Notification | [backend/app/modules/all_modules.py:624](../../../backend/app/modules/all_modules.py#L624) | notifications | id, tenant_id, recipient_id, type, title, body, is_read, action_url, created_at, notification_category, related_task_id, related_project_id, related_dept_id, sender_id |
| AuditLog | [backend/app/modules/audit/router.py:27](../../../backend/app/modules/audit/router.py#L27) | audit_logs | id, tenant_id, actor_id, action, target_type, target_id, before_state, after_state, ip_address, user_agent, request_id, role_level, endpoint, filters, columns, row_count, status, created_at |
| LegacyFieldDefinition | [backend/app/modules/customers/models.py:28](../../../backend/app/modules/customers/models.py#L28) | legacy_field_definitions | id, tenant_id, form_schema_id, key, label, field_type, validation_rules, is_required, owner_department_id, visible_from_stage_order, roles_can_edit, field_order, is_deleted, created_at, updated_at |
| FieldVisibilityRule | [backend/app/modules/customers/models.py:62](../../../backend/app/modules/customers/models.py#L62) | field_visibility_rules | id, tenant_id, field_definition_id, stage_order, department_id, is_required_to_advance, created_at |
| Customer | [backend/app/modules/customers/models.py:81](../../../backend/app/modules/customers/models.py#L81) | customers | id, tenant_id, first_name, last_name, email, phone, address, status, source_app, external_ref_id, created_by, assigned_department_id, is_deleted, deleted_at, deleted_by, created_at, updated_at |
| CustomerFieldValue | [backend/app/modules/customers/models.py:109](../../../backend/app/modules/customers/models.py#L109) | customer_field_values | id, tenant_id, customer_id, field_definition_id, value, department_id, updated_by, created_at, updated_at |
| CustomerFormSubmission | [backend/app/modules/customers/models.py:128](../../../backend/app/modules/customers/models.py#L128) | customer_form_submissions | id, tenant_id, customer_id, form_schema_id, submitted_data, submitted_by, stage, submitted_at |
| CustomerAuditLog | [backend/app/modules/customers/models.py:143](../../../backend/app/modules/customers/models.py#L143) | customer_audit_log | id, tenant_id, customer_id, actor_id, action, field_key, old_value, new_value, created_at |
| PaymentRequest | [backend/app/modules/customers/models.py:161](../../../backend/app/modules/customers/models.py#L161) | payment_requests | id, tenant_id, customer_id, amount, currency, payment_link, status, expires_at, provider_reference, created_at, updated_at |
| PaymentConfirmation | [backend/app/modules/customers/models.py:182](../../../backend/app/modules/customers/models.py#L182) | payment_confirmations | id, tenant_id, payment_request_id, confirmed_by_app, confirmation_payload, confirmed_at |
| ExternalTaskLog | [backend/app/modules/customers/models.py:197](../../../backend/app/modules/customers/models.py#L197) | external_task_logs | id, tenant_id, source_app, payload, status, error, processed_at, external_ref_id, created_at |
| Design | [backend/app/modules/design/models.py:56](../../../backend/app/modules/design/models.py#L56) | designs | id, tenant_id, project_id, name, description, boundary, status, current_version_id, engine_config, boq_allowances, created_by, updated_by, created_at, updated_at, deleted_at, deleted_by |
| DesignInputUpload | [backend/app/modules/design/models.py:80](../../../backend/app/modules/design/models.py#L80) | design_input_uploads | id, tenant_id, design_id, layer_key, filename, file_hash, feature_count, mode, uploaded_by, uploaded_at |
| DesignInput | [backend/app/modules/design/models.py:95](../../../backend/app/modules/design/models.py#L95) | design_inputs | id, tenant_id, design_id, layer_key, geom, properties, upload_id, created_at |
| DesignVersion | [backend/app/modules/design/models.py:108](../../../backend/app/modules/design/models.py#L108) | design_versions | id, tenant_id, design_id, version_no, parent_version_id, creation_method, label, snapshot, boq_snapshot, validation_summary, optical_summary, snapshot_counts, frozen_at, created_by, created_at |
| DesignValidationIssue | [backend/app/modules/design/models.py:129](../../../backend/app/modules/design/models.py#L129) | design_validation_issues | id, tenant_id, design_id, version_id, severity, code, rule, message, asset_id, cable_id, geom, meta, created_at |
| DesignOperation | [backend/app/modules/design/models.py:148](../../../backend/app/modules/design/models.py#L148) | design_operations | id, tenant_id, design_id, seq, op, payload, inverse, created_by, created_at, undone_at |
| FormSchema | [backend/app/modules/form_builder/models.py:41](../../../backend/app/modules/form_builder/models.py#L41) | form_schemas | id, tenant_id, name, machine_name, description, module, status, current_version, icon, color, is_deleted, created_at, updated_at, created_by |
| FormSchemaVersion | [backend/app/modules/form_builder/models.py:70](../../../backend/app/modules/form_builder/models.py#L70) | form_schema_versions | id, schema_id, tenant_id, version_number, published_at, published_by, field_snapshot, changelog, is_current, created_at, created_by |
| FieldDefinition | [backend/app/modules/form_builder/models.py:95](../../../backend/app/modules/form_builder/models.py#L95) | field_definitions | id, schema_id, schema_version_id, tenant_id, field_key, label, placeholder, help_text, field_type, display_order, is_required, is_unique, is_readonly, is_hidden, default_value, validation_rules, options, conditional_logic, role_visibility, role_editable, stage_visible_from, stage_required_at, department_owner, width, section_group, is_deleted, created_at, updated_at, created_by |
| FormAssociation | [backend/app/modules/form_builder/models.py:144](../../../backend/app/modules/form_builder/models.py#L144) | form_associations | id, tenant_id, schema_id, schema_version_id, context_type, context_id, context_label, is_mandatory, display_order, trigger_event, auto_populate_fields, is_deleted, created_at, updated_at, created_by |
| FormSubmission | [backend/app/modules/form_builder/models.py:173](../../../backend/app/modules/form_builder/models.py#L173) | form_submissions | id, tenant_id, schema_id, schema_version_id, entity_type, entity_id, association_id, submitted_by, submitted_at, status, data, draft_data, approved_by, approved_at, rejection_reason, is_deleted, created_at, updated_at, created_by |
| SchemaMigrationHistory | [backend/app/modules/form_builder/models.py:207](../../../backend/app/modules/form_builder/models.py#L207) | schema_migration_history | id, tenant_id, schema_id, migration_name, plan_hash, alembic_revision, change_type, field_changes, table_name, forward_sql, rollback_sql, status, is_destructive, error_message, execution_duration_ms, applied_by, applied_at, rolled_back_at, rolled_back_by, created_at, created_by |
| LegacyFormSchema | [backend/app/modules/forms/models.py:29](../../../backend/app/modules/forms/models.py#L29) | legacy_form_schemas | id, tenant_id, context, version, is_published, is_active, title, description, department_id, created_by, created_at, updated_at |
| LegacyFormField | [backend/app/modules/forms/models.py:59](../../../backend/app/modules/forms/models.py#L59) | legacy_form_fields | id, tenant_id, schema_id, field_key, field_type, label, placeholder, help_text, required, field_order, options, validation_rules, created_at |
| LegacyFormFieldDependency | [backend/app/modules/forms/models.py:80](../../../backend/app/modules/forms/models.py#L80) | legacy_form_field_dependencies | id, tenant_id, schema_id, source_field_key, target_field_key, condition_operator, condition_value, action |
| LegacyFormSubmission | [backend/app/modules/forms/models.py:96](../../../backend/app/modules/forms/models.py#L96) | legacy_form_submissions | id, tenant_id, schema_id, entity_type, entity_id, submitted_by, submitted_data, submitted_at |
| FttxDesignRun | [backend/app/modules/fttx_designer/models.py:20](../../../backend/app/modules/fttx_designer/models.py#L20) | fttx_design_runs | id, tenant_id, name, status, config, progress_pct, progress_message, error_message, log_text, celery_task_id, result_summary, design_id, design_version_id, created_by, created_at, updated_at, started_at, completed_at, layers, output |
| FttxDesignRunLayer | [backend/app/modules/fttx_designer/models.py:57](../../../backend/app/modules/fttx_designer/models.py#L57) | fttx_design_run_layers | id, run_id, tenant_id, layer_key, original_filename, feature_count, geojson, uploaded_by, uploaded_at, run |
| FttxDesignRunOutput | [backend/app/modules/fttx_designer/models.py:75](../../../backend/app/modules/fttx_designer/models.py#L75) | fttx_design_run_outputs | id, run_id, tenant_id, output_layers, boq_rows, boq_fdt_rows, optical_loss_summary, project_identity, log_text, created_at, run |
| InfrastructureSite | [backend/app/modules/infrastructure/models.py:22](../../../backend/app/modules/infrastructure/models.py#L22) | infrastructure_sites | id, tenant_id, name, site_type, address, latitude, longitude, region_id, status, notes, created_by, created_at, updated_at, nodes |
| InfrastructureNode | [backend/app/modules/infrastructure/models.py:43](../../../backend/app/modules/infrastructure/models.py#L43) | infrastructure_nodes | id, tenant_id, site_id, name, node_type, manufacturer, model, ip_address, port_count, status, meta, created_by, created_at, updated_at, site |
| InfrastructureRoute | [backend/app/modules/infrastructure/models.py:65](../../../backend/app/modules/infrastructure/models.py#L65) | infrastructure_routes | id, tenant_id, from_node_id, to_node_id, cable_type, length_km, capacity_gbps, status, installed_at, notes, created_by, created_at |
| InfraPort | [backend/app/modules/infrastructure/models.py:85](../../../backend/app/modules/infrastructure/models.py#L85) | infra_ports | id, tenant_id, node_id, port_number, port_type, total_capacity, used_capacity, status, last_synced_at, created_at, updated_at |
| InfraSubscriber | [backend/app/modules/infrastructure/models.py:102](../../../backend/app/modules/infrastructure/models.py#L102) | infra_subscribers | id, tenant_id, customer_id, site_id, node_id, port_id, service_type, status, address, latitude, longitude, created_at, updated_at |
| InfraCapacityAlert | [backend/app/modules/infrastructure/models.py:121](../../../backend/app/modules/infrastructure/models.py#L121) | infra_capacity_alerts | id, tenant_id, site_id, node_id, alert_type, severity, threshold_pct, current_pct, message, is_resolved, resolved_at, linked_task_id, created_at |
| InfraMonitoringConfig | [backend/app/modules/infrastructure/models.py:140](../../../backend/app/modules/infrastructure/models.py#L140) | infra_monitoring_config | id, tenant_id, entity_type, entity_id, warn_threshold_pct, critical_threshold_pct, check_interval_minutes, alert_channels, assigned_role_level, is_active, created_at, updated_at |
| InfraAlertRule | [backend/app/modules/infrastructure/models.py:158](../../../backend/app/modules/infrastructure/models.py#L158) | infra_alert_rules | id, tenant_id, name, condition_field, operator, threshold_value, severity, action_type, action_params, is_active, created_at |
| InfraUploadSession | [backend/app/modules/infrastructure/models.py:183](../../../backend/app/modules/infrastructure/models.py#L183) | infrastructure_upload_sessions | id, tenant_id, asset_type, status, original_filename, file_hash, total_rows, valid_rows, duplicate_rows, error_rows, committed_rows, validation_errors, submitted_by, approved_by, submitted_at, approved_at, committed_at, staging_rows |
| InfraDeletionSession | [backend/app/modules/infrastructure/models.py:211](../../../backend/app/modules/infrastructure/models.py#L211) | infrastructure_deletion_sessions | id, tenant_id, asset_type, status, original_filename, total_rows, matched_rows, unmatched_rows, deleted_rows, cascaded_rows, cascade_preview, match_details, submitted_by, approved_by, submitted_at, approved_at, executed_at |
| Cabinet | [backend/app/modules/infrastructure/models.py:235](../../../backend/app/modules/infrastructure/models.py#L235) | cabinets | id, tenant_id, cabinet_id, capacity, number_tray, longitude, latitude, location, custom_data, is_deleted, created_by, upload_session_id, created_at, updated_at, splitters |
| OLT | [backend/app/modules/infrastructure/models.py:260](../../../backend/app/modules/infrastructure/models.py#L260) | olts | id, tenant_id, name, location_description, number_of_odf, longitude, latitude, location, custom_data, is_deleted, created_by, upload_session_id, created_at, updated_at |
| SplitterBox | [backend/app/modules/infrastructure/models.py:281](../../../backend/app/modules/infrastructure/models.py#L281) | splitter_boxes | id, tenant_id, box_id, input_ports, output_ports, splitter_level, splitter_type, number_customer, longitude, latitude, location, custom_data, parent_splitter_id, cabinet_id, is_deleted, created_by, upload_session_id, created_at, updated_at, cabinet, parent |
| InfraUploadStaging | [backend/app/modules/infrastructure/models.py:312](../../../backend/app/modules/infrastructure/models.py#L312) | infrastructure_upload_staging | id, session_id, tenant_id, asset_type, row_number, row_data, is_valid, is_duplicate, errors, committed, session |
| InfraAuditLog | [backend/app/modules/infrastructure/models.py:331](../../../backend/app/modules/infrastructure/models.py#L331) | infrastructure_audit_log | id, tenant_id, asset_type, asset_id, asset_key, action, session_id, actor_id, actor_label, timestamp, old_data, new_data |
| NetAsset | [backend/app/modules/network/models.py:51](../../../backend/app/modules/network/models.py#L51) | net_assets | id, tenant_id, asset_code, asset_type, name, description, geom, lifecycle_status, creation_method, parent_id, project_id, design_id, lineage_id, origin_design_id, attributes, capacity, used_capacity, source_table, source_id, created_by, updated_by, created_at, updated_at, deleted_at, deleted_by |
| NetCable | [backend/app/modules/network/models.py:83](../../../backend/app/modules/network/models.py#L83) | net_cables | id, tenant_id, asset_code, cable_category, name, description, geom, design_geom, asbuilt_geom, fiber_count, length_m, route_length_m, installed_length_m, installation_type, route_method, source_asset_id, dest_asset_id, lifecycle_status, creation_method, project_id, design_id, lineage_id, origin_design_id, attributes, source_table, source_id, created_by, updated_by, created_at, updated_at, deleted_at, deleted_by |
| NetPort | [backend/app/modules/network/models.py:124](../../../backend/app/modules/network/models.py#L124) | net_ports | id, tenant_id, asset_id, port_label, port_no, port_type, direction, total_capacity, used_capacity, status, attributes, source_table, source_id, created_at, updated_at |
| NetConnection | [backend/app/modules/network/models.py:145](../../../backend/app/modules/network/models.py#L145) | net_connections | id, tenant_id, source_asset_id, dest_asset_id, source_port_id, dest_port_id, via_cable_id, fiber_id, connection_type, lifecycle_status, design_id, attributes, source_table, source_id, created_by, created_at, updated_at, deleted_at, deleted_by |
| NetFiber | [backend/app/modules/network/models.py:177](../../../backend/app/modules/network/models.py#L177) | net_fibers | id, tenant_id, cable_id, fiber_no, status, attributes, created_at, updated_at |
| Department | [backend/app/modules/organisation/models.py:23](../../../backend/app/modules/organisation/models.py#L23) | departments | id, tenant_id, name, head_user_id, parent_id |
| Team | [backend/app/modules/organisation/models.py:34](../../../backend/app/modules/organisation/models.py#L34) | teams | id, tenant_id, name, department_id, lead_user_id |
| Region | [backend/app/modules/organisation/models.py:45](../../../backend/app/modules/organisation/models.py#L45) | regions | id, tenant_id, name, code, parent_id |
| DeptWorkflow | [backend/app/modules/organisation/models.py:56](../../../backend/app/modules/organisation/models.py#L56) | dept_workflows | id, tenant_id, name, description, trigger_dept_id, is_active, is_draft, version, created_by, published_at, created_at, updated_at, edges, trigger_dept |
| DeptWorkflowEdge | [backend/app/modules/organisation/models.py:93](../../../backend/app/modules/organisation/models.py#L93) | dept_workflow_edges | id, workflow_id, from_dept_id, to_dept_id, edge_order, label, is_parallel, parallel_group_id, gate_requires_group, can_push_back, expected_days, created_at, workflow, from_dept, to_dept |
| Project | [backend/app/modules/projects/models.py:16](../../../backend/app/modules/projects/models.py#L16) | projects | id, tenant_id, name, description, status, project_type, department_id, owner_id, created_by, completion_pct, due_date, pipeline_template_id, workflow_id, current_stage_id, pipeline_status, pipeline_started_at, pipeline_completed_at, ticket_number, source_task_id, source_app, auto_generated, customer_id, created_at, updated_at, pipeline_template, current_stage, pipeline_stages |
| PipelineTemplate | [backend/app/modules/projects/models.py:60](../../../backend/app/modules/projects/models.py#L60) | pipeline_templates | id, tenant_id, name, description, is_active, created_by, created_at, updated_at, stages, projects |
| PipelineTemplateStage | [backend/app/modules/projects/models.py:80](../../../backend/app/modules/projects/models.py#L80) | pipeline_template_stages | id, template_id, stage_order, stage_name, department_id, is_required, is_parallel, requires_approval, parallel_gate_stage_order, expected_duration_days, created_at, template |
| ProjectPipelineStage | [backend/app/modules/projects/models.py:100](../../../backend/app/modules/projects/models.py#L100) | project_pipeline_stages | id, project_id, template_stage_id, workflow_edge_id, stage_order, stage_name, department_id, status, assigned_to_user_id, entered_at, exited_at, pushed_back_reason, pushed_back_by, approved_by, created_at, updated_at, project, template_stage, comments |
| ProjectStageComment | [backend/app/modules/projects/models.py:129](../../../backend/app/modules/projects/models.py#L129) | project_stage_comments | id, project_id, stage_id, author_user_id, body, comment_type, attachments, created_at, stage |
| ProjectStageApproval | [backend/app/modules/projects/models.py:146](../../../backend/app/modules/projects/models.py#L146) | project_stage_approvals | id, tenant_id, project_id, stage_id, approver_id, approved_at, notes, created_at |
| StageFieldCompletion | [backend/app/modules/projects/models.py:160](../../../backend/app/modules/projects/models.py#L160) | stage_field_completion | id, tenant_id, project_id, stage_id, field_definition_id, is_complete, updated_at |
| Shift | [backend/app/modules/shifts/models.py:13](../../../backend/app/modules/shifts/models.py#L13) | shifts | id, tenant_id, name, shift_type, start_time, end_time, color, created_by, created_at |
| ShiftAssignment | [backend/app/modules/shifts/models.py:28](../../../backend/app/modules/shifts/models.py#L28) | shift_assignments | id, tenant_id, shift_id, user_id, date, status, notes, created_by, created_at |
| ShiftHandoverComment | [backend/app/modules/shifts/models.py:43](../../../backend/app/modules/shifts/models.py#L43) | shift_handover_comments | id, tenant_id, assignment_id, author_id, body, created_at |
| ShiftSwapRequest | [backend/app/modules/shifts/models.py:55](../../../backend/app/modules/shifts/models.py#L55) | shift_swap_requests | id, tenant_id, from_assignment_id, to_user_id, reason, status, responded_by, responded_at, created_by, created_at |
| ShiftReassignmentRequest | [backend/app/modules/shifts/models.py:71](../../../backend/app/modules/shifts/models.py#L71) | shift_reassignment_requests | id, tenant_id, assignment_id, requester_id, reason, status, reviewed_by, review_reason, new_assignee_id, created_at, reviewed_at |
| OutageNotificationRule | [backend/app/modules/shifts/models.py:88](../../../backend/app/modules/shifts/models.py#L88) | outage_notification_rules | id, tenant_id, name, min_severity, min_subscribers, channels, message_template, is_auto, is_active, created_by, created_at, updated_at |
| OutageNotificationLog | [backend/app/modules/shifts/models.py:106](../../../backend/app/modules/shifts/models.py#L106) | outage_notification_log | id, tenant_id, outage_id, rule_id, channel, recipient, status, error_message, sent_at |
| SmartOLTConfig | [backend/app/modules/smartolt/models.py:16](../../../backend/app/modules/smartolt/models.py#L16) | smartolt_config | id, tenant_id, api_key, api_url, webhook_secret, polling_enabled, polling_interval_secs, severity_thresholds, created_at, updated_at |
| SmartOLTOltMap | [backend/app/modules/smartolt/models.py:32](../../../backend/app/modules/smartolt/models.py#L32) | smartolt_olt_map | id, tenant_id, smartolt_olt_id, olt_name, region_id, latitude, longitude, is_active, last_synced_at |
| User | [backend/app/modules/staff/models.py:21](../../../backend/app/modules/staff/models.py#L21) | users | id, tenant_id, username, email, password_hash, role_id, is_active, is_deleted, last_login_at, created_at, updated_at, role, staff_profile, scopes |
| StaffProfile | [backend/app/modules/staff/models.py:51](../../../backend/app/modules/staff/models.py#L51) | staff_profiles | id, user_id, tenant_id, staff_code, first_name, last_name, phone, job_title, skill_category, specialization, employment_type, region_id, department_id, team_id, manager_user_id, approval_authority_level, olt_domain, work_location, outage_responsibility, mec_responsibility, status, notes, joined_at, end_date, efficiency_score, efficiency_computed_at, created_by, created_at, updated_at, user, department, team, region |
| Task | [backend/app/modules/tasks/models.py:99](../../../backend/app/modules/tasks/models.py#L99) | tasks | id, title, description, priority, status, previous_state, state_changed_at, deadline, department_id, project_id, assignee_user_id, responsible_user_id, pipeline_id, stage_id, created_by, tenant_id, block_reason, ticket_number, estimated_hours, form_submission_id, created_at, updated_at, task_scope, pipeline_stage, is_deleted, deleted_at, deleted_by, deletion_reason, source_app, assignee_confirmed_done, creator_approved_done, assignee_done_at, creator_approved_at, is_reopened, department, comments, tags, assignee, responsible_user |
| TaskComment | [backend/app/modules/tasks/models.py:175](../../../backend/app/modules/tasks/models.py#L175) | task_comments | id, task_id, author_user_id, body, type, mentions, parent_id, approval_action, is_resolved, created_at, updated_at, task, author |
| TaskTag | [backend/app/modules/tasks/models.py:196](../../../backend/app/modules/tasks/models.py#L196) | task_tags | task_id, tag, task |
| TaskDependency | [backend/app/modules/tasks/models.py:206](../../../backend/app/modules/tasks/models.py#L206) | task_dependencies | id, task_id, depends_on_task_id, created_at |
| TaskAuditEntry | [backend/app/modules/tasks/models.py:219](../../../backend/app/modules/tasks/models.py#L219) | task_audit_entries | id, task_id, actor_id, from_state, to_state, trigger_type, comment_id, note, created_at, actor |
| TaskAssignmentLog | [backend/app/modules/tasks/models.py:240](../../../backend/app/modules/tasks/models.py#L240) | task_assignment_logs | id, task_id, tenant_id, assigned_by, assigned_to, from_dept_id, to_dept_id, assignment_type, note, created_at, assigner, assignee |
| TaskRejectionLog | [backend/app/modules/tasks/models.py:260](../../../backend/app/modules/tasks/models.py#L260) | task_rejection_logs | id, task_id, tenant_id, rejected_by, rejection_type, from_dept_id, to_dept_id, reason, previous_status, created_at, actor |
| TaskDeptRouting | [backend/app/modules/tasks/models.py:279](../../../backend/app/modules/tasks/models.py#L279) | task_department_routing | id, task_id, tenant_id, department_id, assigned_by, assigned_to_user_id, routing_order, entered_at, exited_at, exit_reason, is_current, department |
| TaskCompletionApproval | [backend/app/modules/tasks/models.py:299](../../../backend/app/modules/tasks/models.py#L299) | task_completion_approvals | id, task_id, tenant_id, approval_type, actor_id, comment, created_at, actor |
| ArchiveReference | [backend/app/modules/tasks/models.py:315](../../../backend/app/modules/tasks/models.py#L315) | archive_references | id, task_id, referenced_archive_task_id, referenced_archive_project_id, referenced_by, tenant_id, created_at |
| Tenant | [backend/app/modules/tenants/models.py:17](../../../backend/app/modules/tenants/models.py#L17) | tenants | id, name, slug, plan, max_users, is_active, settings, created_at |
| WebhookApiKey | [backend/app/modules/webhooks/models.py:9](../../../backend/app/modules/webhooks/models.py#L9) | webhook_api_keys | id, tenant_id, app_name, secret_key, is_active, created_by, created_at |

## Backend endpoint declarations

Paths are local decorator paths. Apply router prefixes and registration in backend/main.py; declarations alone do not prove registration. Full parameter signatures are in inventory.json.

| Method | Local path | Handler | Source |
|---|---|---|---|
| GET | '/tasks/{task_id}/timeline' | get_task_timeline | [backend/app/modules/activity/router.py:35](../../../backend/app/modules/activity/router.py#L35) |
| POST | '/tasks/{task_id}/timeline' | post_task_comment | [backend/app/modules/activity/router.py:47](../../../backend/app/modules/activity/router.py#L47) |
| GET | '/projects/{project_id}/timeline' | get_project_timeline | [backend/app/modules/activity/router.py:80](../../../backend/app/modules/activity/router.py#L80) |
| POST | '/projects/{project_id}/timeline' | post_project_comment | [backend/app/modules/activity/router.py:92](../../../backend/app/modules/activity/router.py#L92) |
| GET | '/activity-timeline' | get_global_timeline | [backend/app/modules/activity/router.py:107](../../../backend/app/modules/activity/router.py#L107) |
| GET | '/departments' | list_departments | [backend/app/modules/all_modules.py:52](../../../backend/app/modules/all_modules.py#L52) |
| POST | '/departments' | create_department | [backend/app/modules/all_modules.py:57](../../../backend/app/modules/all_modules.py#L57) |
| GET | '/teams' | list_teams | [backend/app/modules/all_modules.py:71](../../../backend/app/modules/all_modules.py#L71) |
| POST | '/teams' | create_team | [backend/app/modules/all_modules.py:80](../../../backend/app/modules/all_modules.py#L80) |
| GET | '/regions' | list_regions | [backend/app/modules/all_modules.py:87](../../../backend/app/modules/all_modules.py#L87) |
| GET | '/roles' | list_roles | [backend/app/modules/all_modules.py:145](../../../backend/app/modules/all_modules.py#L145) |
| POST | '/roles' | create_role | [backend/app/modules/all_modules.py:154](../../../backend/app/modules/all_modules.py#L154) |
| POST | '/roles/{role_id}/assign' | assign_role | [backend/app/modules/all_modules.py:161](../../../backend/app/modules/all_modules.py#L161) |
| GET | '/user-scopes/{user_id}' | get_user_scopes | [backend/app/modules/all_modules.py:174](../../../backend/app/modules/all_modules.py#L174) |
| POST | '/user-scopes' | grant_scope | [backend/app/modules/all_modules.py:181](../../../backend/app/modules/all_modules.py#L181) |
| DELETE | '/user-scopes/{scope_id}' | revoke_scope | [backend/app/modules/all_modules.py:201](../../../backend/app/modules/all_modules.py#L201) |
| GET | '' | list_outages | [backend/app/modules/all_modules.py:255](../../../backend/app/modules/all_modules.py#L255) |
| POST | '' | log_outage | [backend/app/modules/all_modules.py:265](../../../backend/app/modules/all_modules.py#L265) |
| PATCH | '/{iid}/resolve' | resolve_outage | [backend/app/modules/all_modules.py:300](../../../backend/app/modules/all_modules.py#L300) |
| GET | '/{iid}' | get_outage_detail | [backend/app/modules/all_modules.py:309](../../../backend/app/modules/all_modules.py#L309) |
| PATCH | '/{iid}' | update_outage | [backend/app/modules/all_modules.py:326](../../../backend/app/modules/all_modules.py#L326) |
| POST | '/{iid}/notify-customers' | notify_customers | [backend/app/modules/all_modules.py:335](../../../backend/app/modules/all_modules.py#L335) |
| POST | '/webhook/smartolt' | smartolt_webhook | [backend/app/modules/all_modules.py:345](../../../backend/app/modules/all_modules.py#L345) |
| GET | '' | list_onboarding | [backend/app/modules/all_modules.py:452](../../../backend/app/modules/all_modules.py#L452) |
| POST | '' | submit_onboarding | [backend/app/modules/all_modules.py:460](../../../backend/app/modules/all_modules.py#L460) |
| PATCH | '/{rid}/manager-approve' | manager_approve_onboarding | [backend/app/modules/all_modules.py:475](../../../backend/app/modules/all_modules.py#L475) |
| PATCH | '/{rid}/approve' | approve_onboarding | [backend/app/modules/all_modules.py:507](../../../backend/app/modules/all_modules.py#L507) |
| PATCH | '/{rid}/reject' | reject_onboarding | [backend/app/modules/all_modules.py:575](../../../backend/app/modules/all_modules.py#L575) |
| GET | '' | list_notifications | [backend/app/modules/all_modules.py:647](../../../backend/app/modules/all_modules.py#L647) |
| GET | '/unread-count' | unread_count | [backend/app/modules/all_modules.py:656](../../../backend/app/modules/all_modules.py#L656) |
| PATCH | '/{nid}/read' | mark_read | [backend/app/modules/all_modules.py:664](../../../backend/app/modules/all_modules.py#L664) |
| PATCH | '/read-all' | mark_all_read | [backend/app/modules/all_modules.py:672](../../../backend/app/modules/all_modules.py#L672) |
| GET | '' | list_projects | [backend/app/modules/all_modules.py:738](../../../backend/app/modules/all_modules.py#L738) |
| POST | '' | create_project | [backend/app/modules/all_modules.py:746](../../../backend/app/modules/all_modules.py#L746) |
| GET | '/{id}' | get_project | [backend/app/modules/all_modules.py:795](../../../backend/app/modules/all_modules.py#L795) |
| GET | '/{id}/progress' | get_project_progress | [backend/app/modules/all_modules.py:804](../../../backend/app/modules/all_modules.py#L804) |
| GET | '/{id}/pipeline' | get_project_pipeline | [backend/app/modules/all_modules.py:823](../../../backend/app/modules/all_modules.py#L823) |
| POST | '/{id}/pipeline/start' | start_project_pipeline | [backend/app/modules/all_modules.py:828](../../../backend/app/modules/all_modules.py#L828) |
| POST | '/{id}/pipeline/advance' | advance_project_stage | [backend/app/modules/all_modules.py:836](../../../backend/app/modules/all_modules.py#L836) |
| POST | '/{id}/pipeline/pushback' | push_back_project_stage | [backend/app/modules/all_modules.py:841](../../../backend/app/modules/all_modules.py#L841) |
| POST | '/{id}/pipeline/stages/{stage_id}/comments' | add_project_stage_comment | [backend/app/modules/all_modules.py:846](../../../backend/app/modules/all_modules.py#L846) |
| GET | '/{id}/pipeline/stages/{stage_id}/comments' | get_project_stage_comments | [backend/app/modules/all_modules.py:851](../../../backend/app/modules/all_modules.py#L851) |
| POST | '/{id}/pipeline/stages/{stage_id}/approve' | approve_project_stage | [backend/app/modules/all_modules.py:867](../../../backend/app/modules/all_modules.py#L867) |
| GET | '/pipeline-templates' | get_pipeline_templates | [backend/app/modules/all_modules.py:888](../../../backend/app/modules/all_modules.py#L888) |
| POST | '/pipeline-templates' | create_pipeline_template | [backend/app/modules/all_modules.py:893](../../../backend/app/modules/all_modules.py#L893) |
| GET | '/summary' | get_summary | [backend/app/modules/all_modules.py:905](../../../backend/app/modules/all_modules.py#L905) |
| GET | '/export/csv' | export_csv | [backend/app/modules/all_modules.py:984](../../../backend/app/modules/all_modules.py#L984) |
| GET | '/outages/mttr' | get_outage_mttr | [backend/app/modules/all_modules.py:1033](../../../backend/app/modules/all_modules.py#L1033) |
| GET | '/staff/breakdown' | get_staff_breakdown | [backend/app/modules/all_modules.py:1074](../../../backend/app/modules/all_modules.py#L1074) |
| GET | '/tasks/breakdown' | get_tasks_breakdown | [backend/app/modules/all_modules.py:1127](../../../backend/app/modules/all_modules.py#L1127) |
| GET | '/projects/breakdown' | get_projects_breakdown | [backend/app/modules/all_modules.py:1172](../../../backend/app/modules/all_modules.py#L1172) |
| GET | '/intel-strip' | get_intel_strip | [backend/app/modules/all_modules.py:1213](../../../backend/app/modules/all_modules.py#L1213) |
| GET | '/infrastructure' | get_infrastructure_report | [backend/app/modules/all_modules.py:1295](../../../backend/app/modules/all_modules.py#L1295) |
| GET | '/shifts' | get_shifts_report | [backend/app/modules/all_modules.py:1370](../../../backend/app/modules/all_modules.py#L1370) |
| GET | '/sla' | get_sla_report | [backend/app/modules/all_modules.py:1447](../../../backend/app/modules/all_modules.py#L1447) |
| GET | '/permissions' | list_permissions | [backend/app/modules/all_modules.py:1521](../../../backend/app/modules/all_modules.py#L1521) |
| GET | '/designs/{design_id}/approvals' | approvals | [backend/app/modules/approval/router.py:62](../../../backend/app/modules/approval/router.py#L62) |
| POST | '/designs/{design_id}/submit' | submit_design | [backend/app/modules/approval/router.py:69](../../../backend/app/modules/approval/router.py#L69) |
| POST | '/designs/{design_id}/boq/submit' | submit_boq | [backend/app/modules/approval/router.py:76](../../../backend/app/modules/approval/router.py#L76) |
| POST | '/designs/{design_id}/reopen' | reopen | [backend/app/modules/approval/router.py:83](../../../backend/app/modules/approval/router.py#L83) |
| POST | '/approvals/{request_id}/decide' | decide | [backend/app/modules/approval/router.py:89](../../../backend/app/modules/approval/router.py#L89) |
| POST | '/approvals/{request_id}/withdraw' | withdraw | [backend/app/modules/approval/router.py:95](../../../backend/app/modules/approval/router.py#L95) |
| POST | '/approvals/{request_id}/comments' | comment | [backend/app/modules/approval/router.py:100](../../../backend/app/modules/approval/router.py#L100) |
| PATCH | '/approval-comments/{comment_id}' | resolve | [backend/app/modules/approval/router.py:107](../../../backend/app/modules/approval/router.py#L107) |
| GET | '/approvals/{request_id}/boq-diff' | boq_diff | [backend/app/modules/approval/router.py:113](../../../backend/app/modules/approval/router.py#L113) |
| GET | '/boqs' | list_boqs | [backend/app/modules/approval/router.py:119](../../../backend/app/modules/approval/router.py#L119) |
| GET | '/boqs/{request_id}' | get_boq | [backend/app/modules/approval/router.py:127](../../../backend/app/modules/approval/router.py#L127) |
| GET | '/approvals/{request_id}/baseline' | boq_baseline | [backend/app/modules/approval/router.py:150](../../../backend/app/modules/approval/router.py#L150) |
| GET | '' | list_audit_logs | [backend/app/modules/audit/router.py:184](../../../backend/app/modules/audit/router.py#L184) |
| GET | '/exports' | list_export_audit_events | [backend/app/modules/audit/router.py:199](../../../backend/app/modules/audit/router.py#L199) |
| GET | '/export' | export_audit_csv | [backend/app/modules/audit/router.py:227](../../../backend/app/modules/audit/router.py#L227) |
| POST | '/login' | login | [backend/app/modules/auth/router.py:205](../../../backend/app/modules/auth/router.py#L205) |
| POST | '/refresh' | refresh_token | [backend/app/modules/auth/router.py:295](../../../backend/app/modules/auth/router.py#L295) |
| POST | '/activate' | activate_account | [backend/app/modules/auth/router.py:365](../../../backend/app/modules/auth/router.py#L365) |
| POST | '/reset-password' | reset_password_with_token | [backend/app/modules/auth/router.py:447](../../../backend/app/modules/auth/router.py#L447) |
| POST | '/register-tenant' | register_tenant | [backend/app/modules/auth/router.py:510](../../../backend/app/modules/auth/router.py#L510) |
| POST | '/logout' | logout | [backend/app/modules/auth/router.py:541](../../../backend/app/modules/auth/router.py#L541) |
| POST | '/logout-all' | logout_all | [backend/app/modules/auth/router.py:570](../../../backend/app/modules/auth/router.py#L570) |
| GET | '/me' | auth_me | [backend/app/modules/auth/router.py:590](../../../backend/app/modules/auth/router.py#L590) |
| GET | '/catalogue/feature-types' | feature_types | [backend/app/modules/catalogue/router.py:43](../../../backend/app/modules/catalogue/router.py#L43) |
| GET | '/catalogue/access' | access | [backend/app/modules/catalogue/router.py:48](../../../backend/app/modules/catalogue/router.py#L48) |
| GET | '/catalogue/products' | list_products | [backend/app/modules/catalogue/router.py:55](../../../backend/app/modules/catalogue/router.py#L55) |
| POST | '/catalogue/products' | create_product | [backend/app/modules/catalogue/router.py:62](../../../backend/app/modules/catalogue/router.py#L62) |
| PATCH | '/catalogue/products/{product_id}' | update_product | [backend/app/modules/catalogue/router.py:68](../../../backend/app/modules/catalogue/router.py#L68) |
| GET | '/catalogue/templates' | list_templates | [backend/app/modules/catalogue/router.py:74](../../../backend/app/modules/catalogue/router.py#L74) |
| GET | '/catalogue/templates/{template_id}' | get_template | [backend/app/modules/catalogue/router.py:80](../../../backend/app/modules/catalogue/router.py#L80) |
| POST | '/catalogue/templates' | create_template | [backend/app/modules/catalogue/router.py:85](../../../backend/app/modules/catalogue/router.py#L85) |
| PATCH | '/catalogue/templates/{template_id}' | update_template | [backend/app/modules/catalogue/router.py:91](../../../backend/app/modules/catalogue/router.py#L91) |
| GET | '/catalogue/mappings' | list_mappings | [backend/app/modules/catalogue/router.py:97](../../../backend/app/modules/catalogue/router.py#L97) |
| POST | '/catalogue/mappings' | create_mapping | [backend/app/modules/catalogue/router.py:102](../../../backend/app/modules/catalogue/router.py#L102) |
| DELETE | '/catalogue/mappings/{mapping_id}' | delete_mapping | [backend/app/modules/catalogue/router.py:108](../../../backend/app/modules/catalogue/router.py#L108) |
| GET | '/catalogue/length-classes' | list_length_classes | [backend/app/modules/catalogue/router.py:114](../../../backend/app/modules/catalogue/router.py#L114) |
| POST | '/catalogue/length-classes' | create_length_class | [backend/app/modules/catalogue/router.py:119](../../../backend/app/modules/catalogue/router.py#L119) |
| DELETE | '/catalogue/length-classes/{class_id}' | delete_length_class | [backend/app/modules/catalogue/router.py:125](../../../backend/app/modules/catalogue/router.py#L125) |
| POST | '/tasks' | receive_external_task | [backend/app/modules/customers/external_router.py:114](../../../backend/app/modules/customers/external_router.py#L114) |
| POST | '/payment-confirm' | confirm_payment | [backend/app/modules/customers/external_router.py:214](../../../backend/app/modules/customers/external_router.py#L214) |
| GET | '/schemas' | list_schemas | [backend/app/modules/customers/forms_router.py:266](../../../backend/app/modules/customers/forms_router.py#L266) |
| POST | '/schemas' | create_schema | [backend/app/modules/customers/forms_router.py:284](../../../backend/app/modules/customers/forms_router.py#L284) |
| GET | '/schemas/{schema_id}' | get_schema | [backend/app/modules/customers/forms_router.py:327](../../../backend/app/modules/customers/forms_router.py#L327) |
| PUT | '/schemas/{schema_id}' | update_schema | [backend/app/modules/customers/forms_router.py:363](../../../backend/app/modules/customers/forms_router.py#L363) |
| POST | '/schemas/{schema_id}/fields' | add_field | [backend/app/modules/customers/forms_router.py:411](../../../backend/app/modules/customers/forms_router.py#L411) |
| PUT | '/fields/{field_id}' | update_field | [backend/app/modules/customers/forms_router.py:480](../../../backend/app/modules/customers/forms_router.py#L480) |
| DELETE | '/fields/{field_id}' | delete_field | [backend/app/modules/customers/forms_router.py:530](../../../backend/app/modules/customers/forms_router.py#L530) |
| POST | '/schemas/{schema_id}/publish' | publish_schema | [backend/app/modules/customers/forms_router.py:572](../../../backend/app/modules/customers/forms_router.py#L572) |
| GET | '/fields/{field_id}/visibility' | get_field_visibility | [backend/app/modules/customers/forms_router.py:603](../../../backend/app/modules/customers/forms_router.py#L603) |
| POST | '/' | create_customer | [backend/app/modules/customers/router.py:121](../../../backend/app/modules/customers/router.py#L121) |
| GET | '/' | list_customers | [backend/app/modules/customers/router.py:155](../../../backend/app/modules/customers/router.py#L155) |
| GET | '/{customer_id}' | get_customer | [backend/app/modules/customers/router.py:204](../../../backend/app/modules/customers/router.py#L204) |
| PATCH | '/{customer_id}/fields' | submit_fields | [backend/app/modules/customers/router.py:259](../../../backend/app/modules/customers/router.py#L259) |
| GET | '/{customer_id}/fields' | get_customer_fields | [backend/app/modules/customers/router.py:297](../../../backend/app/modules/customers/router.py#L297) |
| POST | '/import' | import_customers | [backend/app/modules/customers/router.py:346](../../../backend/app/modules/customers/router.py#L346) |
| GET | '/export' | export_customers | [backend/app/modules/customers/router.py:393](../../../backend/app/modules/customers/router.py#L393) |
| GET | '/summary' | dashboard_summary | [backend/app/modules/dashboard/router.py:20](../../../backend/app/modules/dashboard/router.py#L20) |
| POST | '/designs/{design_id}/deploy' | deploy | [backend/app/modules/deployment/router.py:51](../../../backend/app/modules/deployment/router.py#L51) |
| GET | '/designs/{design_id}/deployment' | deployment | [backend/app/modules/deployment/router.py:58](../../../backend/app/modules/deployment/router.py#L58) |
| POST | '/designs/{design_id}/deployment/progress' | advance | [backend/app/modules/deployment/router.py:65](../../../backend/app/modules/deployment/router.py#L65) |
| POST | '/designs/{design_id}/deployment/asbuilt' | asbuilt | [backend/app/modules/deployment/router.py:73](../../../backend/app/modules/deployment/router.py#L73) |
| POST | '/designs/{design_id}/promote' | promote | [backend/app/modules/deployment/router.py:81](../../../backend/app/modules/deployment/router.py#L81) |
| GET | '/projects/{project_id}/designs' | list_designs | [backend/app/modules/design/router.py:81](../../../backend/app/modules/design/router.py#L81) |
| POST | '/projects/{project_id}/designs' | create_design | [backend/app/modules/design/router.py:88](../../../backend/app/modules/design/router.py#L88) |
| GET | '/designs/{design_id}' | get_design | [backend/app/modules/design/router.py:95](../../../backend/app/modules/design/router.py#L95) |
| PATCH | '/designs/{design_id}' | update_design | [backend/app/modules/design/router.py:102](../../../backend/app/modules/design/router.py#L102) |
| DELETE | '/designs/{design_id}' | delete_design | [backend/app/modules/design/router.py:109](../../../backend/app/modules/design/router.py#L109) |
| POST | '/designs/{design_id}/boundary/from-inputs' | boundary_from_inputs | [backend/app/modules/design/router.py:115](../../../backend/app/modules/design/router.py#L115) |
| GET | '/designs/{design_id}/inputs' | list_inputs | [backend/app/modules/design/router.py:122](../../../backend/app/modules/design/router.py#L122) |
| GET | '/designs/{design_id}/inputs/{layer_key}' | input_layer | [backend/app/modules/design/router.py:129](../../../backend/app/modules/design/router.py#L129) |
| POST | '/designs/{design_id}/inputs/{layer_key}' | upload_inputs | [backend/app/modules/design/router.py:136](../../../backend/app/modules/design/router.py#L136) |
| DELETE | '/designs/{design_id}/inputs/{layer_key}' | delete_inputs | [backend/app/modules/design/router.py:156](../../../backend/app/modules/design/router.py#L156) |
| GET | '/designs/{design_id}/reuses' | reuses | [backend/app/modules/design/router.py:164](../../../backend/app/modules/design/router.py#L164) |
| GET | '/designs/{design_id}/asset-changes' | asset_changes | [backend/app/modules/design/router.py:172](../../../backend/app/modules/design/router.py#L172) |
| GET | '/designs/{design_id}/boq-allowances' | get_boq_allowances | [backend/app/modules/design/router.py:180](../../../backend/app/modules/design/router.py#L180) |
| PUT | '/designs/{design_id}/boq-allowances' | put_boq_allowances | [backend/app/modules/design/router.py:188](../../../backend/app/modules/design/router.py#L188) |
| GET | '/designs/{design_id}/boq-priced' | boq_priced | [backend/app/modules/design/router.py:197](../../../backend/app/modules/design/router.py#L197) |
| GET | '/designs/{design_id}/boq-choices' | boq_choices | [backend/app/modules/design/router.py:206](../../../backend/app/modules/design/router.py#L206) |
| POST | '/designs/{design_id}/boq-templates' | load_boq_template | [backend/app/modules/design/router.py:213](../../../backend/app/modules/design/router.py#L213) |
| DELETE | '/designs/{design_id}/boq-templates/{template_id}' | unload_boq_template | [backend/app/modules/design/router.py:221](../../../backend/app/modules/design/router.py#L221) |
| POST | '/designs/{design_id}/boq-adjustments' | add_boq_adjustment | [backend/app/modules/design/router.py:228](../../../backend/app/modules/design/router.py#L228) |
| DELETE | '/designs/{design_id}/boq-adjustments/{adjustment_id}' | delete_boq_adjustment | [backend/app/modules/design/router.py:237](../../../backend/app/modules/design/router.py#L237) |
| GET | '/designs/{design_id}/features' | features | [backend/app/modules/design/router.py:244](../../../backend/app/modules/design/router.py#L244) |
| GET | '/designs/{design_id}/summary' | summary | [backend/app/modules/design/router.py:251](../../../backend/app/modules/design/router.py#L251) |
| GET | '/designs/{design_id}/boq' | boq | [backend/app/modules/design/router.py:258](../../../backend/app/modules/design/router.py#L258) |
| POST | '/designs/{design_id}/validate' | validate | [backend/app/modules/design/router.py:265](../../../backend/app/modules/design/router.py#L265) |
| GET | '/designs/{design_id}/validation' | validation | [backend/app/modules/design/router.py:272](../../../backend/app/modules/design/router.py#L272) |
| POST | '/designs/{design_id}/route' | route | [backend/app/modules/design/router.py:282](../../../backend/app/modules/design/router.py#L282) |
| POST | '/designs/{design_id}/generate' | generate | [backend/app/modules/design/router.py:293](../../../backend/app/modules/design/router.py#L293) |
| GET | '/designs/{design_id}/generate/status' | generate_status | [backend/app/modules/design/router.py:301](../../../backend/app/modules/design/router.py#L301) |
| POST | '/designs/{design_id}/generate/cancel' | cancel_generate | [backend/app/modules/design/router.py:308](../../../backend/app/modules/design/router.py#L308) |
| GET | '/designs/{design_id}/importable-runs' | importable_runs | [backend/app/modules/design/router.py:315](../../../backend/app/modules/design/router.py#L315) |
| POST | '/designs/{design_id}/import-run' | import_run | [backend/app/modules/design/router.py:322](../../../backend/app/modules/design/router.py#L322) |
| POST | '/designs/{design_id}/operations' | apply_operation | [backend/app/modules/design/router.py:332](../../../backend/app/modules/design/router.py#L332) |
| POST | '/designs/{design_id}/operations/undo' | undo | [backend/app/modules/design/router.py:339](../../../backend/app/modules/design/router.py#L339) |
| POST | '/designs/{design_id}/operations/redo' | redo | [backend/app/modules/design/router.py:346](../../../backend/app/modules/design/router.py#L346) |
| GET | '/designs/{design_id}/operations' | operation_log | [backend/app/modules/design/router.py:353](../../../backend/app/modules/design/router.py#L353) |
| POST | '/designs/{design_id}/snap' | snap_point | [backend/app/modules/design/router.py:360](../../../backend/app/modules/design/router.py#L360) |
| GET | '/designs/{design_id}/versions' | list_versions | [backend/app/modules/design/router.py:370](../../../backend/app/modules/design/router.py#L370) |
| POST | '/designs/{design_id}/versions' | save_version | [backend/app/modules/design/router.py:377](../../../backend/app/modules/design/router.py#L377) |
| GET | '/designs/{design_id}/versions/{version_no}/features' | version_features | [backend/app/modules/design/router.py:384](../../../backend/app/modules/design/router.py#L384) |
| GET | '/designs/{design_id}/compare' | compare | [backend/app/modules/design/router.py:391](../../../backend/app/modules/design/router.py#L391) |
| POST | '/designs/{design_id}/versions/{version_no}/restore' | restore_version | [backend/app/modules/design/router.py:398](../../../backend/app/modules/design/router.py#L398) |
| GET | '/designs/{design_id}/history' | design_history | [backend/app/modules/design/router.py:405](../../../backend/app/modules/design/router.py#L405) |
| GET | '/network/history/{entity_id}' | entity_history | [backend/app/modules/design/router.py:412](../../../backend/app/modules/design/router.py#L412) |
| POST | '/schemas/{schema_id}/migrations/preview' | preview_migration | [backend/app/modules/form_builder/migration_router.py:234](../../../backend/app/modules/form_builder/migration_router.py#L234) |
| POST | '/migrations/{migration_id}/apply' | apply_migration | [backend/app/modules/form_builder/migration_router.py:284](../../../backend/app/modules/form_builder/migration_router.py#L284) |
| POST | '/migrations/{migration_id}/rollback' | rollback_migration | [backend/app/modules/form_builder/migration_router.py:317](../../../backend/app/modules/form_builder/migration_router.py#L317) |
| GET | '/schemas/{schema_id}/migrations' | list_migrations | [backend/app/modules/form_builder/migration_router.py:348](../../../backend/app/modules/form_builder/migration_router.py#L348) |
| GET | '/migrations/{migration_id}' | get_migration | [backend/app/modules/form_builder/migration_router.py:404](../../../backend/app/modules/form_builder/migration_router.py#L404) |
| GET | '/field-types' | list_field_types | [backend/app/modules/form_builder/router.py:206](../../../backend/app/modules/form_builder/router.py#L206) |
| POST | '/schemas' | create_schema | [backend/app/modules/form_builder/router.py:260](../../../backend/app/modules/form_builder/router.py#L260) |
| GET | '/schemas' | list_schemas | [backend/app/modules/form_builder/router.py:296](../../../backend/app/modules/form_builder/router.py#L296) |
| GET | '/schemas/{schema_id}' | get_schema | [backend/app/modules/form_builder/router.py:343](../../../backend/app/modules/form_builder/router.py#L343) |
| PUT | '/schemas/{schema_id}' | update_schema | [backend/app/modules/form_builder/router.py:354](../../../backend/app/modules/form_builder/router.py#L354) |
| DELETE | '/schemas/{schema_id}' | delete_schema | [backend/app/modules/form_builder/router.py:377](../../../backend/app/modules/form_builder/router.py#L377) |
| POST | '/schemas/{schema_id}/publish' | publish_schema | [backend/app/modules/form_builder/router.py:400](../../../backend/app/modules/form_builder/router.py#L400) |
| POST | '/schemas/{schema_id}/archive' | archive_schema | [backend/app/modules/form_builder/router.py:472](../../../backend/app/modules/form_builder/router.py#L472) |
| GET | '/schemas/{schema_id}/versions' | list_versions | [backend/app/modules/form_builder/router.py:489](../../../backend/app/modules/form_builder/router.py#L489) |
| GET | '/schemas/{schema_id}/versions/{version_id}' | get_version | [backend/app/modules/form_builder/router.py:507](../../../backend/app/modules/form_builder/router.py#L507) |
| GET | '/schemas/{schema_id}/renderer-config' | get_renderer_config | [backend/app/modules/form_builder/router.py:527](../../../backend/app/modules/form_builder/router.py#L527) |
| POST | '/schemas/{schema_id}/fields' | create_field | [backend/app/modules/form_builder/router.py:651](../../../backend/app/modules/form_builder/router.py#L651) |
| GET | '/schemas/{schema_id}/fields' | list_fields | [backend/app/modules/form_builder/router.py:708](../../../backend/app/modules/form_builder/router.py#L708) |
| PATCH | '/schemas/{schema_id}/fields/reorder' | reorder_fields | [backend/app/modules/form_builder/router.py:721](../../../backend/app/modules/form_builder/router.py#L721) |
| GET | '/schemas/{schema_id}/fields/{field_id}' | get_field | [backend/app/modules/form_builder/router.py:746](../../../backend/app/modules/form_builder/router.py#L746) |
| PUT | '/schemas/{schema_id}/fields/{field_id}' | update_field | [backend/app/modules/form_builder/router.py:766](../../../backend/app/modules/form_builder/router.py#L766) |
| DELETE | '/schemas/{schema_id}/fields/{field_id}' | delete_field | [backend/app/modules/form_builder/router.py:815](../../../backend/app/modules/form_builder/router.py#L815) |
| POST | '/associations' | create_association | [backend/app/modules/form_builder/submission_router.py:324](../../../backend/app/modules/form_builder/submission_router.py#L324) |
| GET | '/associations' | list_associations | [backend/app/modules/form_builder/submission_router.py:353](../../../backend/app/modules/form_builder/submission_router.py#L353) |
| GET | '/associations/{association_id}' | get_association | [backend/app/modules/form_builder/submission_router.py:395](../../../backend/app/modules/form_builder/submission_router.py#L395) |
| PUT | '/associations/{association_id}' | update_association | [backend/app/modules/form_builder/submission_router.py:405](../../../backend/app/modules/form_builder/submission_router.py#L405) |
| DELETE | '/associations/{association_id}' | delete_association | [backend/app/modules/form_builder/submission_router.py:425](../../../backend/app/modules/form_builder/submission_router.py#L425) |
| GET | '/context/{context_type}/{context_id}/schemas' | get_schemas_for_context | [backend/app/modules/form_builder/submission_router.py:442](../../../backend/app/modules/form_builder/submission_router.py#L442) |
| POST | '/submissions/validate' | validate_submission_dry_run | [backend/app/modules/form_builder/submission_router.py:532](../../../backend/app/modules/form_builder/submission_router.py#L532) |
| POST | '/submissions/draft' | save_draft_submission | [backend/app/modules/form_builder/submission_router.py:588](../../../backend/app/modules/form_builder/submission_router.py#L588) |
| GET | '/submissions/draft/latest' | get_latest_draft | [backend/app/modules/form_builder/submission_router.py:683](../../../backend/app/modules/form_builder/submission_router.py#L683) |
| GET | '/submissions/export' | export_submissions | [backend/app/modules/form_builder/submission_router.py:708](../../../backend/app/modules/form_builder/submission_router.py#L708) |
| GET | '/submissions' | list_submissions | [backend/app/modules/form_builder/submission_router.py:794](../../../backend/app/modules/form_builder/submission_router.py#L794) |
| POST | '/submissions' | submit_form | [backend/app/modules/form_builder/submission_router.py:844](../../../backend/app/modules/form_builder/submission_router.py#L844) |
| GET | '/submissions/{submission_id}' | get_submission | [backend/app/modules/form_builder/submission_router.py:943](../../../backend/app/modules/form_builder/submission_router.py#L943) |
| PATCH | '/submissions/{submission_id}/approve' | approve_submission | [backend/app/modules/form_builder/submission_router.py:963](../../../backend/app/modules/form_builder/submission_router.py#L963) |
| PATCH | '/submissions/{submission_id}/reject' | reject_submission | [backend/app/modules/form_builder/submission_router.py:996](../../../backend/app/modules/form_builder/submission_router.py#L996) |
| GET | '/submissions/{submission_id}/export' | export_submission | [backend/app/modules/form_builder/submission_router.py:1029](../../../backend/app/modules/form_builder/submission_router.py#L1029) |
| GET | '/forms/{context}' | get_form_schema | [backend/app/modules/forms/router.py:118](../../../backend/app/modules/forms/router.py#L118) |
| POST | '/admin/forms/{context}/fields' | add_form_field | [backend/app/modules/forms/router.py:172](../../../backend/app/modules/forms/router.py#L172) |
| PUT | '/admin/forms/{context}/fields/{field_id}' | update_form_field | [backend/app/modules/forms/router.py:206](../../../backend/app/modules/forms/router.py#L206) |
| DELETE | '/admin/forms/{context}/fields/{field_id}' | delete_form_field | [backend/app/modules/forms/router.py:235](../../../backend/app/modules/forms/router.py#L235) |
| PATCH | '/admin/forms/{context}/fields/reorder' | reorder_form_fields | [backend/app/modules/forms/router.py:252](../../../backend/app/modules/forms/router.py#L252) |
| POST | '/admin/forms/{context}/publish' | publish_form_schema | [backend/app/modules/forms/router.py:279](../../../backend/app/modules/forms/router.py#L279) |
| POST | '/admin/forms/{context}/dependencies' | add_form_dependency | [backend/app/modules/forms/router.py:324](../../../backend/app/modules/forms/router.py#L324) |
| DELETE | '/admin/forms/{context}/dependencies/{dep_id}' | delete_form_dependency | [backend/app/modules/forms/router.py:358](../../../backend/app/modules/forms/router.py#L358) |
| POST | '/forms/submit' | submit_form | [backend/app/modules/forms/router.py:388](../../../backend/app/modules/forms/router.py#L388) |
| GET | '/forms/submissions/{entity_type}/{entity_id}' | get_submissions | [backend/app/modules/forms/router.py:437](../../../backend/app/modules/forms/router.py#L437) |
| POST | '/fttx-designer/runs' | create_run | [backend/app/modules/fttx_designer/router.py:233](../../../backend/app/modules/fttx_designer/router.py#L233) |
| GET | '/fttx-designer/runs' | list_runs | [backend/app/modules/fttx_designer/router.py:259](../../../backend/app/modules/fttx_designer/router.py#L259) |
| GET | '/fttx-designer/runs/{run_id}' | get_run | [backend/app/modules/fttx_designer/router.py:281](../../../backend/app/modules/fttx_designer/router.py#L281) |
| PUT | '/fttx-designer/runs/{run_id}/config' | update_run_config | [backend/app/modules/fttx_designer/router.py:292](../../../backend/app/modules/fttx_designer/router.py#L292) |
| POST | '/fttx-designer/runs/{run_id}/layers/{layer_key}' | upload_layer | [backend/app/modules/fttx_designer/router.py:322](../../../backend/app/modules/fttx_designer/router.py#L322) |
| GET | '/fttx-designer/runs/{run_id}/layers' | list_layers | [backend/app/modules/fttx_designer/router.py:396](../../../backend/app/modules/fttx_designer/router.py#L396) |
| GET | '/fttx-designer/runs/{run_id}/layers/{layer_key}/geojson' | get_layer_geojson | [backend/app/modules/fttx_designer/router.py:409](../../../backend/app/modules/fttx_designer/router.py#L409) |
| POST | '/fttx-designer/runs/{run_id}/execute' | execute_run | [backend/app/modules/fttx_designer/router.py:435](../../../backend/app/modules/fttx_designer/router.py#L435) |
| POST | '/fttx-designer/runs/{run_id}/rerun' | rerun_failed_run | [backend/app/modules/fttx_designer/router.py:471](../../../backend/app/modules/fttx_designer/router.py#L471) |
| GET | '/fttx-designer/runs/{run_id}/status' | get_run_status | [backend/app/modules/fttx_designer/router.py:538](../../../backend/app/modules/fttx_designer/router.py#L538) |
| POST | '/fttx-designer/runs/{run_id}/cancel' | cancel_run | [backend/app/modules/fttx_designer/router.py:596](../../../backend/app/modules/fttx_designer/router.py#L596) |
| GET | '/fttx-designer/runs/{run_id}/results' | get_run_results | [backend/app/modules/fttx_designer/router.py:633](../../../backend/app/modules/fttx_designer/router.py#L633) |
| GET | '/fttx-designer/runs/{run_id}/log' | get_run_log | [backend/app/modules/fttx_designer/router.py:656](../../../backend/app/modules/fttx_designer/router.py#L656) |
| POST | '/fttx-designer/runs/{run_id}/ded-report' | generate_run_ded_report | [backend/app/modules/fttx_designer/router.py:683](../../../backend/app/modules/fttx_designer/router.py#L683) |
| DELETE | '/fttx-designer/runs/{run_id}' | delete_run | [backend/app/modules/fttx_designer/router.py:748](../../../backend/app/modules/fttx_designer/router.py#L748) |
| GET | '/gis/layers' | get_layers | [backend/app/modules/gis/router.py:77](../../../backend/app/modules/gis/router.py#L77) |
| GET | '/gis/bounds' | get_bounds | [backend/app/modules/gis/router.py:89](../../../backend/app/modules/gis/router.py#L89) |
| GET | '/gis/tiles/{group}/{z}/{x}/{y}.mvt' | get_tile | [backend/app/modules/gis/router.py:101](../../../backend/app/modules/gis/router.py#L101) |
| GET | '/infrastructure/sites' | list_sites | [backend/app/modules/infrastructure/router.py:212](../../../backend/app/modules/infrastructure/router.py#L212) |
| POST | '/infrastructure/sites' | create_site | [backend/app/modules/infrastructure/router.py:234](../../../backend/app/modules/infrastructure/router.py#L234) |
| GET | '/infrastructure/sites/{site_id}' | get_site | [backend/app/modules/infrastructure/router.py:251](../../../backend/app/modules/infrastructure/router.py#L251) |
| PUT | '/infrastructure/sites/{site_id}' | update_site | [backend/app/modules/infrastructure/router.py:263](../../../backend/app/modules/infrastructure/router.py#L263) |
| DELETE | '/infrastructure/sites/{site_id}' | delete_site | [backend/app/modules/infrastructure/router.py:281](../../../backend/app/modules/infrastructure/router.py#L281) |
| GET | '/infrastructure/nodes' | list_nodes | [backend/app/modules/infrastructure/router.py:296](../../../backend/app/modules/infrastructure/router.py#L296) |
| POST | '/infrastructure/nodes' | create_node | [backend/app/modules/infrastructure/router.py:321](../../../backend/app/modules/infrastructure/router.py#L321) |
| GET | '/infrastructure/nodes/{node_id}' | get_node | [backend/app/modules/infrastructure/router.py:338](../../../backend/app/modules/infrastructure/router.py#L338) |
| PUT | '/infrastructure/nodes/{node_id}' | update_node | [backend/app/modules/infrastructure/router.py:350](../../../backend/app/modules/infrastructure/router.py#L350) |
| DELETE | '/infrastructure/nodes/{node_id}' | delete_node | [backend/app/modules/infrastructure/router.py:368](../../../backend/app/modules/infrastructure/router.py#L368) |
| GET | '/infrastructure/routes' | list_routes | [backend/app/modules/infrastructure/router.py:383](../../../backend/app/modules/infrastructure/router.py#L383) |
| POST | '/infrastructure/routes' | create_route | [backend/app/modules/infrastructure/router.py:411](../../../backend/app/modules/infrastructure/router.py#L411) |
| GET | '/infrastructure/routes/{route_id}' | get_route | [backend/app/modules/infrastructure/router.py:428](../../../backend/app/modules/infrastructure/router.py#L428) |
| DELETE | '/infrastructure/routes/{route_id}' | delete_route | [backend/app/modules/infrastructure/router.py:440](../../../backend/app/modules/infrastructure/router.py#L440) |
| GET | '/infrastructure/summary' | infrastructure_summary | [backend/app/modules/infrastructure/router.py:455](../../../backend/app/modules/infrastructure/router.py#L455) |
| GET | '/infrastructure/dashboard-map' | infrastructure_dashboard_map | [backend/app/modules/infrastructure/router.py:486](../../../backend/app/modules/infrastructure/router.py#L486) |
| GET | '/infrastructure/map' | infrastructure_map | [backend/app/modules/infrastructure/router.py:537](../../../backend/app/modules/infrastructure/router.py#L537) |
| GET | '/infrastructure/utilisation' | infrastructure_utilisation | [backend/app/modules/infrastructure/router.py:678](../../../backend/app/modules/infrastructure/router.py#L678) |
| GET | '/infrastructure/nodes/{node_id}/ports' | list_ports | [backend/app/modules/infrastructure/router.py:727](../../../backend/app/modules/infrastructure/router.py#L727) |
| POST | '/infrastructure/nodes/{node_id}/ports' | create_port | [backend/app/modules/infrastructure/router.py:742](../../../backend/app/modules/infrastructure/router.py#L742) |
| PATCH | '/infrastructure/ports/{port_id}' | update_port | [backend/app/modules/infrastructure/router.py:764](../../../backend/app/modules/infrastructure/router.py#L764) |
| DELETE | '/infrastructure/ports/{port_id}' | delete_port | [backend/app/modules/infrastructure/router.py:781](../../../backend/app/modules/infrastructure/router.py#L781) |
| GET | '/infrastructure/capacity-alerts' | list_capacity_alerts | [backend/app/modules/infrastructure/router.py:808](../../../backend/app/modules/infrastructure/router.py#L808) |
| PATCH | '/infrastructure/capacity-alerts/{alert_id}/resolve' | resolve_capacity_alert | [backend/app/modules/infrastructure/router.py:821](../../../backend/app/modules/infrastructure/router.py#L821) |
| GET | '/infrastructure/subscribers' | list_subscribers | [backend/app/modules/infrastructure/router.py:853](../../../backend/app/modules/infrastructure/router.py#L853) |
| POST | '/infrastructure/sync-ports' | trigger_sync_ports | [backend/app/modules/infrastructure/router.py:887](../../../backend/app/modules/infrastructure/router.py#L887) |
| GET | '/infrastructure/upload-types' | list_upload_types | [backend/app/modules/infrastructure/router.py:924](../../../backend/app/modules/infrastructure/router.py#L924) |
| GET | '/infrastructure/upload-types/{asset_type}/template' | download_upload_template | [backend/app/modules/infrastructure/router.py:959](../../../backend/app/modules/infrastructure/router.py#L959) |
| POST | '/infrastructure/upload/{asset_type}' | upload_asset_file | [backend/app/modules/infrastructure/router.py:1007](../../../backend/app/modules/infrastructure/router.py#L1007) |
| GET | '/infrastructure/upload/{session_id}' | get_upload_session | [backend/app/modules/infrastructure/router.py:1056](../../../backend/app/modules/infrastructure/router.py#L1056) |
| POST | '/infrastructure/upload/{session_id}/commit' | commit_upload_session | [backend/app/modules/infrastructure/router.py:1073](../../../backend/app/modules/infrastructure/router.py#L1073) |
| GET | '/infrastructure/upload/{session_id}/error-report' | download_error_report | [backend/app/modules/infrastructure/router.py:1102](../../../backend/app/modules/infrastructure/router.py#L1102) |
| GET | '/infrastructure/cabinets' | list_cabinets | [backend/app/modules/infrastructure/router.py:1172](../../../backend/app/modules/infrastructure/router.py#L1172) |
| GET | '/infrastructure/olts' | list_olts | [backend/app/modules/infrastructure/router.py:1200](../../../backend/app/modules/infrastructure/router.py#L1200) |
| GET | '/infrastructure/splitters' | list_splitters | [backend/app/modules/infrastructure/router.py:1228](../../../backend/app/modules/infrastructure/router.py#L1228) |
| POST | '/infrastructure/deletion/{asset_type}' | upload_deletion_file | [backend/app/modules/infrastructure/router.py:1326](../../../backend/app/modules/infrastructure/router.py#L1326) |
| GET | '/infrastructure/deletion/{session_id}' | get_deletion_session | [backend/app/modules/infrastructure/router.py:1435](../../../backend/app/modules/infrastructure/router.py#L1435) |
| POST | '/infrastructure/deletion/{session_id}/execute' | execute_deletion_session | [backend/app/modules/infrastructure/router.py:1452](../../../backend/app/modules/infrastructure/router.py#L1452) |
| GET | '/infrastructure/audit' | list_infra_audit_log | [backend/app/modules/infrastructure/router.py:1512](../../../backend/app/modules/infrastructure/router.py#L1512) |
| GET | '/infrastructure/audit/{entry_id}' | get_infra_audit_entry | [backend/app/modules/infrastructure/router.py:1561](../../../backend/app/modules/infrastructure/router.py#L1561) |
| GET | '/network/assets' | list_assets | [backend/app/modules/network/router.py:65](../../../backend/app/modules/network/router.py#L65) |
| GET | '/network/search' | search_assets | [backend/app/modules/network/router.py:86](../../../backend/app/modules/network/router.py#L86) |
| POST | '/network/assets/sync-uploaded' | sync_uploaded_assets | [backend/app/modules/network/router.py:102](../../../backend/app/modules/network/router.py#L102) |
| POST | '/network/assets' | create_asset | [backend/app/modules/network/router.py:111](../../../backend/app/modules/network/router.py#L111) |
| GET | '/network/assets/{asset_id}' | get_asset | [backend/app/modules/network/router.py:121](../../../backend/app/modules/network/router.py#L121) |
| PATCH | '/network/assets/{asset_id}' | update_asset | [backend/app/modules/network/router.py:131](../../../backend/app/modules/network/router.py#L131) |
| DELETE | '/network/assets/{asset_id}' | delete_asset | [backend/app/modules/network/router.py:142](../../../backend/app/modules/network/router.py#L142) |
| GET | '/network/catalogue' | get_catalogue | [backend/app/modules/network/router.py:153](../../../backend/app/modules/network/router.py#L153) |
| GET | '/network/codes/next' | preview_next_code | [backend/app/modules/network/router.py:158](../../../backend/app/modules/network/router.py#L158) |
| GET | '/network/cables' | list_cables | [backend/app/modules/network/router.py:175](../../../backend/app/modules/network/router.py#L175) |
| POST | '/network/cables' | create_cable | [backend/app/modules/network/router.py:194](../../../backend/app/modules/network/router.py#L194) |
| GET | '/network/cables/{cable_id}' | get_cable | [backend/app/modules/network/router.py:204](../../../backend/app/modules/network/router.py#L204) |
| PATCH | '/network/cables/{cable_id}' | update_cable | [backend/app/modules/network/router.py:214](../../../backend/app/modules/network/router.py#L214) |
| DELETE | '/network/cables/{cable_id}' | delete_cable | [backend/app/modules/network/router.py:225](../../../backend/app/modules/network/router.py#L225) |
| GET | '/network/assets/{asset_id}/connections' | get_asset_connections | [backend/app/modules/network/router.py:236](../../../backend/app/modules/network/router.py#L236) |
| GET | '/network/assets/{asset_id}/trace' | trace_asset | [backend/app/modules/network/router.py:246](../../../backend/app/modules/network/router.py#L246) |
| GET | '/network/assets/{asset_id}/utilisation' | asset_utilisation | [backend/app/modules/network/router.py:257](../../../backend/app/modules/network/router.py#L257) |
| POST | '/network/connections' | create_connection | [backend/app/modules/network/router.py:267](../../../backend/app/modules/network/router.py#L267) |
| DELETE | '/network/connections/{connection_id}' | delete_connection | [backend/app/modules/network/router.py:277](../../../backend/app/modules/network/router.py#L277) |
| GET | '/network/cables/{cable_id}/fibers' | list_cable_fibres | [backend/app/modules/network/router.py:286](../../../backend/app/modules/network/router.py#L286) |
| PATCH | '/network/cables/{cable_id}/fibers/{fiber_no}' | update_cable_fibre | [backend/app/modules/network/router.py:296](../../../backend/app/modules/network/router.py#L296) |
| POST | '' | create_workflow | [backend/app/modules/organisation/workflow_router.py:100](../../../backend/app/modules/organisation/workflow_router.py#L100) |
| GET | '' | list_workflows | [backend/app/modules/organisation/workflow_router.py:118](../../../backend/app/modules/organisation/workflow_router.py#L118) |
| GET | '/{workflow_id}' | get_workflow | [backend/app/modules/organisation/workflow_router.py:129](../../../backend/app/modules/organisation/workflow_router.py#L129) |
| PUT | '/{workflow_id}' | update_workflow | [backend/app/modules/organisation/workflow_router.py:143](../../../backend/app/modules/organisation/workflow_router.py#L143) |
| POST | '/{workflow_id}/edges' | add_edge | [backend/app/modules/organisation/workflow_router.py:161](../../../backend/app/modules/organisation/workflow_router.py#L161) |
| DELETE | '/{workflow_id}/edges/{edge_id}' | remove_edge | [backend/app/modules/organisation/workflow_router.py:186](../../../backend/app/modules/organisation/workflow_router.py#L186) |
| PUT | '/{workflow_id}/edges/{edge_id}' | update_edge | [backend/app/modules/organisation/workflow_router.py:199](../../../backend/app/modules/organisation/workflow_router.py#L199) |
| POST | '/{workflow_id}/validate' | validate_workflow | [backend/app/modules/organisation/workflow_router.py:224](../../../backend/app/modules/organisation/workflow_router.py#L224) |
| POST | '/{workflow_id}/publish' | publish_workflow | [backend/app/modules/organisation/workflow_router.py:235](../../../backend/app/modules/organisation/workflow_router.py#L235) |
| POST | '/{workflow_id}/clone' | clone_workflow | [backend/app/modules/organisation/workflow_router.py:251](../../../backend/app/modules/organisation/workflow_router.py#L251) |
| DELETE | '/{workflow_id}' | delete_workflow | [backend/app/modules/organisation/workflow_router.py:267](../../../backend/app/modules/organisation/workflow_router.py#L267) |
| GET | '/trends' | get_trends | [backend/app/modules/reports/trends.py:180](../../../backend/app/modules/reports/trends.py#L180) |
| GET | '/organisation' | get_org_settings | [backend/app/modules/settings/router.py:96](../../../backend/app/modules/settings/router.py#L96) |
| PATCH | '/organisation' | update_org_settings | [backend/app/modules/settings/router.py:127](../../../backend/app/modules/settings/router.py#L127) |
| GET | '/departments' | list_departments | [backend/app/modules/settings/router.py:162](../../../backend/app/modules/settings/router.py#L162) |
| POST | '/departments' | create_department | [backend/app/modules/settings/router.py:184](../../../backend/app/modules/settings/router.py#L184) |
| PUT | '/departments/{dept_id}' | update_department | [backend/app/modules/settings/router.py:202](../../../backend/app/modules/settings/router.py#L202) |
| DELETE | '/departments/{dept_id}' | delete_department | [backend/app/modules/settings/router.py:224](../../../backend/app/modules/settings/router.py#L224) |
| GET | '/departments/{dept_id}/features' | list_dept_features | [backend/app/modules/settings/router.py:240](../../../backend/app/modules/settings/router.py#L240) |
| POST | '/departments/{dept_id}/features' | grant_dept_feature | [backend/app/modules/settings/router.py:269](../../../backend/app/modules/settings/router.py#L269) |
| DELETE | '/departments/{dept_id}/features/{feature_key}' | revoke_dept_feature | [backend/app/modules/settings/router.py:296](../../../backend/app/modules/settings/router.py#L296) |
| GET | '/roles' | list_roles | [backend/app/modules/settings/router.py:315](../../../backend/app/modules/settings/router.py#L315) |
| POST | '/roles' | create_custom_role | [backend/app/modules/settings/router.py:338](../../../backend/app/modules/settings/router.py#L338) |
| GET | '/regions' | list_regions_settings | [backend/app/modules/settings/router.py:369](../../../backend/app/modules/settings/router.py#L369) |
| POST | '/regions' | create_region | [backend/app/modules/settings/router.py:386](../../../backend/app/modules/settings/router.py#L386) |
| GET | '/feature-permissions' | list_feature_permissions | [backend/app/modules/settings/router.py:406](../../../backend/app/modules/settings/router.py#L406) |
| PATCH | '/organisation/brand' | update_org_brand | [backend/app/modules/settings/router.py:430](../../../backend/app/modules/settings/router.py#L430) |
| GET | '/pipelines' | list_pipelines | [backend/app/modules/settings/router.py:479](../../../backend/app/modules/settings/router.py#L479) |
| POST | '/pipelines' | create_pipeline | [backend/app/modules/settings/router.py:493](../../../backend/app/modules/settings/router.py#L493) |
| PUT | '/pipelines/{template_id}/stages' | update_pipeline_stages | [backend/app/modules/settings/router.py:513](../../../backend/app/modules/settings/router.py#L513) |
| GET | '/integrations' | list_integrations | [backend/app/modules/settings/router.py:591](../../../backend/app/modules/settings/router.py#L591) |
| GET | '/integrations/smartolt' | get_smartolt_config | [backend/app/modules/settings/router.py:648](../../../backend/app/modules/settings/router.py#L648) |
| POST | '/integrations/smartolt' | create_smartolt_config | [backend/app/modules/settings/router.py:663](../../../backend/app/modules/settings/router.py#L663) |
| PATCH | '/integrations/smartolt' | update_smartolt_config | [backend/app/modules/settings/router.py:691](../../../backend/app/modules/settings/router.py#L691) |
| GET | '/integrations/smartolt/olt-map' | list_olt_map | [backend/app/modules/settings/router.py:717](../../../backend/app/modules/settings/router.py#L717) |
| POST | '/integrations/smartolt/olt-map' | add_olt_mapping | [backend/app/modules/settings/router.py:730](../../../backend/app/modules/settings/router.py#L730) |
| DELETE | '/integrations/smartolt/olt-map/{mapping_id}' | delete_olt_mapping | [backend/app/modules/settings/router.py:752](../../../backend/app/modules/settings/router.py#L752) |
| GET | '/integrations/{key}/config' | get_integration_config | [backend/app/modules/settings/router.py:796](../../../backend/app/modules/settings/router.py#L796) |
| POST | '/integrations/{key}/config' | save_integration_config | [backend/app/modules/settings/router.py:814](../../../backend/app/modules/settings/router.py#L814) |
| DELETE | '/integrations/{key}/config' | remove_integration_config | [backend/app/modules/settings/router.py:844](../../../backend/app/modules/settings/router.py#L844) |
| GET | '/notification-rules' | list_notification_rules | [backend/app/modules/settings/router.py:903](../../../backend/app/modules/settings/router.py#L903) |
| POST | '/notification-rules' | create_notification_rule | [backend/app/modules/settings/router.py:917](../../../backend/app/modules/settings/router.py#L917) |
| PATCH | '/notification-rules/{rule_id}' | update_notification_rule | [backend/app/modules/settings/router.py:939](../../../backend/app/modules/settings/router.py#L939) |
| DELETE | '/notification-rules/{rule_id}' | delete_notification_rule | [backend/app/modules/settings/router.py:962](../../../backend/app/modules/settings/router.py#L962) |
| POST | '/notification-rules/{rule_id}/test' | test_notification_rule | [backend/app/modules/settings/router.py:976](../../../backend/app/modules/settings/router.py#L976) |
| GET | '/infrastructure/monitoring' | list_monitoring_configs | [backend/app/modules/settings/router.py:1064](../../../backend/app/modules/settings/router.py#L1064) |
| POST | '/infrastructure/monitoring' | create_monitoring_config | [backend/app/modules/settings/router.py:1076](../../../backend/app/modules/settings/router.py#L1076) |
| PUT | '/infrastructure/monitoring/{config_id}' | update_monitoring_config | [backend/app/modules/settings/router.py:1090](../../../backend/app/modules/settings/router.py#L1090) |
| DELETE | '/infrastructure/monitoring/{config_id}' | delete_monitoring_config | [backend/app/modules/settings/router.py:1108](../../../backend/app/modules/settings/router.py#L1108) |
| GET | '/infrastructure/alert-rules' | list_alert_rules | [backend/app/modules/settings/router.py:1122](../../../backend/app/modules/settings/router.py#L1122) |
| POST | '/infrastructure/alert-rules' | create_alert_rule | [backend/app/modules/settings/router.py:1134](../../../backend/app/modules/settings/router.py#L1134) |
| PUT | '/infrastructure/alert-rules/{rule_id}' | update_alert_rule | [backend/app/modules/settings/router.py:1148](../../../backend/app/modules/settings/router.py#L1148) |
| DELETE | '/infrastructure/alert-rules/{rule_id}' | delete_alert_rule | [backend/app/modules/settings/router.py:1166](../../../backend/app/modules/settings/router.py#L1166) |
| GET | '/shifts' | list_shifts | [backend/app/modules/shifts/router.py:157](../../../backend/app/modules/shifts/router.py#L157) |
| POST | '/shifts' | create_shift | [backend/app/modules/shifts/router.py:165](../../../backend/app/modules/shifts/router.py#L165) |
| DELETE | '/shifts/{sid}' | delete_shift | [backend/app/modules/shifts/router.py:189](../../../backend/app/modules/shifts/router.py#L189) |
| GET | '/shifts/weekly' | get_weekly_schedule | [backend/app/modules/shifts/router.py:210](../../../backend/app/modules/shifts/router.py#L210) |
| GET | '/shifts/assignments' | list_assignments | [backend/app/modules/shifts/router.py:268](../../../backend/app/modules/shifts/router.py#L268) |
| POST | '/shifts/assignments' | create_assignment | [backend/app/modules/shifts/router.py:294](../../../backend/app/modules/shifts/router.py#L294) |
| PATCH | '/shifts/assignments/{aid}/status' | update_assignment_status | [backend/app/modules/shifts/router.py:342](../../../backend/app/modules/shifts/router.py#L342) |
| GET | '/shifts/assignments/{aid}/comments' | list_handover_comments | [backend/app/modules/shifts/router.py:358](../../../backend/app/modules/shifts/router.py#L358) |
| POST | '/shifts/assignments/{aid}/comments' | post_handover_comment | [backend/app/modules/shifts/router.py:390](../../../backend/app/modules/shifts/router.py#L390) |
| GET | '/shifts/assignments/{aid}/reassignment-requests' | list_assignment_reassignment_requests | [backend/app/modules/shifts/router.py:428](../../../backend/app/modules/shifts/router.py#L428) |
| POST | '/shifts/assignments/{aid}/reassignment-requests' | create_reassignment_request | [backend/app/modules/shifts/router.py:464](../../../backend/app/modules/shifts/router.py#L464) |
| GET | '/shifts/reassignment-requests/pending' | list_pending_reassignment_requests | [backend/app/modules/shifts/router.py:530](../../../backend/app/modules/shifts/router.py#L530) |
| PATCH | '/shifts/reassignment-requests/{rid}/decision' | decide_reassignment_request | [backend/app/modules/shifts/router.py:553](../../../backend/app/modules/shifts/router.py#L553) |
| DELETE | '/shifts/assignments/{aid}' | delete_assignment | [backend/app/modules/shifts/router.py:661](../../../backend/app/modules/shifts/router.py#L661) |
| GET | '/shifts/swap-requests' | list_swap_requests | [backend/app/modules/shifts/router.py:674](../../../backend/app/modules/shifts/router.py#L674) |
| POST | '/shifts/swap-requests' | create_swap_request | [backend/app/modules/shifts/router.py:687](../../../backend/app/modules/shifts/router.py#L687) |
| PATCH | '/shifts/swap-requests/{rid}/respond' | respond_swap_request | [backend/app/modules/shifts/router.py:705](../../../backend/app/modules/shifts/router.py#L705) |
| GET | '' | list_staff | [backend/app/modules/staff/router.py:23](../../../backend/app/modules/staff/router.py#L23) |
| POST | '' | create_staff | [backend/app/modules/staff/router.py:41](../../../backend/app/modules/staff/router.py#L41) |
| GET | '/check/email' | check_email | [backend/app/modules/staff/router.py:51](../../../backend/app/modules/staff/router.py#L51) |
| GET | '/check/username' | check_username | [backend/app/modules/staff/router.py:61](../../../backend/app/modules/staff/router.py#L61) |
| GET | '/{user_id}' | get_staff | [backend/app/modules/staff/router.py:78](../../../backend/app/modules/staff/router.py#L78) |
| PUT | '/{user_id}' | update_staff | [backend/app/modules/staff/router.py:88](../../../backend/app/modules/staff/router.py#L88) |
| DELETE | '/{user_id}' | delete_staff | [backend/app/modules/staff/router.py:99](../../../backend/app/modules/staff/router.py#L99) |
| PATCH | '/{user_id}/status' | update_status | [backend/app/modules/staff/router.py:110](../../../backend/app/modules/staff/router.py#L110) |
| GET | '/{user_id}/performance' | get_staff_performance | [backend/app/modules/staff/router.py:121](../../../backend/app/modules/staff/router.py#L121) |
| GET | '/board' | get_board | [backend/app/modules/tasks/router.py:987](../../../backend/app/modules/tasks/router.py#L987) |
| GET | '/my' | my_tasks | [backend/app/modules/tasks/router.py:998](../../../backend/app/modules/tasks/router.py#L998) |
| GET | '/status-board' | get_status_board | [backend/app/modules/tasks/router.py:1007](../../../backend/app/modules/tasks/router.py#L1007) |
| GET | '/deleted' | list_deleted_tasks | [backend/app/modules/tasks/router.py:1018](../../../backend/app/modules/tasks/router.py#L1018) |
| GET | '/department-inbox' | department_inbox | [backend/app/modules/tasks/router.py:1037](../../../backend/app/modules/tasks/router.py#L1037) |
| GET | '/staff/department' | get_department_staff | [backend/app/modules/tasks/router.py:1067](../../../backend/app/modules/tasks/router.py#L1067) |
| GET | '/pipeline' | get_pipeline_board | [backend/app/modules/tasks/router.py:1141](../../../backend/app/modules/tasks/router.py#L1141) |
| GET | '/archive/search' | archive_search | [backend/app/modules/tasks/router.py:1207](../../../backend/app/modules/tasks/router.py#L1207) |
| GET | '' | list_tasks | [backend/app/modules/tasks/router.py:1256](../../../backend/app/modules/tasks/router.py#L1256) |
| POST | '' | create_task | [backend/app/modules/tasks/router.py:1270](../../../backend/app/modules/tasks/router.py#L1270) |
| POST | '/from-app/{source_app}' | create_task_from_app | [backend/app/modules/tasks/router.py:1297](../../../backend/app/modules/tasks/router.py#L1297) |
| PUT | '/{task_id}' | update_task | [backend/app/modules/tasks/router.py:1323](../../../backend/app/modules/tasks/router.py#L1323) |
| PATCH | '/{task_id}/status' | update_task_status | [backend/app/modules/tasks/router.py:1334](../../../backend/app/modules/tasks/router.py#L1334) |
| POST | '/{task_id}/transition' | transition_task | [backend/app/modules/tasks/router.py:1347](../../../backend/app/modules/tasks/router.py#L1347) |
| POST | '/{task_id}/assign' | assign_task | [backend/app/modules/tasks/router.py:1372](../../../backend/app/modules/tasks/router.py#L1372) |
| POST | '/{task_id}/reassign' | reassign_task | [backend/app/modules/tasks/router.py:1388](../../../backend/app/modules/tasks/router.py#L1388) |
| POST | '/{task_id}/forward' | forward_task | [backend/app/modules/tasks/router.py:1402](../../../backend/app/modules/tasks/router.py#L1402) |
| POST | '/{task_id}/push-back' | push_back_task | [backend/app/modules/tasks/router.py:1417](../../../backend/app/modules/tasks/router.py#L1417) |
| POST | '/{task_id}/forward-dept' | forward_dept | [backend/app/modules/tasks/router.py:1434](../../../backend/app/modules/tasks/router.py#L1434) |
| POST | '/{task_id}/return-dept' | return_dept | [backend/app/modules/tasks/router.py:1446](../../../backend/app/modules/tasks/router.py#L1446) |
| POST | '/{task_id}/escalate' | escalate_task | [backend/app/modules/tasks/router.py:1458](../../../backend/app/modules/tasks/router.py#L1458) |
| POST | '/{task_id}/mark-done' | mark_done | [backend/app/modules/tasks/router.py:1475](../../../backend/app/modules/tasks/router.py#L1475) |
| POST | '/{task_id}/approve-done' | approve_done | [backend/app/modules/tasks/router.py:1487](../../../backend/app/modules/tasks/router.py#L1487) |
| POST | '/{task_id}/reject-done' | reject_done | [backend/app/modules/tasks/router.py:1499](../../../backend/app/modules/tasks/router.py#L1499) |
| POST | '/{task_id}/start' | start_task | [backend/app/modules/tasks/router.py:1516](../../../backend/app/modules/tasks/router.py#L1516) |
| POST | '/{task_id}/submit-review' | submit_task_for_review | [backend/app/modules/tasks/router.py:1523](../../../backend/app/modules/tasks/router.py#L1523) |
| POST | '/{task_id}/block' | block_task | [backend/app/modules/tasks/router.py:1530](../../../backend/app/modules/tasks/router.py#L1530) |
| POST | '/{task_id}/unblock' | unblock_task | [backend/app/modules/tasks/router.py:1537](../../../backend/app/modules/tasks/router.py#L1537) |
| POST | '/{task_id}/done' | done_task | [backend/app/modules/tasks/router.py:1544](../../../backend/app/modules/tasks/router.py#L1544) |
| POST | '/{task_id}/archive' | archive_task | [backend/app/modules/tasks/router.py:1552](../../../backend/app/modules/tasks/router.py#L1552) |
| POST | '/{task_id}/reopen' | reopen_task | [backend/app/modules/tasks/router.py:1561](../../../backend/app/modules/tasks/router.py#L1561) |
| DELETE | '/{task_id}' | delete_task | [backend/app/modules/tasks/router.py:1580](../../../backend/app/modules/tasks/router.py#L1580) |
| POST | '/{task_id}/restore' | restore_task | [backend/app/modules/tasks/router.py:1592](../../../backend/app/modules/tasks/router.py#L1592) |
| DELETE | '/{task_id}/purge' | purge_task | [backend/app/modules/tasks/router.py:1604](../../../backend/app/modules/tasks/router.py#L1604) |
| GET | '/{task_id}/pipeline-history' | get_pipeline_history | [backend/app/modules/tasks/router.py:1617](../../../backend/app/modules/tasks/router.py#L1617) |
| GET | '/{task_id}/timeline' | get_task_timeline | [backend/app/modules/tasks/router.py:1648](../../../backend/app/modules/tasks/router.py#L1648) |
| POST | '/{task_id}/timeline' | post_task_timeline_comment | [backend/app/modules/tasks/router.py:1768](../../../backend/app/modules/tasks/router.py#L1768) |
| GET | '/{task_id}' | get_task | [backend/app/modules/tasks/router.py:1803](../../../backend/app/modules/tasks/router.py#L1803) |
| POST | '/{task_id}/comments' | add_comment | [backend/app/modules/tasks/router.py:1821](../../../backend/app/modules/tasks/router.py#L1821) |
| POST | '/{task_id}/comments/{comment_id}/replies' | reply_to_comment | [backend/app/modules/tasks/router.py:1851](../../../backend/app/modules/tasks/router.py#L1851) |
| PATCH | '/{task_id}/comments/{comment_id}/resolve' | resolve_comment | [backend/app/modules/tasks/router.py:1868](../../../backend/app/modules/tasks/router.py#L1868) |
| PATCH | '/{task_id}/comments/{comment_id}/approve' | approve_comment | [backend/app/modules/tasks/router.py:1875](../../../backend/app/modules/tasks/router.py#L1875) |
| PATCH | '/{task_id}/comments/{comment_id}/reject' | reject_comment | [backend/app/modules/tasks/router.py:1882](../../../backend/app/modules/tasks/router.py#L1882) |
| GET | '/{task_id}/dependencies' | list_dependencies | [backend/app/modules/tasks/router.py:1891](../../../backend/app/modules/tasks/router.py#L1891) |
| POST | '/{task_id}/dependencies' | add_dependency | [backend/app/modules/tasks/router.py:1897](../../../backend/app/modules/tasks/router.py#L1897) |
| DELETE | '/{task_id}/dependencies/{dependency_id}' | remove_dependency | [backend/app/modules/tasks/router.py:1904](../../../backend/app/modules/tasks/router.py#L1904) |
| GET | '/{task_id}/audit' | get_task_audit | [backend/app/modules/tasks/router.py:1911](../../../backend/app/modules/tasks/router.py#L1911) |
| POST | '/{task_id}/clone' | clone_task | [backend/app/modules/tasks/router.py:1919](../../../backend/app/modules/tasks/router.py#L1919) |
| GET | '/{task_id}/archive-references' | get_archive_references | [backend/app/modules/tasks/router.py:1928](../../../backend/app/modules/tasks/router.py#L1928) |
| GET | '/analytics/assignments' | get_assignment_analytics | [backend/app/modules/tasks/router.py:1976](../../../backend/app/modules/tasks/router.py#L1976) |
| GET | '/analytics/departments' | get_department_analytics | [backend/app/modules/tasks/router.py:2086](../../../backend/app/modules/tasks/router.py#L2086) |
| POST | '/register' | register_tenant | [backend/app/modules/tenants/router.py:23](../../../backend/app/modules/tenants/router.py#L23) |
| GET | '/me' | get_my_tenant | [backend/app/modules/tenants/router.py:60](../../../backend/app/modules/tenants/router.py#L60) |
| PATCH | '/me' | update_tenant_settings | [backend/app/modules/tenants/router.py:89](../../../backend/app/modules/tenants/router.py#L89) |
| GET | '/webhooks/keys' | list_keys | [backend/app/modules/webhooks/router.py:134](../../../backend/app/modules/webhooks/router.py#L134) |
| POST | '/webhooks/keys' | create_key | [backend/app/modules/webhooks/router.py:155](../../../backend/app/modules/webhooks/router.py#L155) |
| DELETE | '/webhooks/keys/{key_id}' | deactivate_key | [backend/app/modules/webhooks/router.py:185](../../../backend/app/modules/webhooks/router.py#L185) |
| POST | '/webhooks/receive' | receive_webhook | [backend/app/modules/webhooks/router.py:206](../../../backend/app/modules/webhooks/router.py#L206) |

## Frontend type and interface catalogue

These include domain and UI types, not exclusively validation schemas.

| File | Declarations |
|---|---|
| [frontend/shared-types/index.ts:7](../../../frontend/shared-types/index.ts#L7) | APIResponse, PaginatedResponse, ErrorDetail, APIError, AuthUser, TokenResponse, LoginRequest, Role, RoleName, Permission, UserScope, UserRoleHistory, Department, Team, Region, StaffStatus, EmploymentType, StaffProfileSummary, StaffProfile, CreateStaffRequest, TaskPriority, TaskStatus, DeadlineBucket, CommentType, ApprovalAction, TaskDependency, Task, TaskComment, AddCommentRequest, TransitionRequest, TaskBoard, TaskStatusBoard, CreateTaskRequest, ProjectStatus, ProjectType, Project, PipelineTemplateStage, PipelineTemplate, PipelineStageStatus, PipelineStatus, StageComment, ProjectPipelineStage, ProjectPipelineResponse, OutageSeverity, OutageStatus, OutageIncident, ApprovalStatus, OnboardingRequest, NotificationType, Notification, AuditLog, FormFieldType, FormContext, DependencyOperator, DependencyAction, FormFieldDependency, FormField, FormSchema, FormSubmission, FormData, ReportSummary, TaskTriggerType, Pipeline, Stage, TaskSummary, AutomationTrigger, AutomationAction, AutomationCondition, AutomationRule, TaskAuditEntry, OutageTimelineEntry, SmartOLTConfig, SmartOLTOltMap, InfraPort, InfraSubscriber, InfraCapacityAlert, InfraMonitoringConfig, InfraAlertRule, InfraMapSite, InfraMapNode, InfraMapRoute, InfraMapCabinet, InfraMapOLT, InfraMapSplitter, InfraMapData, InfraUtilisationPoint, Shift, ShiftAssignment, ShiftSwapRequest, ShiftReassignmentRequest, OutageNotificationRule, TrendMetric, TrendBucket, TrendPoint, TrendSeries, NetLifecycleStatus, NetAssetType, NetCableCategory, NetTier, NetCreationMethod, NetAssetSummary, NetAssetRef, NetAsset, NetAssetPage, NetBackfillResult, GisLayer, GisLayerGroup, GisLayerRegistry, GisBounds, NetFieldKind, NetFieldSpec, NetCatalogueAssetType, NetCatalogueCableCategory, NetRouteMethod, NetCatalogue, NetCableSummary, NetCable, NetCablePage, UploadTypeSpec, NetConnectionType, NetCableRef, NetConnection, NetAssetConnections, NetTraceAsset, NetTraceHop, NetTraceDirection, NetTrace, NetUtilisationState, NetUtilisationBasis, NetUtilisation, NetFibreStatus, NetFibre, DesignStatus, DesignInputLayerKey, DesignVersionRef, Design, DesignInputLayer, DesignInputUploadResult, DesignSummary, DesignBoqGroup, DesignBoqQuantity, DesignBoq, DesignIssueSeverity, DesignIssue, DesignValidation, DesignRoute, DesignRunStatus, DesignRunApplied, DesignGenerateStatus, ImportableRun, DesignImportResult, EngineFinding, DesignOpKind, DesignCableEnd, DesignOperationBody, DesignReuse, DesignAssetChangeKind, DesignAssetFields, DesignAssetChange, DesignOpHistory, DesignRerouted, DesignBoqChange, DesignDelta, DesignOpResult, DesignOpLog, DesignSnapKind, DesignSnapCandidate, DesignSnap, DesignVersionInfo, DesignMove, DesignChange, DesignChangeClass, DesignClassifiedItem, DesignCompare, DesignRestoreResult, AuditEntry, ApprovalSubject, DesignApprovalStatus, ApprovalStep, ApprovalComment, ApprovalRequest, ApprovalGate, ApprovalOverview, BoqDiff, DeploymentAction, DeploymentItem, DeploymentRecord, DeploymentVariance, DeploymentProgress, DeploymentAdvanceResult, PromoteResult, ProductCategory, FeatureKind, CatalogueProduct, CatalogueTemplateSummary, CatalogueTemplateItem, CatalogueTemplate, CatalogueMapping, CatalogueLengthClass, CatalogueFeatureTypes, PricedOrigin, PricedLine, BoqWarning, PricedBoq, BoqChoices, BoqListRow, BoqRole, BoqChainMember, BoqParentChange, BoqChain, BaselineSource, BaselineLine, BoqBaseline, BoqDetail |
| [frontend/src/api/client.ts:6](../../../frontend/src/api/client.ts#L6) | AxiosInstance, InternalAxiosRequestConfig, QueueEntry, ApiError |
| [frontend/src/api/customers.api.ts:17](../../../frontend/src/api/customers.api.ts#L17) | CustomerListParams |
| [frontend/src/api/design.api.ts:13](../../../frontend/src/api/design.api.ts#L13) | DesignPatch, RouteEnd |
| [frontend/src/api/form-builder.api.ts:12](../../../frontend/src/api/form-builder.api.ts#L12) | AR, FieldTypeInfo, FormSchema, FieldDefinition, FormSchemaVersion, SchemaListResult, ValidationError, ValidationWarning, ValidationResult, FormSubmission, RendererConfig, FormAssociation, ContextSchema, MigrationStatus, MigrationChangeType, MigrationFieldChange, SchemaMigration, MigrationPlan, MigrationListResult, MigrationListEnvelope, MigrationPreviewRequest, catalogue |
| [frontend/src/api/fttx-designer.api.ts:17](../../../frontend/src/api/fttx-designer.api.ts#L17) | FttxRunStatusValue, FttxLayerKey, GeoJsonFeatureCollection, FttxDesignRun, FttxRunStatus, FttxDesignRunLayer, FttxDesignRunResults, FttxDedReport |
| [frontend/src/api/network.api.ts:14](../../../frontend/src/api/network.api.ts#L14) | NetworkSearchField, NetAssetPatch, NetCablePatch |
| [frontend/src/api/staff.api.ts:12](../../../frontend/src/api/staff.api.ts#L12) | StaffListFilters, StaffPerformance |
| [frontend/src/api/tasks.api.ts:28](../../../frontend/src/api/tasks.api.ts#L28) | TaskWorkflowPayload, ExternalTaskResponse, DeptStaffMember, ArchiveRef, AssignmentAnalyticsRow, DepartmentAnalyticsRow, ArchiveSearchResult, PipelineHistoryStage, TimelineEvent |
| [frontend/src/api/workflows.api.ts:17](../../../frontend/src/api/workflows.api.ts#L17) | APIResponse |
| [frontend/src/components/charts/ChartCanvas.tsx:9](../../../frontend/src/components/charts/ChartCanvas.tsx#L9) | ChartOption, ChartCanvasProps |
| [frontend/src/components/charts/ChartPanel.tsx:14](../../../frontend/src/components/charts/ChartPanel.tsx#L14) | ReactNode, ChartTheme, ChartStatus, ChartTable, ChartPanelProps |
| [frontend/src/components/charts/chartTheme.ts:12](../../../frontend/src/components/charts/chartTheme.ts#L12) | ChartTheme |
| [frontend/src/components/charts/options.ts:12](../../../frontend/src/components/charts/options.ts#L12) | SeriesSpec, Reference |
| [frontend/src/components/charts/Sparkline.tsx:10](../../../frontend/src/components/charts/Sparkline.tsx#L10) | SparklineProps |
| [frontend/src/components/ErrorBoundary.tsx:3](../../../frontend/src/components/ErrorBoundary.tsx#L3) | Props, State |
| [frontend/src/components/form-builder/FormRenderer.tsx:17](../../../frontend/src/components/form-builder/FormRenderer.tsx#L17) | FieldDefinition, FormSubmission, ValidationError, ValidationWarning, FormRendererProps, Condition, ConditionalLogic |
| [frontend/src/components/form-builder/SchemaChangeReview.tsx:19](../../../frontend/src/components/form-builder/SchemaChangeReview.tsx#L19) | FieldDefinition, MigrationPlan, StructuralChange |
| [frontend/src/components/form-builder/structuralDiff.ts:17](../../../frontend/src/components/form-builder/structuralDiff.ts#L17) | StructuralAction, StructuralChange |
| [frontend/src/components/forms/CoordinatesField.tsx:10](../../../frontend/src/components/forms/CoordinatesField.tsx#L10) | CoordValue, Props, Mode |
| [frontend/src/components/forms/DynamicForm.tsx:14](../../../frontend/src/components/forms/DynamicForm.tsx#L14) | Props, FieldState |
| [frontend/src/components/forms/FormFieldRenderer.tsx:10](../../../frontend/src/components/forms/FormFieldRenderer.tsx#L10) | Props |
| [frontend/src/components/fttx/FttxConfigFields.tsx:4](../../../frontend/src/components/fttx/FttxConfigFields.tsx#L4) | FttxSettings, Props |
| [frontend/src/components/fttx/fttxSettings.ts:5](../../../frontend/src/components/fttx/fttxSettings.ts#L5) | FttxSettings |
| [frontend/src/components/glass/commandPalette.ts:5](../../../frontend/src/components/glass/commandPalette.ts#L5) | ReactNode, PaletteCommand |
| [frontend/src/components/glass/GlassCommandPalette.tsx:13](../../../frontend/src/components/glass/GlassCommandPalette.tsx#L13) | KeyboardEvent, MutableRefObject, PaletteCommand, GlassCommandPaletteProps |
| [frontend/src/components/glass/GlassControls.tsx:16](../../../frontend/src/components/glass/GlassControls.tsx#L16) | ButtonHTMLAttributes, KeyboardEvent, ReactNode, Base, GlassButtonProps, GlassToolbarProps |
| [frontend/src/components/glass/GlassDrawer.tsx:21](../../../frontend/src/components/glass/GlassDrawer.tsx#L21) | CSSProperties, KeyboardEvent, ReactNode, GlassDrawerProps |
| [frontend/src/components/glass/GlassMenu.tsx:23](../../../frontend/src/components/glass/GlassMenu.tsx#L23) | Placement, UseFloatingReturn, HTMLProps, KeyboardEvent, MouseEvent, MutableRefObject, ReactNode, GlassMenuEntry, ActionEntry, MenuTriggerProps, GlassMenuProps, ContextMenuBindings, GlassContextMenuProps |
| [frontend/src/components/glass/GlassModal.tsx:24](../../../frontend/src/components/glass/GlassModal.tsx#L24) | CSSProperties, MutableRefObject, ReactNode, GlassModalSize, GlassModalProps |
| [frontend/src/components/glass/GlassPanel.tsx:8](../../../frontend/src/components/glass/GlassPanel.tsx#L8) | HTMLAttributes, GlassPanelProps |
| [frontend/src/components/glass/GlassPopover.tsx:20](../../../frontend/src/components/glass/GlassPopover.tsx#L20) | Placement, ReactElement, ReactNode, Ref, PopoverTriggerProps, GlassPopoverProps, GlassTooltipProps |
| [frontend/src/components/glass/GlassSelect.tsx:17](../../../frontend/src/components/glass/GlassSelect.tsx#L17) | CSSProperties, GlassSelectOption, GlassSelectProps |
| [frontend/src/components/glass/refraction.ts:19](../../../frontend/src/components/glass/refraction.ts#L19) | LiquidGlassConfig, DisplacementField, FilterEntry |
| [frontend/src/components/layout/Page.tsx:14](../../../frontend/src/components/layout/Page.tsx#L14) | GlassMenuEntry, PageAction, PageStat |
| [frontend/src/components/map/ResilientTileLayer.tsx:17](../../../frontend/src/components/map/ResilientTileLayer.tsx#L17) | Basemap, TileSource |
| [frontend/src/components/projects/AdvanceStageModal.tsx:14](../../../frontend/src/components/projects/AdvanceStageModal.tsx#L14) | AdvanceStageModalProps |
| [frontend/src/components/projects/PipelineStageRail.tsx:9](../../../frontend/src/components/projects/PipelineStageRail.tsx#L9) | PipelineStageRailProps |
| [frontend/src/components/projects/ProjectCard.tsx:3](../../../frontend/src/components/projects/ProjectCard.tsx#L3) | badge, Props, badge |
| [frontend/src/components/projects/PushBackModal.tsx:13](../../../frontend/src/components/projects/PushBackModal.tsx#L13) | PushBackModalProps |
| [frontend/src/components/projects/StageCommentThread.tsx:8](../../../frontend/src/components/projects/StageCommentThread.tsx#L8) | StageCommentThreadProps |
| [frontend/src/components/status/severity.ts:9](../../../frontend/src/components/status/severity.ts#L9) | LucideIcon |
| [frontend/src/components/status/StatusBadge.tsx:13](../../../frontend/src/components/status/StatusBadge.tsx#L13) | StatusBadgeProps, WorkflowState, StateBadgeProps |
| [frontend/src/components/timeline/ActivityTimeline.tsx:24](../../../frontend/src/components/timeline/ActivityTimeline.tsx#L24) | ActivityTimelineProps, filter |
| [frontend/src/components/timeline/TimelineCommentForm.tsx:11](../../../frontend/src/components/timeline/TimelineCommentForm.tsx#L11) | TimelineCommentFormProps |
| [frontend/src/components/timeline/TimelineEvent.tsx:14](../../../frontend/src/components/timeline/TimelineEvent.tsx#L14) | EventConfig, TimelineEventProps |
| [frontend/src/components/timeline/types.ts:6](../../../frontend/src/components/timeline/types.ts#L6) | TimelineEventType, TimelineEntityType, TimelineMention, TimelineMeta, TimelineEntry, AddCommentPayload |
| [frontend/src/components/ui/Badge.tsx:17](../../../frontend/src/components/ui/Badge.tsx#L17) | BadgeVariant, BadgeSize, BadgeTone, BadgeProps |
| [frontend/src/components/ui/Button.tsx:13](../../../frontend/src/components/ui/Button.tsx#L13) | ButtonVariant, ButtonSize, ButtonProps, Canonical |
| [frontend/src/components/ui/Card.tsx:11](../../../frontend/src/components/ui/Card.tsx#L11) | CardVariant, CardProps |
| [frontend/src/components/ui/DataTable.tsx:31](../../../frontend/src/components/ui/DataTable.tsx#L31) | Column, SortDir, SortState, Density, DataTableProps, SavedView |
| [frontend/src/components/ui/EmptyState.tsx:9](../../../frontend/src/components/ui/EmptyState.tsx#L9) | ButtonVariant, EmptyStateAction, EmptyStateProps |
| [frontend/src/components/ui/Input.tsx:13](../../../frontend/src/components/ui/Input.tsx#L13) | InputProps, TextareaProps |
| [frontend/src/components/ui/Modal.tsx:10](../../../frontend/src/components/ui/Modal.tsx#L10) | React, ModalSize, ModalProps |
| [frontend/src/components/ui/Pagination.tsx:9](../../../frontend/src/components/ui/Pagination.tsx#L9) | React, PaginationProps |
| [frontend/src/components/ui/Select.tsx:8](../../../frontend/src/components/ui/Select.tsx#L8) | React, SelectOption, SelectProps |
| [frontend/src/components/ui/SeverityRing.tsx:8](../../../frontend/src/components/ui/SeverityRing.tsx#L8) | SeverityLevel, SeverityRingProps |
| [frontend/src/components/ui/Skeleton.tsx:9](../../../frontend/src/components/ui/Skeleton.tsx#L9) | SkeletonProps |
| [frontend/src/components/ui/Spinner.tsx:8](../../../frontend/src/components/ui/Spinner.tsx#L8) | SpinnerSize, SpinnerProps |
| [frontend/src/components/ui/Tabs.tsx:9](../../../frontend/src/components/ui/Tabs.tsx#L9) | KeyboardEvent, ReactNode, TabItem |
| [frontend/src/components/ui/TicketBadge.tsx:10](../../../frontend/src/components/ui/TicketBadge.tsx#L10) | TicketBadgeProps |
| [frontend/src/components/ui/Toast.tsx:9](../../../frontend/src/components/ui/Toast.tsx#L9) | Toast |
| [frontend/src/dev/GlassPreview.tsx:17](../../../frontend/src/dev/GlassPreview.tsx#L17) | GlassMenuEntry, PaletteCommand, Severity |
| [frontend/src/features/network-map/AssetInspector.tsx:6](../../../frontend/src/features/network-map/AssetInspector.tsx#L6) | section, Draft, AssetRefTarget, Patchable, CapacityEdit, Props |
| [frontend/src/features/network-map/attributeFormat.ts:44](../../../frontend/src/features/network-map/attributeFormat.ts#L44) | Draft |
| [frontend/src/features/network-map/design/AutoDesignDrawer.tsx:97](../../../frontend/src/features/network-map/design/AutoDesignDrawer.tsx#L97) | Props |
| [frontend/src/features/network-map/design/BoundaryDraw.tsx:12](../../../frontend/src/features/network-map/design/BoundaryDraw.tsx#L12) | LngLat, Props |
| [frontend/src/features/network-map/design/DeploymentDrawer.tsx:29](../../../frontend/src/features/network-map/design/DeploymentDrawer.tsx#L29) | Row |
| [frontend/src/features/network-map/design/DeploymentLayer.tsx:16](../../../frontend/src/features/network-map/design/DeploymentLayer.tsx#L16) | AsBuiltCapture |
| [frontend/src/features/network-map/design/DesignDrawers.tsx:5](../../../frontend/src/features/network-map/design/DesignDrawers.tsx#L5) | and, ValidationProps, BoqProps |
| [frontend/src/features/network-map/design/designFormat.ts:25](../../../frontend/src/features/network-map/design/designFormat.ts#L25) | InputLayerMeta, Coords, LngLat |
| [frontend/src/features/network-map/design/DesignLayers.tsx:249](../../../frontend/src/features/network-map/design/DesignLayers.tsx#L249) | Props |
| [frontend/src/features/network-map/design/DesignPanel.tsx:15](../../../frontend/src/features/network-map/design/DesignPanel.tsx#L15) | InputLayerMeta, Props |
| [frontend/src/features/network-map/design/designQueries.ts:27](../../../frontend/src/features/network-map/design/designQueries.ts#L27) | QueryClient, DesignPatch |
| [frontend/src/features/network-map/design/designStore.ts:30](../../../frontend/src/features/network-map/design/designStore.ts#L30) | EditEvent, EditState, Step, DesignDrawer, DesignMode, AsBuiltCapture, CommentTarget, DesignView, DesignMapState |
| [frontend/src/features/network-map/design/DesignToolbar.tsx:18](../../../frontend/src/features/network-map/design/DesignToolbar.tsx#L18) | ToolbarProps, StripProps |
| [frontend/src/features/network-map/design/DesignWorkspace.tsx:33](../../../frontend/src/features/network-map/design/DesignWorkspace.tsx#L33) | LngLat, OverlayProps |
| [frontend/src/features/network-map/design/EditLayer.tsx:15](../../../frontend/src/features/network-map/design/EditLayer.tsx#L15) | LucideIcon, MenuAction, EditState, EditTarget, EditTool |
| [frontend/src/features/network-map/design/editMachine.ts:25](../../../frontend/src/features/network-map/design/editMachine.ts#L25) | EditTool, RouteMode, EditTarget, EditState, EditEvent, Step, Want |
| [frontend/src/features/network-map/design/ManualToolbar.tsx:15](../../../frontend/src/features/network-map/design/ManualToolbar.tsx#L15) | LucideIcon, EditTool |
| [frontend/src/features/network-map/design/PricedBoq.tsx:11](../../../frontend/src/features/network-map/design/PricedBoq.tsx#L11) | FormEvent |
| [frontend/src/features/network-map/design/ProjectDesigns.tsx:7](../../../frontend/src/features/network-map/design/ProjectDesigns.tsx#L7) | FormEvent |
| [frontend/src/features/network-map/design/VersionsDrawer.tsx:11](../../../frontend/src/features/network-map/design/VersionsDrawer.tsx#L11) | FormEvent |
| [frontend/src/features/network-map/design/ViewCard.tsx:13](../../../frontend/src/features/network-map/design/ViewCard.tsx#L13) | Props |
| [frontend/src/features/network-map/FeaturePopup.tsx:19](../../../frontend/src/features/network-map/FeaturePopup.tsx#L19) | LiveAssetChangeProps, Props |
| [frontend/src/features/network-map/FttxRunPreview.tsx:7](../../../frontend/src/features/network-map/FttxRunPreview.tsx#L7) | FttxDesignRunLayer, FttxDesignRunResults, FttxLayerKey, Column, Visibility, AttributeRow |
| [frontend/src/features/network-map/LayerPanel.tsx:113](../../../frontend/src/features/network-map/LayerPanel.tsx#L113) | Props |
| [frontend/src/features/network-map/LiveAssetChange.tsx:10](../../../frontend/src/features/network-map/LiveAssetChange.tsx#L10) | FormEvent, LiveAssetChangeProps, Form |
| [frontend/src/features/network-map/MapCanvas.tsx:18](../../../frontend/src/features/network-map/MapCanvas.tsx#L18) | ReactNode, MapCtx, TileHealth, Props |
| [frontend/src/features/network-map/mapContext.ts:10](../../../frontend/src/features/network-map/mapContext.ts#L10) | TileHealth, MapCtx |
| [frontend/src/features/network-map/MapContextMenu.tsx:9](../../../frontend/src/features/network-map/MapContextMenu.tsx#L9) | LucideIcon, MenuAction |
| [frontend/src/features/network-map/MapSearch.tsx:33](../../../frontend/src/features/network-map/MapSearch.tsx#L33) | Props |
| [frontend/src/features/network-map/markerImages.ts:19](../../../frontend/src/features/network-map/markerImages.ts#L19) | IconVariant |
| [frontend/src/features/network-map/NetworkLayers.tsx:40](../../../frontend/src/features/network-map/NetworkLayers.tsx#L40) | PickedAsset, PickedCable, Picked, Props |
| [frontend/src/features/network-map/NetworkMapPage.tsx:22](../../../frontend/src/features/network-map/NetworkMapPage.tsx#L22) | MapCtx, Picked, AssetRefTarget |
| [frontend/src/features/network-map/NetworkRegister.tsx:13](../../../frontend/src/features/network-map/NetworkRegister.tsx#L13) | Column, Kind |
| [frontend/src/features/network-map/queries.ts:21](../../../frontend/src/features/network-map/queries.ts#L21) | NetAssetPatch, NetCablePatch, NetworkSearchField |
| [frontend/src/features/network-map/StatusBar.tsx:13](../../../frontend/src/features/network-map/StatusBar.tsx#L13) | Props |
| [frontend/src/features/network-map/store.ts:19](../../../frontend/src/features/network-map/store.ts#L19) | NetworkBasemap, SelectionKind, Saved, NetworkMapState |
| [frontend/src/features/network-map/symbology.ts:24](../../../frontend/src/features/network-map/symbology.ts#L24) | LucideIcon, IconVariant, CableStyle |
| [frontend/src/features/network-map/ToolDropdown.tsx:1](../../../frontend/src/features/network-map/ToolDropdown.tsx#L1) | ReactNode, MouseEvent |
| [frontend/src/features/network-map/ToolRail.tsx:17](../../../frontend/src/features/network-map/ToolRail.tsx#L17) | Props |
| [frontend/src/features/network-map/TracePanel.tsx:25](../../../frontend/src/features/network-map/TracePanel.tsx#L25) | Props |
| [frontend/src/hooks/useCustomers.ts:6](../../../frontend/src/hooks/useCustomers.ts#L6) | CustomerListParams |
| [frontend/src/hooks/useLiquidGlass.ts:19](../../../frontend/src/hooks/useLiquidGlass.ts#L19) | RefObject, LiquidGlassConfig |
| [frontend/src/hooks/useMediaQuery.ts:29](../../../frontend/src/hooks/useMediaQuery.ts#L29) | ShellLayout |
| [frontend/src/layouts/HealthBar.tsx:15](../../../frontend/src/layouts/HealthBar.tsx#L15) | HealthSummary, HealthBarProps |
| [frontend/src/layouts/NavDrawer.tsx:16](../../../frontend/src/layouts/NavDrawer.tsx#L16) | NavTreeProps |
| [frontend/src/layouts/navigation.ts:17](../../../frontend/src/layouts/navigation.ts#L17) | LucideIcon, BadgeKey, NavPage, NavArea, NavSection, ActiveNav |
| [frontend/src/layouts/PageBoundary.tsx:12](../../../frontend/src/layouts/PageBoundary.tsx#L12) | ErrorInfo, ReactNode, State |
| [frontend/src/layouts/PrimarySidebar.tsx:12](../../../frontend/src/layouts/PrimarySidebar.tsx#L12) | ActiveNav, BadgeKey, NavArea, NavTreeProps |
| [frontend/src/layouts/SectionMenu.tsx:32](../../../frontend/src/layouts/SectionMenu.tsx#L32) | Props |
| [frontend/src/layouts/shellCommands.ts:14](../../../frontend/src/layouts/shellCommands.ts#L14) | ShellActions |
| [frontend/src/layouts/Topbar.tsx:9](../../../frontend/src/layouts/Topbar.tsx#L9) | GlassMenuEntry, ThemePreference, TopBarProps |
| [frontend/src/layouts/useShellData.ts:15](../../../frontend/src/layouts/useShellData.ts#L15) | HealthSummary |
| [frontend/src/lib/automationEngine.ts:19](../../../frontend/src/lib/automationEngine.ts#L19) | AutomationEventPayload, AutomationContext, AutomationResult |
| [frontend/src/lib/basemap.ts:43](../../../frontend/src/lib/basemap.ts#L43) | TileSource, Basemap |
| [frontend/src/lib/commentWorkflow.ts:33](../../../frontend/src/lib/commentWorkflow.ts#L33) | display, CommentTypeMeta |
| [frontend/src/lib/taskStateMachine.ts:69](../../../frontend/src/lib/taskStateMachine.ts#L69) | TransitionValidationResult, CanMoveParams |
| [frontend/src/pages/audit/AuditPage.tsx:8](../../../frontend/src/pages/audit/AuditPage.tsx#L8) | Column |
| [frontend/src/pages/boq/BoqDetailPage.tsx:19](../../../frontend/src/pages/boq/BoqDetailPage.tsx#L19) | Tab |
| [frontend/src/pages/boq/BoqListPage.tsx:12](../../../frontend/src/pages/boq/BoqListPage.tsx#L12) | Column |
| [frontend/src/pages/catalogue/CataloguePage.tsx:20](../../../frontend/src/pages/catalogue/CataloguePage.tsx#L20) | Column, Tab, DraftItem |
| [frontend/src/pages/customers/CustomerDetailPage.tsx:11](../../../frontend/src/pages/customers/CustomerDetailPage.tsx#L11) | ContextSchema |
| [frontend/src/pages/customers/CustomerFormBuilderPage.tsx:42](../../../frontend/src/pages/customers/CustomerFormBuilderPage.tsx#L42) | FieldFormState |
| [frontend/src/pages/customers/CustomersPage.tsx:14](../../../frontend/src/pages/customers/CustomersPage.tsx#L14) | BadgeTone, Column, StatusFilter, CustomerRow |
| [frontend/src/pages/dashboard/DashboardCharts.tsx:15](../../../frontend/src/pages/dashboard/DashboardCharts.tsx#L15) | ChartTheme, Period |
| [frontend/src/pages/dashboard/dashboardData.ts:38](../../../frontend/src/pages/dashboard/dashboardData.ts#L38) | SlaTone, Period, QueryLike, PanelState |
| [frontend/src/pages/dashboard/DashboardPage.tsx:16](../../../frontend/src/pages/dashboard/DashboardPage.tsx#L16) | Period |
| [frontend/src/pages/dashboard/IncidentsPanel.tsx:12](../../../frontend/src/pages/dashboard/IncidentsPanel.tsx#L12) | Column |
| [frontend/src/pages/dashboard/KpiRow.tsx:16](../../../frontend/src/pages/dashboard/KpiRow.tsx#L16) | Period, Delta, KpiCardProps |
| [frontend/src/pages/dashboard/MiniMap.tsx:18](../../../frontend/src/pages/dashboard/MiniMap.tsx#L18) | MiniMapProps |
| [frontend/src/pages/dashboard/OperationsPanels.tsx:13](../../../frontend/src/pages/dashboard/OperationsPanels.tsx#L13) | BadgeVariant, BoardTask, FeedItem |
| [frontend/src/pages/form-builder/FormBuilderNewPage.tsx:16](../../../frontend/src/pages/form-builder/FormBuilderNewPage.tsx#L16) | FieldDefinition, FieldTypeInfo, FormSchema, FormAssociation, SVG, in |
| [frontend/src/pages/form-builder/FormSubmissionsPage.tsx:13](../../../frontend/src/pages/form-builder/FormSubmissionsPage.tsx#L13) | FormSubmission |
| [frontend/src/pages/form-builder/SchemaMigrationsPage.tsx:18](../../../frontend/src/pages/form-builder/SchemaMigrationsPage.tsx#L18) | MigrationStatus, SchemaMigration, Column, BadgeTone |
| [frontend/src/pages/forms/FormBuilderPage.tsx:99](../../../frontend/src/pages/forms/FormBuilderPage.tsx#L99) | badge, FieldDraft |
| [frontend/src/pages/fttx-designer/FttxDesignerListPage.tsx:5](../../../frontend/src/pages/fttx-designer/FttxDesignerListPage.tsx#L5) | FttxDesignRun, FttxRunStatusValue, BadgeVariant, Column |
| [frontend/src/pages/fttx-designer/FttxDesignerWizardPage.tsx:29](../../../frontend/src/pages/fttx-designer/FttxDesignerWizardPage.tsx#L29) | FttxLayerKey, FttxDesignRun, FttxDesignRunLayer, StepId |
| [frontend/src/pages/infrastructure/InfraMapView.tsx:22](../../../frontend/src/pages/infrastructure/InfraMapView.tsx#L22) | RefObject, Basemap, LayerCounts, LayerKey, LayerState, IconCache, MapPalette, Selection, AssetKind, AssetState, MapAsset, TraceHop, KeyboardHandler, Subscriber |
| [frontend/src/pages/infrastructure/InfrastructureAuditPage.tsx:155](../../../frontend/src/pages/infrastructure/InfrastructureAuditPage.tsx#L155) | chip |
| [frontend/src/pages/infrastructure/InfrastructureDeletionPage.tsx:33](../../../frontend/src/pages/infrastructure/InfrastructureDeletionPage.tsx#L33) | AssetType, StepId, MatchDetail, DeletionSession, DeletionResult, selector |
| [frontend/src/pages/infrastructure/InfrastructurePage.tsx:14](../../../frontend/src/pages/infrastructure/InfrastructurePage.tsx#L14) | Column, ContextSchema, TabKey, or |
| [frontend/src/pages/infrastructure/InfrastructureUploadPage.tsx:6](../../../frontend/src/pages/infrastructure/InfrastructureUploadPage.tsx#L6) | needs, AssetType, StepId, ValidationSummary, CommitResult, selector |
| [frontend/src/pages/infrastructure/map/AssetList.tsx:8](../../../frontend/src/pages/infrastructure/map/AssetList.tsx#L8) | Column, AssetKind, MapAsset |
| [frontend/src/pages/infrastructure/map/layers.ts:8](../../../frontend/src/pages/infrastructure/map/layers.ts#L8) | LayerKey, LayerState, LayerCounts |
| [frontend/src/pages/infrastructure/map/mapIcons.ts:13](../../../frontend/src/pages/infrastructure/map/mapIcons.ts#L13) | MapPalette, IconCache |
| [frontend/src/pages/infrastructure/map/MapInspector.tsx:17](../../../frontend/src/pages/infrastructure/map/MapInspector.tsx#L17) | MapAsset, TraceHop, Selection, InspectorProps |
| [frontend/src/pages/infrastructure/map/mapModel.ts:13](../../../frontend/src/pages/infrastructure/map/mapModel.ts#L13) | AssetKind, AssetState, MapAsset, TraceHop, RouteState |
| [frontend/src/pages/infrastructure/map/MapSearch.tsx:9](../../../frontend/src/pages/infrastructure/map/MapSearch.tsx#L9) | KeyboardEvent, MapAsset |
| [frontend/src/pages/onboarding/FirstRunWizard.tsx:18](../../../frontend/src/pages/onboarding/FirstRunWizard.tsx#L18) | StepId |
| [frontend/src/pages/onboarding/OnboardingPage.tsx:10](../../../frontend/src/pages/onboarding/OnboardingPage.tsx#L10) | Column |
| [frontend/src/pages/org/components/EdgeConfigPanel.tsx:9](../../../frontend/src/pages/org/components/EdgeConfigPanel.tsx#L9) | EdgeConfigPanelProps |
| [frontend/src/pages/org/components/WorkflowCanvas.tsx:12](../../../frontend/src/pages/org/components/WorkflowCanvas.tsx#L12) | WorkflowCanvasProps |
| [frontend/src/pages/org/components/WorkflowStageNode.tsx:7](../../../frontend/src/pages/org/components/WorkflowStageNode.tsx#L7) | WorkflowStageNodeProps |
| [frontend/src/pages/outage/OutageDetailPage.tsx:23](../../../frontend/src/pages/outage/OutageDetailPage.tsx#L23) | TimelineEvent, OutageDetail, Tab |
| [frontend/src/pages/outage/OutagePage.tsx:22](../../../frontend/src/pages/outage/OutagePage.tsx#L22) | Column, View, SeverityFilter |
| [frontend/src/pages/projects/ProjectDetailPage.tsx:30](../../../frontend/src/pages/projects/ProjectDetailPage.tsx#L30) | labels |
| [frontend/src/pages/projects/ProjectPipelinePage.tsx:19](../../../frontend/src/pages/projects/ProjectPipelinePage.tsx#L19) | ContextSchema |
| [frontend/src/pages/reports/ReportsPage.tsx:11](../../../frontend/src/pages/reports/ReportsPage.tsx#L11) | TabKey |
| [frontend/src/pages/settings/SettingsPage.tsx:27](../../../frontend/src/pages/settings/SettingsPage.tsx#L27) | SettingsTab |
| [frontend/src/pages/staff/StaffListPage.tsx:13](../../../frontend/src/pages/staff/StaffListPage.tsx#L13) | Column |
| [frontend/src/pages/tasks/components/AdminDeleteModal.tsx:14](../../../frontend/src/pages/tasks/components/AdminDeleteModal.tsx#L14) | AdminDeleteModalProps |
| [frontend/src/pages/tasks/components/BlockReasonModal.tsx:12](../../../frontend/src/pages/tasks/components/BlockReasonModal.tsx#L12) | BlockReasonModalProps |
| [frontend/src/pages/tasks/components/CalendarView.tsx:51](../../../frontend/src/pages/tasks/components/CalendarView.tsx#L51) | Props |
| [frontend/src/pages/tasks/components/EscalateModal.tsx:13](../../../frontend/src/pages/tasks/components/EscalateModal.tsx#L13) | EscalateModalProps |
| [frontend/src/pages/tasks/components/ForwardDeptModal.tsx:16](../../../frontend/src/pages/tasks/components/ForwardDeptModal.tsx#L16) | ForwardDeptModalProps |
| [frontend/src/pages/tasks/components/ForwardModal.tsx:10](../../../frontend/src/pages/tasks/components/ForwardModal.tsx#L10) | DeptStaffMember, ForwardModalProps |
| [frontend/src/pages/tasks/components/GanttView.tsx:72](../../../frontend/src/pages/tasks/components/GanttView.tsx#L72) | Props |
| [frontend/src/pages/tasks/components/KanbanBoard.tsx:6](../../../frontend/src/pages/tasks/components/KanbanBoard.tsx#L6) | ColumnDef, Props |
| [frontend/src/pages/tasks/components/KanbanColumn.tsx:8](../../../frontend/src/pages/tasks/components/KanbanColumn.tsx#L8) | ColumnDef, Props |
| [frontend/src/pages/tasks/components/ListView.tsx:22](../../../frontend/src/pages/tasks/components/ListView.tsx#L22) | SortKey, Props |
| [frontend/src/pages/tasks/components/MarkDoneModal.tsx:10](../../../frontend/src/pages/tasks/components/MarkDoneModal.tsx#L10) | MarkDoneModalProps |
| [frontend/src/pages/tasks/components/NewTaskModal.tsx:13](../../../frontend/src/pages/tasks/components/NewTaskModal.tsx#L13) | DeptStaffMember, ArchiveSearchResult, Props, Step |
| [frontend/src/pages/tasks/components/PushBackModal.tsx:10](../../../frontend/src/pages/tasks/components/PushBackModal.tsx#L10) | DeptStaffMember, PushBackModalProps |
| [frontend/src/pages/tasks/components/QuickTaskPanel.tsx:28](../../../frontend/src/pages/tasks/components/QuickTaskPanel.tsx#L28) | Props |
| [frontend/src/pages/tasks/components/ReturnDeptModal.tsx:16](../../../frontend/src/pages/tasks/components/ReturnDeptModal.tsx#L16) | ReturnDeptModalProps |
| [frontend/src/pages/tasks/components/StatusKanbanBoard.tsx:7](../../../frontend/src/pages/tasks/components/StatusKanbanBoard.tsx#L7) | ColumnDef, Props |
| [frontend/src/pages/tasks/components/TaskCard.tsx:29](../../../frontend/src/pages/tasks/components/TaskCard.tsx#L29) | Props |
| [frontend/src/pages/tasks/components/TaskDetailModal.tsx:46](../../../frontend/src/pages/tasks/components/TaskDetailModal.tsx#L46) | BadgeTone, Tab, Props |
| [frontend/src/pages/tasks/components/TaskFilters.tsx:39](../../../frontend/src/pages/tasks/components/TaskFilters.tsx#L39) | Props |
| [frontend/src/pages/tasks/DeletedTasksPage.tsx:33](../../../frontend/src/pages/tasks/DeletedTasksPage.tsx#L33) | PurgeConfirmState |
| [frontend/src/pages/tasks/DeptInboxPage.tsx:52](../../../frontend/src/pages/tasks/DeptInboxPage.tsx#L52) | AssignModalState |
| [frontend/src/pages/tasks/TasksPage.tsx:27](../../../frontend/src/pages/tasks/TasksPage.tsx#L27) | ViewMode |
| [frontend/src/store/auth.store.ts:10](../../../frontend/src/store/auth.store.ts#L10) | AuthState |
| [frontend/src/store/notification.store.ts:10](../../../frontend/src/store/notification.store.ts#L10) | NotificationState |
| [frontend/src/store/shell.store.ts:11](../../../frontend/src/store/shell.store.ts#L11) | SidebarPref, ShellState |
| [frontend/src/store/task.store.ts:9](../../../frontend/src/store/task.store.ts#L9) | TaskFilters, TaskState |
| [frontend/src/store/theme.store.ts:11](../../../frontend/src/store/theme.store.ts#L11) | ThemePreference, ResolvedTheme, ThemeState |
| [frontend/src/store/ui.store.ts:8](../../../frontend/src/store/ui.store.ts#L8) | SidebarKey, ModalId, Toast, UIState |
| [frontend/src/test/jest-dom-vitest.d.ts:2](../../../frontend/src/test/jest-dom-vitest.d.ts#L2) | parameters, parameter, interface |
| [frontend/src/types/workflow.types.ts:6](../../../frontend/src/types/workflow.types.ts#L6) | DeptWorkflow, WorkflowEdge, WorkflowGraph, WorkflowValidationResult, CreateWorkflowPayload, AddEdgePayload, UpdateEdgePayload |
| [frontend/src/utils/index.ts:136](../../../frontend/src/utils/index.ts#L136) | ColorToken |

## Frontend route catalogue

| Path | Source |
|---|---|
| /login | [frontend/src/App.tsx:163](../../../frontend/src/App.tsx#L163) |
| /activate | [frontend/src/App.tsx:164](../../../frontend/src/App.tsx#L164) |
| /register | [frontend/src/App.tsx:167](../../../frontend/src/App.tsx#L167) |
| /setup | [frontend/src/App.tsx:171](../../../frontend/src/App.tsx#L171) |
| dashboard | [frontend/src/App.tsx:176](../../../frontend/src/App.tsx#L176) |
| tasks | [frontend/src/App.tsx:177](../../../frontend/src/App.tsx#L177) |
| tasks/inbox | [frontend/src/App.tsx:178](../../../frontend/src/App.tsx#L178) |
| tasks/deleted | [frontend/src/App.tsx:179](../../../frontend/src/App.tsx#L179) |
| tasks/analytics | [frontend/src/App.tsx:180](../../../frontend/src/App.tsx#L180) |
| projects | [frontend/src/App.tsx:181](../../../frontend/src/App.tsx#L181) |
| projects/:id | [frontend/src/App.tsx:182](../../../frontend/src/App.tsx#L182) |
| projects/:id/pipeline | [frontend/src/App.tsx:183](../../../frontend/src/App.tsx#L183) |
| outage | [frontend/src/App.tsx:184](../../../frontend/src/App.tsx#L184) |
| outage/:id | [frontend/src/App.tsx:185](../../../frontend/src/App.tsx#L185) |
| staff | [frontend/src/App.tsx:186](../../../frontend/src/App.tsx#L186) |
| staff/new | [frontend/src/App.tsx:187](../../../frontend/src/App.tsx#L187) |
| staff/:id | [frontend/src/App.tsx:188](../../../frontend/src/App.tsx#L188) |
| onboarding | [frontend/src/App.tsx:189](../../../frontend/src/App.tsx#L189) |
| roles | [frontend/src/App.tsx:190](../../../frontend/src/App.tsx#L190) |
| notifications | [frontend/src/App.tsx:191](../../../frontend/src/App.tsx#L191) |
| reports | [frontend/src/App.tsx:192](../../../frontend/src/App.tsx#L192) |
| audit | [frontend/src/App.tsx:193](../../../frontend/src/App.tsx#L193) |
| org/workflows | [frontend/src/App.tsx:194](../../../frontend/src/App.tsx#L194) |
| infrastructure | [frontend/src/App.tsx:195](../../../frontend/src/App.tsx#L195) |
| catalogue | [frontend/src/App.tsx:196](../../../frontend/src/App.tsx#L196) |
| boqs | [frontend/src/App.tsx:197](../../../frontend/src/App.tsx#L197) |
| boqs/:requestId | [frontend/src/App.tsx:198](../../../frontend/src/App.tsx#L198) |
| infrastructure/upload | [frontend/src/App.tsx:199](../../../frontend/src/App.tsx#L199) |
| infrastructure/deletion | [frontend/src/App.tsx:200](../../../frontend/src/App.tsx#L200) |
| infrastructure/settings | [frontend/src/App.tsx:201](../../../frontend/src/App.tsx#L201) |
| infrastructure/audit | [frontend/src/App.tsx:202](../../../frontend/src/App.tsx#L202) |
| fttx-designer | [frontend/src/App.tsx:203](../../../frontend/src/App.tsx#L203) |
| fttx-designer/:runId | [frontend/src/App.tsx:204](../../../frontend/src/App.tsx#L204) |
| network | [frontend/src/App.tsx:205](../../../frontend/src/App.tsx#L205) |
| settings | [frontend/src/App.tsx:206](../../../frontend/src/App.tsx#L206) |
| settings/forms/:context | [frontend/src/App.tsx:207](../../../frontend/src/App.tsx#L207) |
| activity | [frontend/src/App.tsx:208](../../../frontend/src/App.tsx#L208) |
| shifts | [frontend/src/App.tsx:209](../../../frontend/src/App.tsx#L209) |
| customers | [frontend/src/App.tsx:210](../../../frontend/src/App.tsx#L210) |
| customers/forms | [frontend/src/App.tsx:211](../../../frontend/src/App.tsx#L211) |
| customers/:id | [frontend/src/App.tsx:212](../../../frontend/src/App.tsx#L212) |
| form-builder | [frontend/src/App.tsx:213](../../../frontend/src/App.tsx#L213) |
| form-builder/:schemaId | [frontend/src/App.tsx:214](../../../frontend/src/App.tsx#L214) |
| form-builder/:schemaId/preview | [frontend/src/App.tsx:215](../../../frontend/src/App.tsx#L215) |
| form-builder/:schemaId/submissions | [frontend/src/App.tsx:216](../../../frontend/src/App.tsx#L216) |
| form-builder/:schemaId/migrations | [frontend/src/App.tsx:217](../../../frontend/src/App.tsx#L217) |
| * | [frontend/src/App.tsx:221](../../../frontend/src/App.tsx#L221) |

## Extraction limits

The JSON includes source line numbers, field types/defaults, control evidence and endpoint signatures. Regular expressions do not parse JSX semantics. Pydantic inheritance matched by class name can be ambiguous across modules. ORM inventory excludes unmodelled tables, SQL-created association tables, runtime tenant tables and migration-only tables. Dynamic schema names, publication status, field counts and associations require a separate read-only database inventory. No credentials, form submissions or customer/staff record values were queried.

Python parse errors: 0.

## Dataclasses and configuration records

These include engine/configuration and internal data contracts; they are not all forms.

| Class | Source | Fields |
|---|---|---|
| ExportLease | [backend/app/core/export_security.py:98](../../../backend/app/core/export_security.py#L98) | redis, user_key, global_key, member |
| Mapping | [backend/app/modules/catalogue/rules.py:31](../../../backend/app/modules/catalogue/rules.py#L31) | id, feature_kind, feature_type, product_id, fiber_count, attribute_match, priority, order |
| LengthClass | [backend/app/modules/catalogue/rules.py:64](../../../backend/app/modules/catalogue/rules.py#L64) | id, cable_category, product_id, max_length_m, fiber_count, min_spare_m |
| Classified | [backend/app/modules/catalogue/rules.py:74](../../../backend/app/modules/catalogue/rules.py#L74) | length_class, bulk, reason |
| TemplateItem | [backend/app/modules/catalogue/rules.py:98](../../../backend/app/modules/catalogue/rules.py#L98) | product_id, quantity |
| AssetRow | [backend/app/modules/design/adapters.py:45](../../../backend/app/modules/design/adapters.py#L45) | key, lng, lat, name, capacity, used_capacity, attributes, parent |
| CableRow | [backend/app/modules/design/adapters.py:65](../../../backend/app/modules/design/adapters.py#L65) | asset_code, cable_category, coordinates, route_method, fiber_count, source, dest, name, attributes |
| ReuseRow | [backend/app/modules/design/adapters.py:78](../../../backend/app/modules/design/adapters.py#L78) | live_asset_code, engine_code, lng, lat, distance_m, attributes |
| Adapted | [backend/app/modules/design/adapters.py:89](../../../backend/app/modules/design/adapters.py#L89) | assets, reuses, cables, links, warnings |
| Allowances | [backend/app/modules/design/boq_lines.py:74](../../../backend/app/modules/design/boq_lines.py#L74) | slack_per_end_m, drop_service_loop_m, aerial_sag_pct |
| Source | [backend/app/modules/design/boq_lines.py:132](../../../backend/app/modules/design/boq_lines.py#L132) | kind, feature_id, lineage_id, quantity |
| Line | [backend/app/modules/design/boq_lines.py:140](../../../backend/app/modules/design/boq_lines.py#L140) | key, group, item, code, unit, purchase, rule, origin, quantity, pieces, fiber_count, sources |
| Rows | [backend/app/modules/design/boq_lines.py:313](../../../backend/app/modules/design/boq_lines.py#L313) | assets, cables, refs, allowances, end_types |
| Numbered | [backend/app/modules/design/boq_numbering.py:33](../../../backend/app/modules/design/boq_numbering.py#L33) | role, seq, number, parent |
| Event | [backend/app/modules/design/boq_numbering.py:48](../../../backend/app/modules/design/boq_numbering.py#L48) | id, submitted_at, approved_at |
| Product | [backend/app/modules/design/boq_pricing.py:47](../../../backend/app/modules/design/boq_pricing.py#L47) | id, code, name, unit, rate, rate_date, active |
| Template | [backend/app/modules/design/boq_pricing.py:58](../../../backend/app/modules/design/boq_pricing.py#L58) | id, name, feature_kind, feature_type, active, items |
| Adjustment | [backend/app/modules/design/boq_pricing.py:68](../../../backend/app/modules/design/boq_pricing.py#L68) | id, kind, product_id, template_id, quantity, reason |
| Catalogue | [backend/app/modules/design/boq_pricing.py:78](../../../backend/app/modules/design/boq_pricing.py#L78) | products, mappings, classes, templates |
| PricedLine | [backend/app/modules/design/boq_pricing.py:86](../../../backend/app/modules/design/boq_pricing.py#L86) | key, origin, product, rule, quantity, template, note, sources |
| Priced | [backend/app/modules/design/boq_pricing.py:120](../../../backend/app/modules/design/boq_pricing.py#L120) | lines, warnings |
| EngineContext | [backend/app/modules/design/engine_bridge.py:56](../../../backend/app/modules/design/engine_bridge.py#L56) | layers, crs, config, _fwd, _back, _road_index, _router |
| Hydrated | [backend/app/modules/design/hydrator.py:43](../../../backend/app/modules/design/hydrator.py#L43) | fdts, fats, closures, homepasses, b2b_cables, b2c_cables, closure_cables, pickup_cables, names |
| ParsedInputs | [backend/app/modules/design/inputs.py:56](../../../backend/app/modules/design/inputs.py#L56) | features, errors, warnings, file_hash |
| FieldChange | [backend/app/modules/form_builder/schema_migration_service.py:82](../../../backend/app/modules/form_builder/schema_migration_service.py#L82) | action, field, old_value, new_value |
| MigrationPlan | [backend/app/modules/form_builder/schema_migration_service.py:91](../../../backend/app/modules/form_builder/schema_migration_service.py#L91) | id, schema_id, tenant_id, name, change_type, table_name, field_changes, forward_sql, rollback_sql, estimated_duration, affected_rows, reversible, operations, warnings, is_destructive |
| MigrationResult | [backend/app/modules/form_builder/schema_migration_service.py:111](../../../backend/app/modules/form_builder/schema_migration_service.py#L111) | success, migration_id, table_name, columns_added, execution_duration_ms, applied_at, error |
| RollbackResult | [backend/app/modules/form_builder/schema_migration_service.py:123](../../../backend/app/modules/form_builder/schema_migration_service.py#L123) | success, migration_id, rolled_back_at, error |
| ValidationResult | [backend/app/modules/form_builder/schema_migration_service.py:132](../../../backend/app/modules/form_builder/schema_migration_service.py#L132) | valid, errors, warnings |
| _FailureSnapshot | [backend/app/modules/form_builder/schema_migration_service.py:140](../../../backend/app/modules/form_builder/schema_migration_service.py#L140) | id, tenant_id, schema_id, migration_name, plan_hash, change_type, field_changes, table_name, forward_sql, rollback_sql, is_destructive, applied_by, created_by |
| ValidationContext | [backend/app/modules/form_builder/validation_engine.py:33](../../../backend/app/modules/form_builder/validation_engine.py#L33) | tenant_id, submitting_user_role, current_pipeline_stage_order, is_draft |
| FieldError | [backend/app/modules/form_builder/validation_engine.py:41](../../../backend/app/modules/form_builder/validation_engine.py#L41) | field_key, field_label, error_code, message |
| FieldWarning | [backend/app/modules/form_builder/validation_engine.py:49](../../../backend/app/modules/form_builder/validation_engine.py#L49) | field_key, field_label, message |
| ValidationResult | [backend/app/modules/form_builder/validation_engine.py:56](../../../backend/app/modules/form_builder/validation_engine.py#L56) | is_valid, errors, warnings, coerced_data, missing_required_fields |
| CapacityProfile | [backend/app/modules/fttx_designer/engine/config.py:361](../../../backend/app/modules/fttx_designer/engine/config.py#L361) | pon_count, wings, max_fat_per_wing, max_fat_per_fdt, max_fdt_capacity, cores_per_fdt, min_fat_per_fdt |
| FTTXConfig | [backend/app/modules/fttx_designer/engine/config.py:517](../../../backend/app/modules/fttx_designer/engine/config.py#L517) | max_box_to_box_distance, max_box_to_customer_distance, drop_length_tolerance, snap_offset_distance, max_device_road_anchor_distance, fat_offset_radius, splitter_pattern, homepass_field_name, project_code, region, state, country, project_name, project_abbreviation, enable_closure_generation, fast_mode, coverage_pct, growth_reserve_pct, cascade_architecture, pon_architecture, deployment_type, b2b_routing_mode, allow_documented_b2b_exceptions, ug_infrastructure_type, ug_spacing_m, ug_routing_mode, ug_duct_type, ug_duct_diameter_mm, ug_duct_ways, ug_installation_method, ug_spare_capacity_pct, ug_existing_handholes_layer, ug_existing_manholes_layer, marker_interval_m, allow_proposed_poles, pole_max_spacing_m, pole_proposal_search_radius_m, dr_channel_layer, dr_spacing_m, dr_duct_type, dr_duct_diameter_mm, dr_duct_ways, hy_boundary_layer, hy_aerial_field, hy_aerial_value, occupancy_gpkg_path, occupancy_enabled, optical_enabled, olt_launch_power_dbm, optical_budget_class, optical_splitter_library, optical_fiber_atten_db_per_km, optical_splice_loss_db, optical_connector_loss_db, optical_engineering_margin_db, optical_margin_pass_db, optical_margin_marginal_db, optical_trace_table_enabled |
| RoadSegment | [backend/app/modules/fttx_designer/engine/domain.py:23](../../../backend/app/modules/fttx_designer/engine/domain.py#L23) | id, geometry, fid, length, homepasses, total_customers, fat_count, fats, road_class, is_dead_end, dead_end_junction_pt, corridor_id, dual_cw_partner, routing_weight, snapped_start, snapped_end |
| Homepass | [backend/app/modules/fttx_designer/engine/domain.py:61](../../../backend/app/modules/fttx_designer/engine/domain.py#L61) | fid, geometry, customer_count, road_id, distance_to_road, fat_id, borrowed_from_road |
| FAT | [backend/app/modules/fttx_designer/engine/domain.py:77](../../../backend/app/modules/fttx_designer/engine/domain.py#L77) | name, geometry, road_id, total_customers, cascade_order, from_device, to_device, wing, wing_id, parent_fdt, fdt_serial, fat_sequence, fat_full_code, splitter_type, customers, customer_allocations, snapped_geometry, offset_geometry, fdt_port, physical_fdt, logical_fdt, allocation_type, network_dist_to_fdt, is_global_final_fat_exception, is_relay, structure_name, support_geometry |
| DomeClosure | [backend/app/modules/fttx_designer/engine/domain.py:128](../../../backend/app/modules/fttx_designer/engine/domain.py#L128) | name, geometry, fdts, total_fdt, feed_capacity, snapped_geometry, pickup_geometry, pickup_name, zone_geometry |
| CableSegment | [backend/app/modules/fttx_designer/engine/domain.py:150](../../../backend/app/modules/fttx_designer/engine/domain.py#L150) | name, start_device, end_device, geometry, length, fdt_id, core_info, tap_points |
| FDT | [backend/app/modules/fttx_designer/engine/domain.py:163](../../../backend/app/modules/fttx_designer/engine/domain.py#L163) | name, geometry, total_customers, total_fat, wing_a_count, wing_b_count, fdt_code, fdt_serial, fats, zone_geometry, snapped_geometry, primary_road_id, wing_c_count, wing_d_count, is_global_final_fdt_exception, structure_name, support_geometry |
| SupportStructure | [backend/app/modules/fttx_designer/engine/domain.py:196](../../../backend/app/modules/fttx_designer/engine/domain.py#L196) | id, structure_type, geometry, status, capacity, host_device, route_id, chainage, offset, remarks, name, raw_name |
| PoleStructure | [backend/app/modules/fttx_designer/engine/domain.py:228](../../../backend/app/modules/fttx_designer/engine/domain.py#L228) | structure_type |
| HandholeStructure | [backend/app/modules/fttx_designer/engine/domain.py:234](../../../backend/app/modules/fttx_designer/engine/domain.py#L234) | structure_type, hh_id |
| ManholeStructure | [backend/app/modules/fttx_designer/engine/domain.py:241](../../../backend/app/modules/fttx_designer/engine/domain.py#L241) | structure_type, mh_id |
| ChamberStructure | [backend/app/modules/fttx_designer/engine/domain.py:248](../../../backend/app/modules/fttx_designer/engine/domain.py#L248) | structure_type |
| DrainageSplitterStructure | [backend/app/modules/fttx_designer/engine/domain.py:254](../../../backend/app/modules/fttx_designer/engine/domain.py#L254) | structure_type |
| DuctRoute | [backend/app/modules/fttx_designer/engine/domain.py:260](../../../backend/app/modules/fttx_designer/engine/domain.py#L260) | start_structure, end_structure, geometry, length, duct_type, duct_diameter, duct_ways, installation_method, spare_pct, occupied, status, route_id |
| OpticalStep | [backend/app/modules/fttx_designer/engine/optical.py:66](../../../backend/app/modules/fttx_designer/engine/optical.py#L66) | step_no, from_node, to_node, component_type, output_role, input_power_dbm, loss_db, output_power_dbm, fiber_length_m |
| OpticalPath | [backend/app/modules/fttx_designer/engine/optical.py:80](../../../backend/app/modules/fttx_designer/engine/optical.py#L80) | customer_id, homepass_fid, pon_id, fdt_id, fat_id, branch_id, fat_stage, wavelength, steps, splitter_loss_db, fiber_loss_db, splice_loss_db, connector_loss_db, misc_loss_db, splice_count, connector_count, fiber_length_m, distance_source, fdt_output_dbm, fat_input_dbm, fat_local_output_dbm, olt_launch_power_dbm, expected_power_dbm, optical_budget_db, optical_budget_class, physical_loss_db, engineering_margin_db, total_design_loss_db, available_margin_db, status, warnings |
| FatOpticalNode | [backend/app/modules/fttx_designer/engine/optical.py:126](../../../backend/app/modules/fttx_designer/engine/optical.py#L126) | fat_id, fdt_id, branch_id, fat_stage, wavelength, splitter_type, connected_to, input_power_dbm, local_output_power_dbm, cascade_output_power_dbm, local_loss_db, cascade_loss_db, fiber_length_m, fiber_loss_db, status |
| FdtOpticalNode | [backend/app/modules/fttx_designer/engine/optical.py:148](../../../backend/app/modules/fttx_designer/engine/optical.py#L148) | fdt_id, branch_id, wavelength, connected_to, input_power_dbm, output_power_dbm, loss_db |
| OpticalDesignResult | [backend/app/modules/fttx_designer/engine/optical.py:161](../../../backend/app/modules/fttx_designer/engine/optical.py#L161) | paths, fat_nodes, fdt_nodes |
| PipelineResult | [backend/app/modules/fttx_designer/engine/pipeline.py:253](../../../backend/app/modules/fttx_designer/engine/pipeline.py#L253) | config, roads, topo, homepasses, fats, fdts, structures, closures, b2b_cables, b2c_cables, closure_cables, pickup_cables, optical_result, optical_loss_summary, project_identity, output_layers, logger |
| RepairContext | [backend/app/modules/fttx_designer/engine/repair/repair_context.py:43](../../../backend/app/modules/fttx_designer/engine/repair/repair_context.py#L43) | max_evaluations, deadline_s, checkpoint, clock, checkpoint_interval_s, stage, evaluations, stop_reason, attempted, committed, blocked, blocked_fdts |
| AssetType | [backend/app/modules/network/asset_types.py:35](../../../backend/app/modules/network/asset_types.py#L35) | code, label, tier, min_zoom, code_prefix, capacity_label |
| CableCategory | [backend/app/modules/network/asset_types.py:77](../../../backend/app/modules/network/asset_types.py#L77) | code, label, min_zoom, code_prefix |
| FieldSpec | [backend/app/modules/network/attributes.py:29](../../../backend/app/modules/network/attributes.py#L29) | key, label, kind, unit, options, min, help |
| BackfillResult | [backend/app/modules/network/backfill.py:195](../../../backend/app/modules/network/backfill.py#L195) | mirrored, skipped |
| UploadType | [backend/app/modules/network/upload.py:54](../../../backend/app/modules/network/upload.py#L54) | key, label, description, kind, asset_type |
| EdgeData | [backend/app/modules/organisation/workflow_validator.py:14](../../../backend/app/modules/organisation/workflow_validator.py#L14) | from_dept_id, to_dept_id, edge_order, parallel_group_id, gate_requires_group, id |
| WorkflowValidationResult | [backend/app/modules/organisation/workflow_validator.py:24](../../../backend/app/modules/organisation/workflow_validator.py#L24) | is_valid, errors |
| MetricDef | [backend/app/modules/reports/trends.py:46](../../../backend/app/modules/reports/trends.py#L46) | unit, kind, fill_zero, table, ts_expr, value_expr, where, breakdown |
| ProvisionedTenant | [backend/app/modules/tenants/provisioning.py:31](../../../backend/app/modules/tenants/provisioning.py#L31) | tenant, admin |
