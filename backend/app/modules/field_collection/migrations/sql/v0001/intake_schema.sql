-- IF-4B.4 candidate: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.publication_artifacts (
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL,
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    artifact_xml bytea NOT NULL CHECK (octet_length(artifact_xml) <= 2097152),
    artifact_manifest bytea NOT NULL CHECK (octet_length(artifact_manifest) <= 1048576),
    PRIMARY KEY (tenant_id,connection_id,project_id,form_id,form_version),
    FOREIGN KEY (tenant_id,connection_id,project_id,form_id,form_version)
        REFERENCES fc_inbox.publications (tenant_id,connection_id,project_id,form_id,form_version)
);
CREATE TABLE fc_inbox.intake_bindings (
    tenant_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    reference_field text NOT NULL,
    created_by uuid NOT NULL REFERENCES public.users(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,work_item_id),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.work_items (tenant_id,id)
);
CREATE INDEX if_intake_binding_actor ON fc_inbox.intake_bindings (created_by);
CREATE TABLE fc_inbox.work_receipts (
    tenant_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    captured_by uuid NOT NULL REFERENCES public.users(id),
    captured_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,receipt_id),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.intake_bindings (tenant_id,work_item_id),
    FOREIGN KEY (tenant_id,receipt_id) REFERENCES fc_inbox.receipts (tenant_id,id)
);
CREATE INDEX if_work_receipt_list ON fc_inbox.work_receipts (tenant_id,work_item_id,receipt_id);
CREATE INDEX if_work_receipt_actor ON fc_inbox.work_receipts (captured_by);
ALTER TABLE fc_inbox.publication_artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.publication_artifacts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.publication_artifacts
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.intake_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.intake_bindings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.intake_bindings
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.work_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.work_receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.work_receipts
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
