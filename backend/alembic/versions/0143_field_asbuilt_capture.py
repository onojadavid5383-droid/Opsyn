"""Field collection & as-built capture, phase 0 (spec of 2026-11-24, decisions of 2026-11-25).

- Device identity is unchanged (chunk C.9, confirmed 2026-11-25): the on-site id replaces `asset_code` when its capture
  is accepted and `proposed_code` keeps the design code; a chain change regenerates the design code.
- `net_assets.capture_status`: INSTALLED (within the threshold), ADJUSTED (beyond it), ADDED (no proposed item),
  NOT_INSTALLED (proposed, not built). NULL until captured.
- `net_assets.street` / `source_street`: the street the item sits on, and the street of its FDT/wing when that is
  another one (a borrowed item). Filled by street attribution (phase 1).
- `field_submissions.kind` gains ASBUILT_CAPTURE: status, field id, point and linked box of one capture, reviewed as
  one. An ADDED capture has no target yet. `status` gains SUPERSEDED (an accepted capture replaced by a later accepted
  recapture; kept as history). `captured_at` is the device's capture time (reassignment check), `flags` what the
  reviewer must look at, `reroute_approved` a reviewer's approval to reroute within the threshold.
- `asbuilt_point_adjustments`: a reviewer's move of a captured point; the original is kept.
- `package_assignments`: a construction package assigned to a team or a collector; ending one opens the grace window.
- Approvals (phase 7): `approval_requests.subject_type` gains ASBUILT_DESIGN (a package's as-built design; its subject
  is the package), `status` gains REVOKED with who, when and why (`revoked_by/at`, `revoke_reason`); a revoked as-built
  BOQ baseline is `revoked`. A revoked request stays as history.
- `capture_forms`: a package's as-built capture form as published to Central: the list source (csv / entities) the
  creator chose, the form id and version, the XML's hash. One row per published version.
- Feature keys asbuilt.review, asbuilt.approve_design, asbuilt.approve_boq, asbuilt.revoke, fieldwork.assign. Holders
  of deployment.update get asbuilt.review and holders of asbuilt.accept get the approval and revoke keys (as 0125 did),
  so nobody's work stops on upgrade. fieldwork.assign is granted to nobody: it belongs to named data-department staff.

Follows 0142. If the restructuring session lands a migration first, this one re-chains to the then-current head.
"""
import sqlalchemy as sa
from alembic import op

revision = "0143"
down_revision = "0142"
branch_labels = None
depends_on = None

OLD_KINDS = ("ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION", "DEVICE_ID")
NEW_KINDS = OLD_KINDS + ("ASBUILT_CAPTURE",)
OLD_STATUSES = ("SUBMITTED", "ACCEPTED", "REJECTED")
NEW_STATUSES = OLD_STATUSES + ("SUPERSEDED",)
CAPTURE_STATUSES = ("INSTALLED", "ADJUSTED", "ADDED", "NOT_INSTALLED")

FEATURES = (
    ("asbuilt.review", "Review as-built captures",
     "Accept or reject field captures, pick between conflicting ones, move a captured point, approve a reroute",
     "deployment.update"),
    ("asbuilt.approve_design", "Approve as-built design",
     "Approve a package's as-built design: captured points applied, cables rerouted, the as-built revision frozen",
     "asbuilt.accept"),
    ("asbuilt.approve_boq", "Approve as-built BOQ", "Approve a package's as-built BOQ after its design", "asbuilt.accept"),
    ("asbuilt.revoke", "Revoke as-built approval",
     "Revoke an as-built design or BOQ approval, with a reason; revoking the design also revokes the BOQ",
     "asbuilt.accept"),
    ("fieldwork.assign", "Assign field packages",
     "Assign and reassign construction packages to field teams and collectors", None),
)
TENANT_POLICY = """
    CREATE POLICY tenant_isolation ON {t}
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
"""


