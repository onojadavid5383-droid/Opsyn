"""Trusted operator startup inputs; secret references are never HTTP fields."""
from dataclasses import dataclass
from pathlib import Path
import re
from uuid import UUID

from .central import CentralConfig, CentralError
from .connections import ServerProfile
from .publication_runtime import ExportPolicy, ValidatorConfig


def secret_reference(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,95}', value) is not None


@dataclass(frozen=True)
class ProfileSpec:
    profile_id: str
    label: str
    tenant_id: UUID
    origin: str
    project_id: int
    token_ref: str
    allowed_origins: frozenset[str]
    tls_ca_file: Path | None = None

    def __post_init__(self):
        if (not isinstance(self.tenant_id, UUID) or not secret_reference(self.token_ref)
                or not isinstance(self.allowed_origins, frozenset)
                or (self.tls_ca_file is not None
                    and (not isinstance(self.tls_ca_file, Path) or not self.tls_ca_file.is_absolute()))):
            raise ValueError('Invalid approved profile or secret reference.')
        try:
            self.build('configuration-validation-placeholder')
        except (CentralError, TypeError, AttributeError):
            raise ValueError('Invalid approved collection profile.') from None

    def build(self, token):
        return ServerProfile(self.profile_id, self.label, CentralConfig(
            self.origin, self.project_id, str(self.tenant_id), token, self.allowed_origins, self.tls_ca_file))


@dataclass(frozen=True)
class StartupConfig:
    inbox_dsn_ref: str
    profiles: tuple[ProfileSpec, ...]
    policies: tuple[ExportPolicy, ...] = ()
    validator: ValidatorConfig | None = None
    pool_size: int = 2
    connect_timeout: float = 5
    query_timeout: float = 15
    startup_timeout: float = 45
    close_timeout: float = 5
    credential_timeout: float = 5

    def __post_init__(self):
        if (not secret_reference(self.inbox_dsn_ref) or not isinstance(self.profiles, tuple)
                or not 1 <= len(self.profiles) <= 50 or not all(isinstance(p, ProfileSpec) for p in self.profiles)
                or len({(p.tenant_id, p.profile_id) for p in self.profiles}) != len(self.profiles)
                or self.inbox_dsn_ref in {p.token_ref for p in self.profiles}
                or not isinstance(self.policies, tuple) or not all(isinstance(p, ExportPolicy) for p in self.policies)
                or bool(self.policies) != (self.validator is not None)
                or (self.validator is not None and not isinstance(self.validator, ValidatorConfig))
                or type(self.pool_size) is not int or not 1 <= self.pool_size <= 10):
            raise ValueError('Explicit bounded startup configuration is required.')
        for value, maximum in ((self.connect_timeout, 15), (self.query_timeout, 30),
                               (self.startup_timeout, 60), (self.close_timeout, 15),
                               (self.credential_timeout, 15)):
            if type(value) not in (int, float) or not 0 < value <= maximum:
                raise ValueError('Startup resource timeouts must be finite and bounded.')
        if len({(p.tenant_id, p.policy_id) for p in self.policies}) != len(self.policies):
            raise ValueError('Duplicate startup export policy identity.')
