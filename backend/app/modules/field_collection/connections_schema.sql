-- IF-4B.3 candidate: generated disposable lifecycle DB ONLY; not an app migration.
CREATE TABLE fc_inbox.connections (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.tenants(id),
    profile_id varchar(64) NOT NULL CHECK (profile_id ~ '^[a-z][a-z0-9_-]{0,63}$'),
    base_url text NOT NULL,
    project_id bigint NOT NULL CHECK (project_id > 0),
    active boolean NOT NULL DEFAULT true,
    created_by uuid NOT NULL REFERENCES public.users(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (tenant_id,id),
    UNIQUE (tenant_id,id,project_id),
    UNIQUE (tenant_id,profile_id)
);
CREATE TABLE fc_inbox.connection_events (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    actor_id uuid NOT NULL REFERENCES public.users(id),
    action text NOT NULL CHECK (action IN ('CREATED','TRANSFER_ENABLED','TRANSFER_DISABLED')),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (tenant_id,connection_id) REFERENCES fc_inbox.connections (tenant_id,id)
);
CREATE INDEX if_connection_events ON fc_inbox.connection_events (tenant_id,connection_id,occurred_at);
ALTER TABLE fc_inbox.publications ADD CONSTRAINT if_publication_connection
    FOREIGN KEY (tenant_id,connection_id,project_id) REFERENCES fc_inbox.connections (tenant_id,id,project_id);
ALTER TABLE fc_inbox.work_items ADD CONSTRAINT if_work_item_connection
    FOREIGN KEY (tenant_id,connection_id,project_id) REFERENCES fc_inbox.connections (tenant_id,id,project_id);
ALTER TABLE fc_inbox.connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.connections FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.connections
    USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);
ALTER TABLE fc_inbox.connection_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.connection_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.connection_events
    USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')::uuid);

-- API indexes: assigned lists, registered-connection FKs and actor references.
CREATE INDEX if_work_capture ON fc_inbox.work_items (tenant_id,assigned_user_id,id);
CREATE INDEX if_work_review ON fc_inbox.work_items (tenant_id,reviewer_user_id,id);
CREATE INDEX if_work_connection ON fc_inbox.work_items (tenant_id,connection_id,project_id);
CREATE INDEX if_connection_creator ON fc_inbox.connections (created_by);
CREATE INDEX if_connection_event_actor ON fc_inbox.connection_events (actor_id);
