"""Collection request contracts without application startup dependencies."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from .receipts import source_id

PUBLIC_WORK = 'id,connection_id,design_id,target_id,form_id,form_version,assigned_user_id,reviewer_user_id,active'


class ConnectionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    profile_id: str = Field(pattern=r'^[a-z][a-z0-9_-]{0,63}$')


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    active: StrictBool


class ForwardRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    decision: Literal['ACCEPT', 'REJECT']
    note: str | None = Field(None, max_length=2000)


class IntakeBindingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reference_field: str = Field(pattern=r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')


class CaptureRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    instance_id: str

    @field_validator('instance_id')
    @classmethod
    def canonical_instance(cls, value):
        return source_id(value)


class WorkIssuanceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    idempotency_key: UUID
    connection_id: UUID
    design_id: UUID
    target_id: UUID
    schema_version_id: UUID
    assigned_user_id: UUID
    reviewer_user_id: UUID
    central_actor_id: StrictInt = Field(gt=0)
    max_accuracy_m: float = Field(gt=0, strict=True)
    position_field: str = Field(default='position', pattern=r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
    code_field: str = Field(default='box_id', pattern=r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
    reference_field: str = Field(pattern=r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')


class PreparePublicationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID
    policy_id: str = Field(pattern=r'^[a-z][a-z0-9_-]{0,63}$')


class DeliveryRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID


class FormAccessRequest(BaseModel):
    """IF-4B.26: explicit intent to grant or revoke the assigned App User's access to the exact form."""
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID
    action: Literal['GRANT', 'REVOKE']


class CollectorIdentityRequest(BaseModel):
    """IF-4B.26C: request one Central App User for one collector on one connection (durable intent, no I/O)."""
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID
    design_id: UUID
    connection_id: UUID
    user_id: UUID


class CollectorReplaceRequest(BaseModel):
    """IF-4B.26C: revoke a collector's App User and provision a new one (lost device or exposed code)."""
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID

class DiscoveryRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    checkpoint_version: StrictInt = Field(ge=0)


class DiscoveryJobRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    idempotency_key: UUID


class DiscoveryJobStepRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    lease_token: UUID


class CaptureFormRequest(BaseModel):
    """Field collection phase 2: publish a package's as-built capture form, its item list from a CSV or a dataset."""
    model_config = ConfigDict(extra='forbid')
    connection_id: UUID
    source: Literal['csv', 'entities']


class PackageAssignmentRequest(BaseModel):
    """Field collection phase 3: assign a construction package to a team or to one collector."""
    model_config = ConfigDict(extra='forbid')
    team_id: UUID | None = None
    user_id: UUID | None = None


class EndAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reason: str = Field(min_length=1, max_length=1000)
