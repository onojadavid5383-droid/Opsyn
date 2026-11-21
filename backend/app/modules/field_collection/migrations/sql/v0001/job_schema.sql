-- IF-4B.9 candidate DDL: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.discovery_jobs (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    requested_by uuid NOT NULL REFERENCES public.users(id),
    idempotency_key uuid NOT NULL,
    start_cycle bigint NOT NULL CHECK (start_cycle>=0),
    state text NOT NULL CHECK (state IN ('READY','RUNNING','RETRY','PAUSED','SUCCEEDED','CANCELLED','EXPIRED')),
    page_id uuid,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision>=0),
    claims integer NOT NULL DEFAULT 0 CHECK (claims BETWEEN 0 AND 50),
    steps integer NOT NULL DEFAULT 0 CHECK (steps BETWEEN 0 AND 50),
    failures integer NOT NULL DEFAULT 0 CHECK (failures BETWEEN 0 AND 3),
    code text CHECK (code IN ('SOURCE_UNAVAILABLE','EVIDENCE_BLOCKED','SCOPE_CHANGED','LEASE_EXPIRED','STEP_LIMIT')),
    lease_token uuid,
    lease_until timestamptz,
    next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '1 hour',
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,work_item_id,idempotency_key),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.discovery_checkpoints (tenant_id,work_item_id),
    FOREIGN KEY (tenant_id,page_id,work_item_id) REFERENCES fc_inbox.discovery_pages (tenant_id,id,work_item_id),
    CHECK ((state='RUNNING')=(lease_token IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK ((lease_token IS NULL)=(lease_until IS NULL))
);
CREATE UNIQUE INDEX if_discovery_job_active ON fc_inbox.discovery_jobs (tenant_id,work_item_id)
    WHERE state IN ('READY','RUNNING','RETRY');
CREATE INDEX if_discovery_job_page ON fc_inbox.discovery_jobs (tenant_id,page_id,work_item_id);
CREATE INDEX if_discovery_job_actor ON fc_inbox.discovery_jobs (requested_by);
CREATE TABLE fc_inbox.discovery_job_events (
    tenant_id uuid NOT NULL,
    job_id uuid NOT NULL,
    revision bigint NOT NULL CHECK (revision>=0),
    actor_id uuid NOT NULL REFERENCES public.users(id),
    action text NOT NULL CHECK (action IN ('CREATED','CLAIMED','STEP','CANCELLED','PAUSED','EXPIRED')),
    state text NOT NULL CHECK (state IN ('READY','RUNNING','RETRY','PAUSED','SUCCEEDED','CANCELLED','EXPIRED')),
    code text CHECK (code IN ('SOURCE_UNAVAILABLE','EVIDENCE_BLOCKED','SCOPE_CHANGED','LEASE_EXPIRED','STEP_LIMIT')),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,job_id,revision),
    FOREIGN KEY (tenant_id,job_id) REFERENCES fc_inbox.discovery_jobs (tenant_id,id)
);
CREATE INDEX if_discovery_job_event_actor ON fc_inbox.discovery_job_events (actor_id);
ALTER TABLE fc_inbox.discovery_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_jobs
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.discovery_job_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_job_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_job_events
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