def _list(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(TENANT_POLICY.format(t=table))


def upgrade():
    # ── net_assets ─────────────────────────────────────────
    op.execute(f"""
        ALTER TABLE net_assets
            ADD COLUMN capture_status varchar(15),
            ADD COLUMN street varchar(200),
            ADD COLUMN source_street varchar(200),
            ADD CONSTRAINT ck_net_assets_capture_status CHECK (capture_status IN ({_list(CAPTURE_STATUSES)}))
    """)
    op.execute("CREATE INDEX ix_net_assets_design_street ON net_assets (design_id, street) WHERE design_id IS NOT NULL")

    # ── field_submissions ──────────────────────────────────
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_kind_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_kind_check CHECK (kind IN ({_list(NEW_KINDS)}))")
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_target_check")
    op.execute("""
        ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_target_check CHECK (
            (target_kind IS NULL) = (target_id IS NULL)
            AND CASE kind WHEN 'CONNECTION' THEN target_kind IS NULL
                          WHEN 'ASBUILT_CAPTURE' THEN target_kind IS NULL OR target_kind = 'asset'
                          ELSE target_kind IS NOT NULL END)
    """)
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_status_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_status_check CHECK (status IN ({_list(NEW_STATUSES)}))")
    op.execute("""
        ALTER TABLE field_submissions
            ADD COLUMN captured_at timestamptz,
            ADD COLUMN flags jsonb NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN reroute_approved boolean NOT NULL DEFAULT false,
            ADD COLUMN superseded_by uuid REFERENCES field_submissions(id) ON DELETE SET NULL,
            ADD CONSTRAINT field_submissions_flags_array CHECK (jsonb_typeof(flags) = 'array'),
            ADD CONSTRAINT field_submissions_superseded_check CHECK ((status = 'SUPERSEDED') = (superseded_by IS NOT NULL))
    """)
    op.execute("""
        CREATE INDEX ix_field_submissions_capture ON field_submissions (deployment_id, target_id, submitted_at)
        WHERE kind = 'ASBUILT_CAPTURE'
    """)

    # ── reviewer point moves ───────────────────────────────
    op.execute("""
        CREATE TABLE asbuilt_point_adjustments (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            design_id      uuid NOT NULL,
            submission_id  uuid NOT NULL REFERENCES field_submissions(id) ON DELETE CASCADE,
            original_geom  geometry(Point, 4326) NOT NULL,
            moved_geom     geometry(Point, 4326) NOT NULL,
            reason         text NOT NULL CHECK (length(trim(reason)) > 0),
            moved_by       uuid REFERENCES users(id) ON DELETE SET NULL,
            moved_at       timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT asbuilt_point_adjustments_design_fkey FOREIGN KEY (tenant_id, design_id)
                REFERENCES designs (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_asbuilt_point_adjustments_submission ON asbuilt_point_adjustments (submission_id, moved_at)")
    _rls("asbuilt_point_adjustments")

    # ── package assignments ────────────────────────────────
    op.execute("""
        CREATE TABLE package_assignments (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id  uuid NOT NULL,
            team_id        uuid REFERENCES teams(id) ON DELETE CASCADE,
            user_id        uuid REFERENCES users(id) ON DELETE CASCADE,
            assigned_by    uuid REFERENCES users(id) ON DELETE SET NULL,
            assigned_at    timestamptz NOT NULL DEFAULT clock_timestamp(),
            ended_at       timestamptz,
            ended_by       uuid REFERENCES users(id) ON DELETE SET NULL,
            end_reason     text,
            grace_until    timestamptz,
            -- phase 9: the grace window closed (sweep), and the collectors' Central access then confirmed removed
            expired_at     timestamptz,
            access_revoked_at timestamptz,
            CONSTRAINT package_assignments_expiry_check CHECK ((expired_at IS NULL OR grace_until IS NOT NULL)
                                                              AND (access_revoked_at IS NULL OR expired_at IS NOT NULL)),
            CONSTRAINT package_assignments_deployment_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT package_assignments_holder_check CHECK ((team_id IS NULL) <> (user_id IS NULL)),
            CONSTRAINT package_assignments_end_check CHECK ((ended_at IS NULL) = (grace_until IS NULL)
                                                           AND (grace_until IS NULL OR grace_until >= ended_at))
        )
    """)
    op.execute("""CREATE UNIQUE INDEX uq_package_assignments_user ON package_assignments (deployment_id, user_id)
                  WHERE user_id IS NOT NULL AND ended_at IS NULL""")
    op.execute("""CREATE UNIQUE INDEX uq_package_assignments_team ON package_assignments (deployment_id, team_id)
                  WHERE team_id IS NOT NULL AND ended_at IS NULL""")
    op.execute("CREATE INDEX ix_package_assignments_user ON package_assignments (user_id) WHERE user_id IS NOT NULL")
    op.execute("CREATE INDEX ix_package_assignments_team ON package_assignments (team_id) WHERE team_id IS NOT NULL")
    _rls("package_assignments")

    # ── published capture forms ────────────────────────────
    op.execute("""
        CREATE TABLE capture_forms (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id      uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            deployment_id  uuid NOT NULL,
            connection_id  uuid NOT NULL,
            source         varchar(10) NOT NULL CHECK (source IN ('csv', 'entities')),
            form_id        varchar(64) NOT NULL,
            version        varchar(40) NOT NULL,
            xml_sha256     char(64) NOT NULL,
            items          integer NOT NULL CHECK (items >= 0),
            published_by   uuid REFERENCES users(id) ON DELETE SET NULL,
            published_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT capture_forms_deployment_fkey FOREIGN KEY (tenant_id, deployment_id)
                REFERENCES deployments (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_capture_forms_version UNIQUE (tenant_id, connection_id, form_id, version)
        )
    """)
    op.execute("CREATE INDEX ix_capture_forms_deployment ON capture_forms (deployment_id, published_at DESC)")
    _rls("capture_forms")

    # ── as-built approvals and revocation (phase 7) ────────
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_subject_type_check")
    op.execute("""ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_subject_type_check
        CHECK (subject_type IN ('DESIGN_VERSION', 'BOQ', 'VARIATION', 'ASBUILT_DESIGN'))""")
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_status_check")
    op.execute("""ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_status_check
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'REVOKED'))""")
    op.execute("""
        ALTER TABLE approval_requests
            ADD COLUMN revoked_by uuid REFERENCES users(id) ON DELETE SET NULL,
            ADD COLUMN revoked_at timestamptz,
            ADD COLUMN revoke_reason text,
            ADD CONSTRAINT approval_requests_revoked_check CHECK ((status = 'REVOKED') = (revoked_at IS NOT NULL)
                AND (revoked_at IS NULL OR length(trim(coalesce(revoke_reason, ''))) > 0))
    """)
    op.execute("ALTER TABLE project_boq DROP CONSTRAINT project_boq_boq_status_check")
    op.execute("""ALTER TABLE project_boq ADD CONSTRAINT project_boq_boq_status_check
        CHECK (boq_status IN ('draft', 'submitted', 'approved', 'rejected', 'withdrawn', 'revoked'))""")

    # ── permissions ────────────────────────────────────────
    conn = op.get_bind()
    for key, label, description, inherit in FEATURES:
        conn.execute(sa.text("""
            INSERT INTO feature_permissions (feature_key, feature_label, module, description)
            VALUES (:k, :l, 'deployment', :d)
            ON CONFLICT (feature_key) DO NOTHING
        """), {"k": key, "l": label, "d": description})
        if inherit is None:
            continue
        conn.execute(sa.text("""
            INSERT INTO role_feature_overrides (tenant_id, role_id, feature_key, is_granted)
            SELECT tenant_id, role_id, :k, is_granted FROM role_feature_overrides
            WHERE feature_key = :i AND is_granted
            ON CONFLICT DO NOTHING
        """), {"k": key, "i": inherit})
        conn.execute(sa.text("""
            INSERT INTO department_feature_grants (tenant_id, department_id, feature_key, min_role_level)
            SELECT tenant_id, department_id, :k, min_role_level FROM department_feature_grants
            WHERE feature_key = :i
            ON CONFLICT DO NOTHING
        """), {"k": key, "i": inherit})


def downgrade():
    bind = op.get_bind()
    used = bind.exec_driver_sql("""
        SELECT (SELECT count(*) FROM field_submissions WHERE kind = 'ASBUILT_CAPTURE' OR status = 'SUPERSEDED')
             + (SELECT count(*) FROM net_assets WHERE capture_status IS NOT NULL)
             + (SELECT count(*) FROM asbuilt_point_adjustments)
             + (SELECT count(*) FROM package_assignments)
             + (SELECT count(*) FROM capture_forms)
             + (SELECT count(*) FROM approval_requests WHERE subject_type = 'ASBUILT_DESIGN' OR status = 'REVOKED')
    """).scalar()
    if used:
        raise RuntimeError(f"{used} as-built captures, capture statuses, point moves, package assignments, capture forms or as-built approvals "
                           "exist; below 0143 they can't be kept. Remove them first.")
    keys = _list(k for k, *_ in FEATURES)
    op.execute(f"DELETE FROM role_feature_overrides WHERE feature_key IN ({keys})")
    op.execute(f"DELETE FROM department_feature_grants WHERE feature_key IN ({keys})")
    op.execute(f"DELETE FROM feature_permissions WHERE feature_key IN ({keys})")
    op.execute("ALTER TABLE project_boq DROP CONSTRAINT project_boq_boq_status_check")
    op.execute("""ALTER TABLE project_boq ADD CONSTRAINT project_boq_boq_status_check
        CHECK (boq_status IN ('draft', 'submitted', 'approved', 'rejected', 'withdrawn'))""")
    op.execute("""ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_revoked_check,
        DROP COLUMN revoke_reason, DROP COLUMN revoked_at, DROP COLUMN revoked_by""")
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_status_check")
    op.execute("""ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_status_check
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN'))""")
    op.execute("ALTER TABLE approval_requests DROP CONSTRAINT approval_requests_subject_type_check")
    op.execute("""ALTER TABLE approval_requests ADD CONSTRAINT approval_requests_subject_type_check
        CHECK (subject_type IN ('DESIGN_VERSION', 'BOQ', 'VARIATION'))""")
    op.execute("DROP TABLE capture_forms")
    op.execute("DROP TABLE package_assignments")
    op.execute("DROP TABLE asbuilt_point_adjustments")
    op.execute("DROP INDEX ix_field_submissions_capture")
    op.execute("""
        ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_superseded_check,
            DROP CONSTRAINT field_submissions_flags_array, DROP COLUMN superseded_by, DROP COLUMN reroute_approved,
            DROP COLUMN flags, DROP COLUMN captured_at
    """)
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_status_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_status_check CHECK (status IN ({_list(OLD_STATUSES)}))")
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_target_check")
    op.execute("""
        ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_target_check CHECK ((kind = 'CONNECTION') = (target_kind IS NULL)
                                                                                         AND (target_kind IS NULL) = (target_id IS NULL))
    """)
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_kind_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_kind_check CHECK (kind IN ({_list(OLD_KINDS)}))")
    op.execute("DROP INDEX ix_net_assets_design_street")
    op.execute("""
        ALTER TABLE net_assets DROP CONSTRAINT ck_net_assets_capture_status,
            DROP COLUMN source_street, DROP COLUMN street, DROP COLUMN capture_status
    """)
