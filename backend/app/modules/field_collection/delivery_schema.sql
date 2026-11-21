-- IF-4B.7 candidate: generated disposable lifecycle database ONLY.
CREATE TABLE fc_inbox.deliveries (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    work_item_id uuid NOT NULL,
    delivered_by uuid NOT NULL REFERENCES public.users(id),
    issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    packet jsonb NOT NULL CHECK (jsonb_typeof(packet)='object' AND octet_length(packet::text)<=32768),
    packet_sha256 text NOT NULL CHECK (packet_sha256 ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,idempotency_key),
    FOREIGN KEY (tenant_id,work_item_id) REFERENCES fc_inbox.intake_bindings (tenant_id,work_item_id)
);
CREATE INDEX if_delivery_work ON fc_inbox.deliveries (tenant_id,work_item_id,id);
CREATE INDEX if_delivery_actor ON fc_inbox.deliveries (delivered_by);
ALTER TABLE fc_inbox.deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.deliveries FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.deliveries
    USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid)
    WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),'')::uuid);
