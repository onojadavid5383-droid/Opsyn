"""Pure assignment checks for provider bytes; no approval or database writes."""
from .receipts import PreparedReceipt


def matches_assignment(prepared: PreparedReceipt, *, actor_id: int, reference_field: str,
                       work_item_id: str, code_field: str, asset_code: str) -> bool:
    metadata = prepared.snapshot.metadata
    revision = metadata.get('currentVersion')
    submitter = revision.get('submitterId') if isinstance(revision, dict) else metadata.get('submitterId')
    return (type(submitter) is int and submitter == actor_id and isinstance(asset_code, str) and bool(asset_code)
            and prepared.reported_values.get(reference_field) == work_item_id
            and prepared.reported_values.get(code_field) == asset_code)
