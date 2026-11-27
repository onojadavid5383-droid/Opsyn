"""Pure assignment checks for provider bytes; no approval or database writes."""
from .receipts import PreparedReceipt


def matches_assignment(prepared: PreparedReceipt, *, actor_id: int, reference_field: str,
                       work_item_id: str, code_field: str, asset_code: str,
                       previous_references: tuple[str, ...] = ()) -> bool:
    """previous_references: earlier assignments this one replaced (reissue.previous_references); the submitter
    must still be this assignment's App User."""
    metadata = prepared.snapshot.metadata
    revision = metadata.get('currentVersion')
    submitter = revision.get('submitterId') if isinstance(revision, dict) else metadata.get('submitterId')
    return (type(submitter) is int and submitter == actor_id and isinstance(asset_code, str) and bool(asset_code)
            and prepared.reported_values.get(reference_field) in (work_item_id, *previous_references)
            and prepared.reported_values.get(code_field) == asset_code)
