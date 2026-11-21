"""Strict operator-file binding for the shared host; never an HTTP configuration API."""
import asyncio
import json
import os
from pathlib import Path
import re
from types import MappingProxyType
from uuid import UUID

from .publication_runtime import ExportPolicy, ValidatorConfig
from .startup import InstallationError, ManagedCollection
from .startup_config import ProfileSpec, StartupConfig
from .validator_runtime import ValidatorLimits


def _object(value, allowed, required=()):
    if not isinstance(value, dict) or set(value) - set(allowed) or not set(required) <= set(value):
        raise ValueError
    return value


def _path(value):
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError
    return Path(value)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _read(path, maximum):
    with path.open('rb') as stream:
        value = stream.read(maximum + 1)
    if len(value) > maximum:
        raise ValueError
    return value.decode('utf-8')


def load_operator_config(path):
    """Return validated immutable inputs and a trusted non-caching secret callback."""
    try:
        value = json.loads(_read(_path(str(path)), 65536), object_pairs_hook=_unique)
        _object(value, {'format', 'inbox_dsn_ref', 'profiles', 'secrets', 'policies', 'validator', 'resources'},
                {'format', 'inbox_dsn_ref', 'profiles', 'secrets'})
        if type(value['format']) is not int or value['format'] != 1 or not isinstance(value['profiles'], list):
            raise ValueError
        profiles = []
        for item in value['profiles']:
            _object(item, {'profile_id', 'label', 'tenant_id', 'origin', 'project_id', 'token_ref',
                          'allowed_origins', 'tls_ca_file'},
                    {'profile_id', 'label', 'tenant_id', 'origin', 'project_id', 'token_ref', 'allowed_origins'})
            if not isinstance(item['allowed_origins'], list) or not 1 <= len(item['allowed_origins']) <= 20:
                raise ValueError
            profiles.append(ProfileSpec(**{**item, 'tenant_id': UUID(item['tenant_id']),
                'allowed_origins': frozenset(item['allowed_origins']),
                'tls_ca_file': _path(item['tls_ca_file']) if item.get('tls_ca_file') is not None else None}))
        policies = []
        if not isinstance(value.get('policies', []), list):
            raise ValueError
        for item in value.get('policies', []):
            fields = {'policy_id', 'tenant_id', 'connection_id', 'schema_version_id', 'allowed_field_keys', 'policy_reference'}
            _object(item, fields, fields)
            if not isinstance(item['allowed_field_keys'], list):
                raise ValueError
            policies.append(ExportPolicy(**{**item, 'tenant_id': UUID(item['tenant_id']),
                'connection_id': UUID(item['connection_id']), 'schema_version_id': UUID(item['schema_version_id']),
                'allowed_field_keys': frozenset(item['allowed_field_keys'])}))
        validator = value.get('validator')
        if validator is not None:
            _object(validator, {'java_path', 'jar_path', 'jar_sha256', 'timeout_seconds', 'limits'},
                    {'java_path', 'jar_path', 'jar_sha256'})
            validator = ValidatorConfig(**{**validator, 'java_path': _path(validator['java_path']),
                'jar_path': _path(validator['jar_path']), 'limits': ValidatorLimits(**validator.get('limits', {}))})
        resources = value.get('resources', {})
        _object(resources, {'pool_size', 'connect_timeout', 'query_timeout', 'startup_timeout', 'close_timeout', 'credential_timeout'})
        config = StartupConfig(value['inbox_dsn_ref'], tuple(profiles), tuple(policies), validator, **resources)
        required = {config.inbox_dsn_ref} | {p.token_ref for p in config.profiles}
        specs = _object(value['secrets'], required, required)
        sources = {}
        for reference, spec in specs.items():
            _object(spec, {'file', 'env'})
            if set(spec) == {'file'}:
                sources[reference] = ('file', _path(spec['file']))
            elif (set(spec) == {'env'} and isinstance(spec['env'], str)
                    and re.fullmatch(r'OPSYN_COLLECTION_SECRET_[A-Z0-9_]{1,80}', spec['env'])):
                sources[reference] = ('env', spec['env'])
            else:
                raise ValueError
        sources = MappingProxyType(sources)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise InstallationError('operator_configuration') from None

    async def secret(reference):
        kind, location = sources[reference]
        if kind == 'file':
            return (await asyncio.to_thread(_read, location, 16384)).rstrip('\r\n')
        result = os.environ.get(location)
        if not result or len(result) > 16384:
            raise InstallationError('secret_unavailable')
        return result
    return config, secret


def build_host_collection(config_file, sessions):
    if not config_file:
        return None
    config, secrets = load_operator_config(config_file)
    return ManagedCollection(config, sessions, secrets)
