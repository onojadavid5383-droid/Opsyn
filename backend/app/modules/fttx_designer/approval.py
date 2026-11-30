# ============================================================
# OPSYN — app/modules/fttx_designer/approval.py
# Underground plan Phase 7 (§13.5, test plan P7-E07, P7-S01..S03): final approval of a completed FTTx run.
#
#   who        fttx_designer.approve, and never the run's own creator (admins included: no self-approval)
#   when       a completed run; the caller's approval_version must be the run's (else 409, stale)
#   approve    final validation, decided here from the stored results (never from the request):
#              the optical results must be final (traced with the tenant's confirmed specs) and there must be no
#              unresolved critical finding -> otherwise 409 naming them
#   reject     always possible on a completed run (with a note)
#   after      the decision, its note, who/when and the hash of the validation summary it was made on are on the
#              run; every decision bumps approval_version; an approved run can't be deleted (it was already
#              immutable: config and uploads close once a run executes)
#   audit      infrastructure_audit_log, asset type fttx_run, action approve / reject, with the summary hash
# ============================================================
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any, Dict, List, Literal, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.fttx_designer.models import FttxDesignRun, FttxDesignRunOutput


class DecisionIn(BaseModel):
    """What the approver sends: the version they reviewed and a note. Nothing else (no validation mode, no
    findings): the server decides final validation itself (P7-S02)."""
    model_config = ConfigDict(extra="forbid")
    approval_version: int = Field(ge=1)
    note: Optional[str] = Field(default=None, max_length=2000)


def _features(layers: Dict[str, Any], key: str) -> List[dict]:
    return [f.get("properties") or {} for f in ((layers or {}).get(key) or {}).get("features") or []]


def validation_summary(run: FttxDesignRun, output: FttxDesignRunOutput) -> Dict[str, Any]:
    """Final validation of a run's stored results: its optical mode, its optical overview and every unresolved
    critical finding. Deterministic, so its hash pins what a decision was made on."""
    layers = output.output_layers or {}
    criticals = []
    for p in _features(layers, "ug_survey_issues"):
        if str(p.get("Severity", "")).lower() == "critical":
            criticals.append(f"{p.get('Code')}: {p.get('Message')}")
    for p in _features(layers, "validation_results"):
        if str(p.get("severity", "")).upper() in ("ERROR", "CRITICAL"):
            criticals.append(f"{p.get('category')}: {p.get('message')}")
    # P7-E04 core-plan faults, from the stored optical verdict (aerial has no issues layer for them)
    verdict = (output.optical_loss_summary or {}).get("validation") or {}
    for f in verdict.get("structure_findings") or []:
        line = f"{f.get('code')}: {f.get('message')}"
        if f.get("severity") == "critical" and line not in criticals:
            criticals.append(line)
    optical = (run.result_summary or {}).get("optical") or {}
    mode = (run.result_summary or {}).get("optical_mode") or "preliminary"
    if optical.get("failed_customers") or optical.get("invalid_customers"):
        line = (f"OPTICAL: {optical.get('failed_customers', 0)} customer(s) over budget, "
                f"{optical.get('invalid_customers', 0)} without a complete path")
        if line not in criticals:
            criticals.append(line)
    return {"run_id": str(run.id), "output_id": str(output.id), "optical_mode": mode, "optical": optical,
            "criticals": sorted(criticals)}


def summary_hash(summary: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(summary, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


async def lock_run(db: AsyncSession, run_id: uuid.UUID, tenant_id: uuid.UUID) -> FttxDesignRun:
    run = (await db.execute(
        select(FttxDesignRun)
        .where(FttxDesignRun.id == run_id, FttxDesignRun.tenant_id == tenant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "FTTx design run not found")
    return run


async def decide(db: AsyncSession, run: FttxDesignRun, caller: Any, action: Literal["approve", "reject"],
                 body: DecisionIn) -> Dict[str, Any]:
    from app.modules.catalogue.service import _audit
    # Lock the run row for the whole decision: two approvers deciding at once must not both pass the version
    # check (P9-S05 review). The second waits, then sees the bumped version and gets the stale 409.
    run = await lock_run(db, run.id, run.tenant_id)
    if run.status != "completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a completed run can be approved or rejected")
    if run.created_by is not None and run.created_by == getattr(caller, "id", None):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A run can't be approved or rejected by the user who created it")
    if body.approval_version != run.approval_version:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"The run changed since you reviewed it (version {body.approval_version}, now "
                            f"{run.approval_version}); reload it and decide again")
    if run.approval_status == "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, "The run is already approved")
    output = (await db.execute(select(FttxDesignRunOutput).where(FttxDesignRunOutput.run_id == run.id))
              ).scalar_one_or_none()
    if output is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The run has no stored results")
    summary = validation_summary(run, output)
    if action == "approve":
        if summary["optical_mode"] != "final":
            raise HTTPException(status.HTTP_409_CONFLICT, {
                "message": "Final validation isn't possible: the optical results are preliminary (no confirmed "
                           "optical equipment specs when the run was traced). Set the specs and re-run.",
                "criticals": summary["criticals"]})
        if summary["criticals"]:
            raise HTTPException(status.HTTP_409_CONFLICT, {
                "message": f"{len(summary['criticals'])} unresolved critical finding(s) block approval",
                "criticals": summary["criticals"]})
    old = {"approval_status": run.approval_status, "approval_version": run.approval_version}
    digest = summary_hash(summary)
    run.approval_status = "approved" if action == "approve" else "rejected"
    run.approved_by = getattr(caller, "id", None)
    run.approved_at = datetime.datetime.now(datetime.timezone.utc)
    run.approval_note = body.note
    run.approval_hash = digest
    run.approval_version = run.approval_version + 1
    new = {"approval_status": run.approval_status, "approval_version": run.approval_version,
           "approval_hash": digest, "note": body.note, "criticals": len(summary["criticals"]),
           "optical_mode": summary["optical_mode"]}
    await _audit(db, run.tenant_id, caller, "fttx_run", run.id, (run.name or str(run.id))[:200], action, old, new)
    await db.commit()
    return {"run_id": str(run.id), **new, "approved_by": str(run.approved_by) if run.approved_by else None,
            "approved_at": run.approved_at.isoformat(), "summary": summary}
