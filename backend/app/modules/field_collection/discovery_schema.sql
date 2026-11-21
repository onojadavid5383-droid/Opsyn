-- IF-4B.8 candidate: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.discovery_checkpoints (
    tenant_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    version bigint NOT NULL DEFAULT 0 CHECK (version>=0),
    cycle bigint NOT NULL DEFAULT 0 CHECK (cycle>=0),
    cursor text CHECK (octet_length(cursor)<=4096),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,work_item_id),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.intake_bindings (tenant_id,work_item_id)
);
CREATE TABLE fc_inbox.discovery_pages (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    checkpoint_version bigint NOT NULL CHECK (checkpoint_version>=0),
    cycle bigint NOT NULL CHECK (cycle>=0),
    start_cursor text CHECK (octet_length(start_cursor)<=4096),
    next_cursor text CHECK (octet_length(next_cursor)<=4096),
    candidates jsonb NOT NULL CHECK (jsonb_typeof(candidates)='array' AND jsonb_array_length(candidates)<=5
                                   AND octet_length(candidates::text)<=1024),
    scanned integer NOT NULL CHECK (scanned BETWEEN 0 AND 5),
    created_by uuid NOT NULL REFERENCES public.users(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,id,work_item_id),
    UNIQUE (tenant_id,work_item_id,checkpoint_version),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.discovery_checkpoints (tenant_id,work_item_id)
);
CREATE INDEX if_discovery_page_actor ON fc_inbox.discovery_pages (created_by);
ALTER TABLE fc_inbox.work_receipts ADD CONSTRAINT if_discovery_work_receipt_unique
    UNIQUE (tenant_id,work_item_id,receipt_id);
CREATE TABLE fc_inbox.discovery_attempts (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    page_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    candidate_index integer NOT NULL CHECK (candidate_index BETWEEN 0 AND 4),
    receipt_id uuid NOT NULL,
    receipt_status text NOT NULL CHECK (receipt_status IN ('RECEIVED','PENDING_MEDIA','REVIEW_REQUIRED','CONFLICT')),
    ready boolean NOT NULL,
    captured_by uuid NOT NULL REFERENCES public.users(id),
    captured_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,page_id,candidate_index,receipt_id,receipt_status,ready),
    FOREIGN KEY (tenant_id,page_id,work_item_id) REFERENCES fc_inbox.discovery_pages (tenant_id,id,work_item_id),
    FOREIGN KEY (tenant_id,work_item_id,receipt_id) REFERENCES fc_inbox.work_receipts (tenant_id,work_item_id,receipt_id),
    CHECK (NOT ready OR receipt_status='RECEIVED')
);
CREATE INDEX if_discovery_ready ON fc_inbox.discovery_attempts (tenant_id,page_id,candidate_index) WHERE ready;
CREATE INDEX if_discovery_attempt_work_receipt ON fc_inbox.discovery_attempts (tenant_id,work_item_id,receipt_id);
CREATE INDEX if_discovery_attempt_actor ON fc_inbox.discovery_attempts (captured_by);
CREATE TABLE fc_inbox.discovery_completions (
    tenant_id uuid NOT NULL,
    page_id uuid NOT NULL,
    work_item_id uuid NOT NULL,
    completed_by uuid NOT NULL REFERENCES public.users(id),
    completed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id,page_id),
    FOREIGN KEY (tenant_id,page_id,work_item_id) REFERENCES fc_inbox.discovery_pages (tenant_id,id,work_item_id)
);
CREATE INDEX if_discovery_completion_work ON fc_inbox.discovery_completions (tenant_id,work_item_id);
CREATE INDEX if_discovery_completion_actor ON fc_inbox.discovery_completions (completed_by);
ALTER TABLE fc_inbox.discovery_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_checkpoints FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_checkpoints
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.discovery_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_pages FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_pages
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.discovery_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_attempts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_attempts
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.discovery_completions ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.discovery_completions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.discovery_completions
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
