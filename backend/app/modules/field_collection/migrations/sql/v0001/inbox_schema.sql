-- Staged IF-4A schema contract. Apply ONLY to the disposable inbox test DB.
-- Coordinated Alembic/tenant/form-FK integration is required before product use.
-- No application startup code executes this file.
CREATE SCHEMA fc_inbox;

CREATE TABLE fc_inbox.publications (
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL CHECK (project_id > 0),
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    schema_version_id uuid NOT NULL,
    xml_sha256 text NOT NULL CHECK (xml_sha256 ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (tenant_id, connection_id, project_id, form_id, form_version)
);

CREATE TABLE fc_inbox.receipts (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    connection_id uuid NOT NULL,
    project_id bigint NOT NULL,
    form_id varchar(64) NOT NULL,
    form_version text NOT NULL,
    instance_id varchar(128) NOT NULL,
    revision_id varchar(128) NOT NULL,
    original_xml bytea NOT NULL CHECK (octet_length(original_xml) <= 2097152),
    original_xml_sha256 text GENERATED ALWAYS AS (encode(sha256(original_xml), 'hex')) STORED,
    expected_media text[] NOT NULL,
    issues text[] NOT NULL DEFAULT '{}',
    status text NOT NULL CHECK (status IN ('RECEIVED', 'PENDING_MEDIA', 'REVIEW_REQUIRED', 'CONFLICT')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, connection_id, project_id, form_id, instance_id, revision_id),
    FOREIGN KEY (tenant_id, connection_id, project_id, form_id, form_version)
        REFERENCES fc_inbox.publications (tenant_id, connection_id, project_id, form_id, form_version)
);
CREATE INDEX receipts_pending ON fc_inbox.receipts (tenant_id, status, created_at);

CREATE TABLE fc_inbox.observations (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    fingerprint text NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    raw_xml bytea NOT NULL CHECK (octet_length(raw_xml) <= 2097152),
    xml_sha256 text GENERATED ALWAYS AS (encode(sha256(raw_xml), 'hex')) STORED,
    source_metadata jsonb NOT NULL CHECK (jsonb_typeof(source_metadata) = 'object'),
    reported_values jsonb NOT NULL CHECK (jsonb_typeof(reported_values) = 'object'),
    issues text[] NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, receipt_id, fingerprint),
    FOREIGN KEY (tenant_id, receipt_id) REFERENCES fc_inbox.receipts (tenant_id, id)
);
CREATE INDEX observations_receipt ON fc_inbox.observations (tenant_id, receipt_id, created_at);

CREATE TABLE fc_inbox.media (
    tenant_id uuid NOT NULL,
    observation_id uuid NOT NULL,
    name varchar(255) NOT NULL CHECK (name <> '' AND name NOT IN ('.', '..') AND position('/' in name)=0 AND position(chr(92) in name)=0),
    media_type varchar(255) NOT NULL,
    content bytea CHECK (content IS NULL OR octet_length(content) <= 10485760),
    content_sha256 text GENERATED ALWAYS AS (encode(sha256(content), 'hex')) STORED,
    PRIMARY KEY (tenant_id, observation_id, name),
    FOREIGN KEY (tenant_id, observation_id) REFERENCES fc_inbox.observations (tenant_id, id)
);

ALTER TABLE fc_inbox.publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.publications FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.publications
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE fc_inbox.receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.receipts
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE fc_inbox.observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.observations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.observations
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE fc_inbox.media ENABLE ROW LEVEL SECURITY;
ALTER TABLE fc_inbox.media FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON fc_inbox.media
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
