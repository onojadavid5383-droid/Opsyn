-- Staged IF-4B integration contract: disposable lifecycle test DB ONLY.
-- Requires existing lifecycle migrations and inbox_schema.sql. Not an app migration.
ALTER TABLE public.field_submissions ADD CONSTRAINT if_field_submissions_tenant_id UNIQUE (tenant_id,id);
ALTER TABLE public.form_schema_versions ADD CONSTRAINT if_form_versions_tenant_id UNIQUE (tenant_id,id);

CREATE TABLE fc_inbox.work_items (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.tenants(id),
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL,
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    schema_version_id uuid NOT NULL,
    design_id uuid NOT NULL,
    deployment_id uuid NOT NULL,
    target_id uuid NOT NULL,
    assigned_user_id uuid NOT NULL REFERENCES public.users(id),
    reviewer_user_id uuid NOT NULL REFERENCES public.users(id),
    central_origin text NOT NULL,
    central_actor_id bigint NOT NULL CHECK (central_actor_id > 0),
    position_field text NOT NULL,
    code_field text NOT NULL,
    max_accuracy_m double precision NOT NULL CHECK (max_accuracy_m > 0 AND max_accuracy_m < 'Infinity'::float8),
    snapshot_sha256 text NOT NULL,
    base_updated_at timestamptz NOT NULL,
    active boolean NOT NULL DEFAULT true,
    CHECK (assigned_user_id <> reviewer_user_id),
    UNIQUE (tenant_id,id),
    FOREIGN KEY (tenant_id,connection_id,project_id,form_id,form_version)
        REFERENCES fc_inbox.publications (tenant_id,connection_id,project_id,form_id,form_version),
    FOREIGN KEY (tenant_id,schema_version_id) REFERENCES public.form_schema_versions (tenant_id,id),
    FOREIGN KEY (tenant_id,design_id) REFERENCES public.designs (tenant_id,id),
    FOREIGN KEY (tenant_id,deployment_id) REFERENCES public.deployments (tenant_id,id),
    FOREIGN KEY (tenant_id,target_id) REFERENCES public.net_assets (tenant_id,id)
);

CREATE TABLE fc_inbox.dispatches (
    tenant_id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    forwarded_by uuid NOT NULL REFERENCES public.users(id),
    forwarded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,receipt_id),
    UNIQUE (tenant_id,submission_id),
    FOREIGN KEY (tenant_id,receipt_id) REFERENCES fc_inbox.receipts (tenant_id,id),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.work_items (tenant_id,id),
    FOREIGN KEY (tenant_id,submission_id) REFERENCES public.field_submissions (tenant_id,id)
);
CREATE INDEX if_dispatch_work ON fc_inbox.dispatches (tenant_id,work_item_id);
ALTER TABLE fc_inbox.work_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.work_items FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.work_items
    USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.dispatches ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.dispatches FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.dispatches
    USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
