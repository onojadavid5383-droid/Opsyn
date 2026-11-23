# ============================================================
# OPSYN — app/events/contracts.py
# Chunk 6.4: the integration contracts, in one place, enforced by
# tests/integration/test_integration_contracts_db.py. Changing a payload
# here or at its producer without the other fails the suite.
#
# Two channels, with different guarantees:
#
#   1. The handover outbox (`handover_outbox`, deployment/outbox.py) -- the ONLY durable channel.
#      Written in the handover's own transaction (no handover, no event; no event lost after a handover).
#      Delivered by the Celery beat task network.deliver_handover_events: at least once, retried a minute
#      later after a failure (attempts, last_error = the exception's class name only), concurrent workers
#      safe (FOR UPDATE SKIP LOCKED), tenant-scoped (forced RLS; the consumer refuses another tenant's design).
#      Consumers must dedupe by batch_id (one row per handover batch, enforced by the database).
#
#   2. The in-process event bus (events/bus.py) -- notifications and email triggers only.
#      In-process, at most once, after the emitting transaction commits (dropped on rollback), in the emitting
#      request's context (its tenant). A crash after commit loses the event: nothing durable or external may
#      depend on it.
# ============================================================

from __future__ import annotations

import uuid
from typing import Any

# ── 1. Durable: the handover outbox ──────────────────────────

HANDOVER_EVENT = "network.handover.completed"
HANDOVER_VERSION = 1
# payload v1: every key always present, with this type
HANDOVER_V1: dict[str, type | tuple[type, ...]] = {
    "batch_id": str,        # the handover batch (dedupe key), a UUID
    "design_id": str,       # UUID
    "design_name": str,
    "project_id": str,      # UUID
    "actor_id": str,        # UUID: who handed it over
    "summary": dict,        # what went live: see HANDOVER_V1_SUMMARY
}
HANDOVER_V1_UUIDS = ("batch_id", "design_id", "project_id", "actor_id")
HANDOVER_V1_SUMMARY: dict[str, type | tuple[type, ...]] = {
    "assets": int, "cables": int, "cable_m": (int, float), "ducts": int,
    "reused": int, "modified": int, "retired": int, "version_no": int,
}


def handover_v1_problems(payload: Any) -> list[str]:
    """Why a payload is not a valid v1 handover event (empty when it is). Extra keys are allowed (additive change)."""
    if not isinstance(payload, dict):
        return ["payload is not an object"]
    out = [f"{k}: missing" for k in HANDOVER_V1 if k not in payload]
    out += [f"{k}: {type(payload[k]).__name__}, not {t}" for k, t in HANDOVER_V1.items()
            if k in payload and not isinstance(payload[k], t)]
    for k in HANDOVER_V1_UUIDS:
        try:
            uuid.UUID(str(payload.get(k)))
        except ValueError:
            out.append(f"{k}: not a UUID")
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    out += [f"summary.{k}: missing" for k in HANDOVER_V1_SUMMARY if k not in summary]
    out += [f"summary.{k}: {type(summary[k]).__name__}" for k, t in HANDOVER_V1_SUMMARY.items()
            if k in summary and (not isinstance(summary[k], t) or isinstance(summary[k], bool))]
    return out


# ── 2. In-process: the event bus ─────────────────────────────
# name -> producers (module), payload keys (always sent), consumers (handlers registered in bus.register_handlers)

BUS_EVENTS: dict[str, dict[str, Any]] = {
    "staff.created": {
        "producers": ["app.modules.staff.service"],
        "payload": ["user_id", "email", "invite_method", "invite_token", "actor_id"],
        "consumers": ["invite email (Celery send_invite_email) when invite_method is email"],
    },
    "outage.logged": {
        "producers": ["app.modules.all_modules"],
        "payload": ["incident_id", "title", "severity", "reported_by"],
        "consumers": ["outage alert (Celery send_outage_alert) when critical"],
    },
    "onboarding.approved": {
        "producers": ["app.modules.all_modules"],
        "payload": ["email", "candidate_name", "invite_token", "invite_url", "user_id"],
        "consumers": ["onboarding-approved email (Celery send_onboarding_approved_email)"],
    },
    "onboarding.manager_approved": {
        "producers": ["app.modules.all_modules"],
        "payload": ["request_id", "candidate_name", "manager_id"],
        "consumers": [],                    # informational: nothing listens
    },
    "workflow.published": {
        "producers": ["app.modules.organisation.workflow_service"],
        "payload": ["workflow_id", "name", "actor_id", "published_at"],
        "consumers": [],                    # informational: nothing listens
    },
    "project.pipeline_started": {
        "producers": ["app.modules.projects.pipeline_service"],
        "payload": ["project_id", "project_name", "started_by"],     # plus template_name or workflow_id
        "consumers": [],                    # the first stages' departments are notified directly (6.4)
    },
    "project.stage_advanced": {
        "producers": ["app.modules.projects.pipeline_service"],
        "payload": ["project_id", "project_name", "from_stage_name", "to_stage_name", "to_department_id",
                    "to_department_name", "advanced_by_name"],
        "consumers": [],                    # the next department is notified directly in advance_stage
    },
    "project.stage_pushed_back": {
        "producers": ["app.modules.projects.pipeline_service"],
        "payload": ["project_id", "project_name", "from_stage_name", "to_stage_name", "to_department_id", "reason",
                    "pushed_back_by_name"],
        "consumers": ["notification to the receiving (previous) department"],
    },
    "staff.role_changed": {
        "producers": [],                    # registered handler (a log line), but nothing emits it
        "payload": ["user_id", "new_role_name"],
        "consumers": ["log line only"],
    },
}
