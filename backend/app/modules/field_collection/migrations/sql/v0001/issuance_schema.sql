-- IF-4B.5 candidate: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.work_issuances (
    tenant_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    work_item_id uuid NOT NULL,
    request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    issued_by uuid NOT NULL REFERENCES public.users(id),
    issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,idempotency_key),
    UNIQUE (tenant_id,work_item_id),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.intake_bindings (tenant_id,work_item_id)
);
CREATE INDEX if_work_issuance_actor ON fc_inbox.work_issuances (issued_by);
CREATE INDEX if_publication_version_lookup ON fc_inbox.publications (tenant_id,connection_id,schema_version_id);
ALTER TABLE fc_inbox.work_issuances ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.work_issuances FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.work_issuances
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
