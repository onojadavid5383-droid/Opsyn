"""Operator-supplied export policies and a pinned local validator; never HTTP config."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType
from uuid import UUID

from fastapi import HTTPException

from .compiler import ExportContext
from .validator_runtime import ValidatorLimits, ValidatorRunner


@dataclass(frozen=True)
class ExportPolicy:
    policy_id: str
    tenant_id: UUID
    connection_id: UUID
    schema_version_id: UUID
    allowed_field_keys: frozenset[str]
    policy_reference: str

    def __post_init__(self):
        if (not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', self.policy_id)
                or not all(isinstance(v, UUID) for v in (self.tenant_id, self.connection_id, self.schema_version_id))
                or not isinstance(self.allowed_field_keys, frozenset) or not self.allowed_field_keys
                or not all(isinstance(k, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k) for k in self.allowed_field_keys)
                or not isinstance(self.policy_reference, str) or not self.policy_reference.strip()):
            raise ValueError('An explicit reviewed tenant/connection/version/field export policy is required.')

    def context(self):
        return ExportContext(str(self.tenant_id), self.allowed_field_keys, self.policy_reference)

    def fingerprint(self):
        value = [self.policy_id, str(self.tenant_id), str(self.connection_id), str(self.schema_version_id),
                 sorted(self.allowed_field_keys), self.policy_reference]
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class ValidatorConfig:
    java_path: Path
    jar_path: Path
    jar_sha256: str
    timeout_seconds: float = 60
    limits: ValidatorLimits = field(default_factory=ValidatorLimits)

    def __post_init__(self):
        if (not isinstance(self.java_path, Path) or not isinstance(self.jar_path, Path)
                or not re.fullmatch(r'[0-9a-f]{64}', self.jar_sha256)
                or type(self.timeout_seconds) not in (int, float) or not 0 < self.timeout_seconds <= 300
                or not isinstance(self.limits, ValidatorLimits)):
            raise ValueError('A pinned validator and bounded execution timeout are required.')


class PublicationRuntime:
    def __init__(self, policies: tuple[ExportPolicy, ...], validator: ValidatorConfig):
        values = {(p.tenant_id, p.policy_id): p for p in policies}
        if len(values) != len(policies):
            raise ValueError('Duplicate tenant/export policy identity.')
        self._policies = MappingProxyType(values)
        self.validator = validator
        self._runner = ValidatorRunner(validator.limits)

    def policy(self, tenant_id, policy_id):
        policy = self._policies.get((UUID(str(tenant_id)), policy_id))
        if policy is None:
            raise HTTPException(404, 'Approved collection export policy not found.')
        return policy

    def policies(self, tenant_id):
        tenant_id = UUID(str(tenant_id))
        return tuple(policy for (tenant, _), policy in sorted(self._policies.items()) if tenant == tenant_id)

    async def validate(self, artifact):
        return await self._runner.validate(artifact, self.validator)

    async def close(self):
        await self._runner.close()
