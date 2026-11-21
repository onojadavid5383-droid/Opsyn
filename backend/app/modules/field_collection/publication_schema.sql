-- IF-4B.6 candidate: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.publication_jobs (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL,
    schema_version_id uuid NOT NULL,
    policy_id text NOT NULL,
    policy_sha256 text NOT NULL CHECK (policy_sha256 ~ '^[0-9a-f]{64}$'),
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    snapshot_sha256 text NOT NULL CHECK (snapshot_sha256 ~ '^[0-9a-f]{64}$'),
    xml_sha256 text NOT NULL CHECK (xml_sha256 ~ '^[0-9a-f]{64}$'),
    artifact_xml bytea NOT NULL CHECK (octet_length(artifact_xml) <= 2097152),
    artifact_manifest bytea NOT NULL CHECK (octet_length(artifact_manifest) <= 1048576),
    validator_sha256 text NOT NULL CHECK (validator_sha256 ~ '^[0-9a-f]{64}$'),
    validator_exit_code integer NOT NULL CHECK (validator_exit_code=0),
    prepared_by uuid NOT NULL REFERENCES public.users(id),
    prepared_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,idempotency_key),
    UNIQUE (tenant_id,connection_id,schema_version_id),
    FOREIGN KEY (tenant_id,connection_id,project_id) REFERENCES fc_inbox.connections (tenant_id,id,project_id),
    FOREIGN KEY (tenant_id,schema_version_id) REFERENCES public.form_schema_versions (tenant_id,id)
);
CREATE INDEX if_publication_job_actor ON fc_inbox.publication_jobs (prepared_by);
CREATE INDEX if_publication_job_version ON fc_inbox.publication_jobs (tenant_id,schema_version_id);
CREATE TABLE fc_inbox.publication_confirmations (
    tenant_id uuid NOT NULL,
    job_id uuid NOT NULL,
    confirmed_by uuid NOT NULL REFERENCES public.users(id),
    confirmed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    source_reused boolean NOT NULL,
    PRIMARY KEY (tenant_id,job_id),
    FOREIGN KEY (tenant_id,job_id) REFERENCES fc_inbox.publication_jobs (tenant_id,id)
);
CREATE INDEX if_publication_confirmation_actor ON fc_inbox.publication_confirmations (confirmed_by);
ALTER TABLE fc_inbox.publication_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.publication_jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.publication_jobs
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.publication_confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.publication_confirmations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.publication_confirmations
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
