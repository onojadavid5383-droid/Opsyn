#!/usr/bin/env python3
"""Frozen-source contract test in an isolated image/database.

Uncommitted source is copied only to ignored test storage, never committed.
Snapshot hash changes invalidate the run.
Only fresh if_bridge_<hex> databases in the isolated inbox container are used.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import secrets
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

import asyncpg

ROOT = Path(__file__).resolve().parents[4]
SOURCE = Path(os.environ.get('IF_LIFECYCLE_SOURCE', '/lifecycle'))
PRIVATE = ROOT / '.if-tools/inbox-test'
APPLICATION = os.environ.get('IF_COLLECTION_APPLICATION') == '1'
CREDENTIALS = APPLICATION or os.environ.get('IF_COLLECTION_CREDENTIALS') == '1'
RESOURCES = CREDENTIALS or os.environ.get('IF_COLLECTION_RESOURCES') == '1'
STARTUP = RESOURCES or os.environ.get('IF_COLLECTION_STARTUP') == '1'
MIGRATION = STARTUP or os.environ.get('IF_COLLECTION_MIGRATION') == '1'
JOBS = MIGRATION or os.environ.get('IF_COLLECTION_JOBS') == '1'
DISCOVERY = JOBS or os.environ.get('IF_COLLECTION_DISCOVERY') == '1'
DELIVERY = DISCOVERY or os.environ.get('IF_COLLECTION_DELIVERY') == '1'
PUBLICATION = DELIVERY or os.environ.get('IF_COLLECTION_PUBLICATION') == '1'
ISSUANCE = PUBLICATION or os.environ.get('IF_COLLECTION_ISSUANCE') == '1'
INTAKE = ISSUANCE or os.environ.get('IF_COLLECTION_INTAKE') == '1'
COLLECTION_API = INTAKE or os.environ.get('IF_COLLECTION_API') == '1'
REVIEW_GUARD = COLLECTION_API or os.environ.get('IF_REVIEW_GUARD') == '1'
EVIDENCE_ROOT = ROOT / 'docs/reports/infrastructure-implementation/evidence'
EVIDENCE = EVIDENCE_ROOT / ('IF-4B.14' if APPLICATION else 'IF-4B.13' if CREDENTIALS else 'IF-4B.12' if RESOURCES else 'IF-4B.11' if STARTUP else 'IF-4B.10' if MIGRATION else 'IF-4B.9' if JOBS else 'IF-4B.8' if DISCOVERY else 'IF-4B.7' if DELIVERY else 'IF-4B.6' if PUBLICATION else 'IF-4B.5' if ISSUANCE else 'IF-4B.4' if INTAKE else 'IF-4B.3' if COLLECTION_API else 'IF-4B.2' if REVIEW_GUARD else 'IF-4B')


def source_hashes():
    return {p.relative_to(SOURCE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(SOURCE.rglob('*')) if p.is_file()}


def configure(database, owner):
    values = json.loads((PRIVATE / 'credentials.json').read_text())
    user = 'postgres' if owner else 'if_inbox_app'
    password = values['admin_password' if owner else 'app_password']
    host = os.environ.get('IF_DB_HOST', '127.0.0.1')
    port = os.environ.get('IF_DB_PORT', '55438')
    url = f'postgresql+asyncpg://{user}:{quote(password, safe="")}@{host}:{port}/{database}'
    os.environ.update(DATABASE_URL=url, SYSTEM_DATABASE_URL=url, ENVIRONMENT='testing',
                      SECRET_KEY='ci-test-secret-key-minimum-32-characters-long',
                      OPSYN_APP_DB_PASSWORD=values['app_password'])
    if MIGRATION and 'raw_password' in values:
        os.environ['IF_RAW_DATABASE_URL'] = (f'postgresql://if_inbox_raw:{quote(values["raw_password"], safe="")}@'
                                           f'{host}:{port}/{database}')
    return {'host': host, 'port': int(port), 'user': user, 'password': password, 'database': database}


def attach_module():
    sys.path.insert(0, str(SOURCE))
    import app.modules
    package = ROOT / 'backend/app/modules/field_collection'
    spec = importlib.util.spec_from_file_location('app.modules.field_collection', package / '__init__.py',
                                                 submodule_search_locations=[str(package)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    app.modules.field_collection = module


async def create_database(database):
    args = configure('postgres', True)
    connection = await asyncpg.connect(**args)
    try:
        await connection.execute(f'CREATE DATABASE "{database}"')
    finally:
        await connection.close()
    connection = await asyncpg.connect(**configure(database, True))
    try:
        await connection.execute('CREATE EXTENSION postgis')
    finally:
        await connection.close()


def bootstrap(database):
    configure(database, True)
    # Load the installed distribution before the repository's alembic/ package
    # is prepended, matching the normal Alembic console entrypoint behavior.
    from alembic import command
    from alembic.config import Config
    attach_module()
    configuration = Config(str(SOURCE / 'alembic.ini'))
    configuration.set_main_option('script_location', str(SOURCE / 'alembic'))
    if MIGRATION and not APPLICATION:
        configuration.set_main_option('version_locations', os.pathsep.join((str(SOURCE / 'alembic/versions'),
            str(ROOT / 'backend/app/modules/field_collection/migrations/versions'))))
        configuration.set_main_option('path_separator', 'os')
        configuration.attributes['field_collection_roles'] = {'application': 'if_inbox_app', 'inbox': 'if_inbox_raw'}
    if MIGRATION:
        from alembic.script import ScriptDirectory
        graph = ScriptDirectory.from_config(configuration)
        if (graph.get_heads() != ['if_collection_0002'] or graph.get_revision('if_collection_0001').down_revision != '0129'
                or graph.get_revision('if_collection_0002').down_revision != 'if_collection_0001'):
            raise RuntimeError('Unexpected candidate integration graph; reconcile before migration.')
        (EVIDENCE / 'migration-graph.json').write_text(json.dumps({
            'source_head': '0129', 'isolated_graph_heads': graph.get_heads(),
            'candidate_parent': '0129', 'shared_graph_changed': APPLICATION}, indent=2))
    command.upgrade(configuration, '0086')
    from scripts.seed import seed
    async def seed_and_dispose():
        await seed()
        from app.core.database import engine, system_engine
        await engine.dispose()
        if system_engine is not engine:
            await system_engine.dispose()
    # The existing seed prints published development credentials. Never export them.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        asyncio.run(seed_and_dispose())
    async def seed_network():
        conn = await asyncpg.connect(**configure(database, True))
        try:
            sql = (SOURCE / 'tests/integration/network_gis_seed.sql').read_text().replace(":'t'", "'00000000-0000-0000-0000-000000000001'")
            await conn.execute(sql)
        finally:
            await conn.close()
    asyncio.run(seed_network())
    command.upgrade(configuration, '0129' if MIGRATION else 'head')
    async def extend():
        conn = await asyncpg.connect(**configure(database, True))
        try:
            if not MIGRATION:
                schemas = ['inbox_schema.sql', 'bridge_schema.sql']
                schemas += ['review_guard.sql'] if REVIEW_GUARD else []
                schemas += ['connections_schema.sql'] if COLLECTION_API else []
                schemas += ['intake_schema.sql'] if INTAKE else []
                schemas += ['issuance_schema.sql'] if ISSUANCE else []
                schemas += ['publication_schema.sql'] if PUBLICATION else []
                schemas += ['delivery_schema.sql'] if DELIVERY else []
                schemas += ['discovery_schema.sql'] if DISCOVERY else []
                schemas += ['job_schema.sql'] if JOBS else []
                for name in schemas:
                    await conn.execute((ROOT / 'backend/app/modules/field_collection' / name).read_text())
                if REVIEW_GUARD:
                    await conn.execute('GRANT EXECUTE ON FUNCTION fc_inbox.guard_receipt_review() TO if_inbox_app')
            await conn.execute('''GRANT USAGE ON SCHEMA public TO if_inbox_app;
                GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO if_inbox_app;
                GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO if_inbox_app;''')
            if not MIGRATION:
                await conn.execute('''GRANT USAGE ON SCHEMA fc_inbox TO if_inbox_app;
                    GRANT SELECT,INSERT ON ALL TABLES IN SCHEMA fc_inbox TO if_inbox_app;
                    GRANT UPDATE (status,issues,updated_at) ON fc_inbox.receipts TO if_inbox_app;
                    GRANT UPDATE (active) ON fc_inbox.work_items TO if_inbox_app;''')
            if COLLECTION_API and not MIGRATION:
                await conn.execute('GRANT UPDATE (active) ON fc_inbox.connections TO if_inbox_app')
            if DISCOVERY and not MIGRATION:
                await conn.execute('GRANT UPDATE (version,cycle,cursor,updated_at) ON fc_inbox.discovery_checkpoints TO if_inbox_app')
            if JOBS and not MIGRATION:
                await conn.execute('''GRANT UPDATE (state,page_id,revision,claims,steps,failures,code,
                    lease_token,lease_until,next_attempt_at,updated_at) ON fc_inbox.discovery_jobs TO if_inbox_app''')
            if MIGRATION:
                values = json.loads((PRIVATE / 'credentials.json').read_text())
                if 'raw_password' not in values:
                    values['raw_password'] = secrets.token_urlsafe(32)
                    (PRIVATE / 'credentials.json').write_text(json.dumps(values))
                if not await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname='if_inbox_raw'"):
                    await conn.execute("CREATE ROLE if_inbox_raw LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '"
                                       + values['raw_password'].replace("'", "''") + "'")
        finally:
            await conn.close()
        import main  # noqa: F401 -- registers existing ORM models; no lifespan/startup is run
        from app.core.database import SystemSessionLocal
        from scripts import seed_fttx_reference as ref
        async with SystemSessionLocal() as db:
            await ref.build(db)
            await db.commit()
        from app.core.database import engine, system_engine
        await engine.dispose()
        if system_engine is not engine:
            await system_engine.dispose()
    asyncio.run(extend())
    if APPLICATION:
        command.upgrade(configuration, 'head')
        async def explicit_role_binding():
            from app.modules.field_collection.install_roles import bind_roles
            from sqlalchemy import text
            from sqlalchemy.ext.asyncio import create_async_engine
            engine = create_async_engine(os.environ['DATABASE_URL'])
            try:
                async with engine.begin() as db:
                    core = await db.scalar(text("SELECT has_table_privilege('opsyn_app','fc_inbox.dispatches','SELECT')"))
                    raw = await db.scalar(text("SELECT has_table_privilege('if_inbox_raw','fc_inbox.receipts','INSERT')"))
                    if not core or raw:
                        raise RuntimeError('Secure schema-only/core-review grants were not preserved.')
                    revision = await db.run_sync(lambda sync: bind_roles(sync, 'if_inbox_app', 'if_inbox_raw'))
                    (EVIDENCE / 'installation.json').write_text(json.dumps({'default_graph_head': revision,
                        'core_review_access_before_activation': bool(core), 'raw_write_before_activation': bool(raw),
                        'explicit_restricted_roles_bound': True, 'immutable_v0001_rewritten': False}, indent=2))
            finally:
                await engine.dispose()
        asyncio.run(explicit_role_binding())
    elif STARTUP:
        command.upgrade(configuration, 'if_collection_0001')
    elif MIGRATION:
        migration_checks(configuration, database)


def migration_checks(configuration, database):
    sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
    contract_tests = ROOT / 'backend/contract_tests/field_collection'
    if contract_tests.is_dir():
        sys.path.insert(0, str(contract_tests))
    from test_field_collection_migrations_db import SchemaMigrationJourney
    values = json.loads((PRIVATE / 'credentials.json').read_text())
    owner = configure(database, True)
    SchemaMigrationJourney.configuration = configuration
    SchemaMigrationJourney.database = database
    SchemaMigrationJourney.owner_args = owner
    SchemaMigrationJourney.app_args = {**owner, 'user': 'if_inbox_app', 'password': values['app_password']}
    SchemaMigrationJourney.raw_args = {**owner, 'user': 'if_inbox_raw', 'password': values['raw_password']}
    def run(suite, name):
        with (EVIDENCE / (name + '.txt')).open('w', encoding='utf-8', buffering=1) as stream:
            result = unittest.TextTestRunner(stream=stream, verbosity=2, failfast=True).run(suite)
        (EVIDENCE / (name + '-counts.json')).write_text(json.dumps({
            'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
            'skipped': len(result.skipped), 'python': sys.version}, indent=2))
        return result
    full = run(unittest.defaultTestLoader.loadTestsFromTestCase(SchemaMigrationJourney), 'schema-tests')
    if not full.wasSuccessful() or full.skipped:
        raise RuntimeError('Migration behavioral suite failed; read isolated schema evidence.')
    probe = SchemaMigrationJourney('test_03_cross_tenant_actor_fk_and_rls')
    probe.query('ALTER TABLE fc_inbox.connections DROP CONSTRAINT if_fc_connections_created_by_tenant')
    try:
        red = run(SchemaMigrationJourney('test_03_cross_tenant_actor_fk_and_rls'), 'actor-fk-red')
    finally:
        probe.query('''ALTER TABLE fc_inbox.connections ADD CONSTRAINT if_fc_connections_created_by_tenant
            FOREIGN KEY (tenant_id,created_by) REFERENCES public.users (tenant_id,id)''')
    if (len(red.failures) != 1 or red.errors or red.skipped
            or 'ForeignKeyViolationError not raised' not in red.failures[0][1]):
        raise RuntimeError('Actor FK negative proof did not detect the intended bypass.')
    restored = run(SchemaMigrationJourney('test_03_cross_tenant_actor_fk_and_rls'), 'actor-fk-restored')
    if not restored.wasSuccessful() or restored.skipped:
        raise RuntimeError('Actor FK restored proof failed.')
    inspection = {
        'revision': probe.stamp(), 'candidate_parent': '0129', 'shared_graph_modified': False,
        'rls': probe.query('''SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='fc_inbox' AND c.relkind='r' ORDER BY 1'''),
        'actor_fks': probe.query('''SELECT c.relname,k.conname,pg_get_constraintdef(k.oid) FROM pg_constraint k
            JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='fc_inbox' AND k.conname LIKE 'if_fc_%_tenant' ORDER BY 1,2'''),
        'distinct_runtime_roles': [SchemaMigrationJourney.app_args['user'], SchemaMigrationJourney.raw_args['user']],
    }
    (EVIDENCE / 'schema-inspection.json').write_text(json.dumps(inspection, indent=2))


def run_tests(database, mode='--test'):
    configure(database, False)
    attach_module()
    import main
    sys.path.insert(sys.path.index(str(SOURCE)) + 1, str(ROOT / 'backend'))
    sys.path.insert(0, str(ROOT / 'backend/tests/unit'))
    sys.path.insert(0, str(ROOT / 'backend/tests/integration'))
    contract_tests = ROOT / 'backend/contract_tests/field_collection'
    if contract_tests.is_dir():
        sys.path.insert(0, str(contract_tests))
    mutation = contextlib.nullcontext()
    if mode == '--application-role-probe':
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_application_db.ApplicationRoleJourney.test_core_role_guard_access_and_explicit_binding_reject_unsafe_roles')
        name = 'application-role-probe'
    elif mode in ('--application-red', '--application-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_application_db.ApplicationReviewJourney.test_disabled_collection_keeps_real_host_generic_receipt_guard')
        name = mode.lstrip('-')
        if mode == '--application-red':
            import main
            mutation = patch.object(main, 'register_review_guard_handler', lambda app: None)
    elif mode in ('--credentials-red', '--credentials-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_credentials.CredentialRotationJourney.test_each_adapter_uses_current_token_and_fixed_scope')
        name = mode.lstrip('-')
        if mode == '--credentials-red':
            from app.modules.field_collection.connections import CollectionRuntime
            async def stale_config(self, profile):
                return profile.config
            mutation = patch.object(CollectionRuntime, '_credential', stale_config)
    elif mode in ('--resources-red', '--resources-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_validator_resources.ValidatorResourceJourney.test_cancel_reaps_owned_child_and_removes_private_files')
        name = mode.lstrip('-')
        if mode == '--resources-red':
            from app.modules.field_collection.validator_runtime import ValidatorRunner
            async def missing_cleanup(*args):
                pass
            mutation = patch.object(ValidatorRunner, '_stop', missing_cleanup)
    elif mode in ('--startup-policy-red', '--startup-policy-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_startup_db.StartupJourney.test_extra_permissive_policy_refuses_startup_and_recovers')
        name = mode.lstrip('-')
        if mode == '--startup-policy-red':
            from app.modules.field_collection import readiness
            mutation = patch.object(readiness, '_verify_policies', lambda *args: None)
    elif mode in ('--job-red', '--job-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_jobs_db.JobJourney.test_cancel_during_capture_rolls_back_progress_but_retains_raw')
        name = mode.lstrip('-')
        if mode == '--job-red':
            from app.modules.field_collection import jobs
            async def missing_fence(*args):
                pass
            mutation = patch.object(jobs, '_fence', missing_fence)
    elif mode in ('--discovery-red', '--discovery-restored'):
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_discovery_db.DiscoveryJourney.'
            'test_ready_receipt_later_conflict_is_rechecked_and_new_revision_recovers')
        name = mode.lstrip('-')
        if mode == '--discovery-red':
            from app.modules.field_collection import discovery
            from sqlalchemy import text
            async def stale_ready_count(db, page):
                return await db.scalar(text('''SELECT count(*) FROM fc_inbox.discovery_attempts
                    WHERE tenant_id=:t AND page_id=:p AND ready'''), {'t': page['tenant_id'], 'p': page['id']})
            mutation = patch.object(discovery, '_processed', stale_ready_count)
    elif mode != '--test':
        suite = unittest.defaultTestLoader.loadTestsFromName(
            'test_field_collection_review_guard_db.ReviewGuardJourney.'
            'test_conflict_generic_acceptance_rolls_back_then_rejection_works')
        name = 'guard-red' if mode == '--guard-red' else 'guard-restored'
    else:
        if APPLICATION:
            names = [
                'test_field_collection_application_db.ApplicationJourney.test_actual_factory_publication_capture_review_and_public_create_compatibility',
                'test_field_collection_application_db.ApplicationJourney.test_actual_host_failure_retry_and_shutdown_do_not_duplicate_handlers_or_leak_children',
                'test_field_collection_application_db.ApplicationRoleJourney.test_core_role_guard_access_and_explicit_binding_reject_unsafe_roles',
                'test_field_collection_application_db.ApplicationReviewJourney.test_disabled_collection_keeps_real_host_generic_receipt_guard',
            ]
        elif CREDENTIALS:
            names = [
                'test_field_collection_credentials_db.CredentialJourney.test_rotation_failure_and_recovery_preserve_one_authorized_brief',
                'test_field_collection_credentials_db.CredentialJourney.test_deactivation_during_secret_resolution_and_unassigned_or_injected_requests',
                'test_field_collection_credentials_db.CredentialJourney.test_revoked_inflight_source_token_blocks_commit_then_new_operation_recovers',
                'test_field_collection_validator_resources_db.ResourcePublicationJourney.test_admission_failure_has_no_intent_and_retry_uses_real_validator',
                'test_field_collection_validator_resources_db.ResourcePublicationJourney.test_cancelled_http_and_shutdown_reap_children_without_intent',
                'test_field_collection_startup_db.StartupJourney.test_cancellation_concurrent_startup_restart_and_host_failure_close_resources',
                'test_field_collection_publication_db.PublicationJourney.test_validator_unavailable_rejection_and_export_policy_drift_do_not_publish',
                'test_field_collection_startup_db.ManagedPublicationJourney.test_managed_real_validator_publication_issue_capture_review',
            ]
        elif RESOURCES:
            names = [
                'test_field_collection_validator_resources_db.ResourcePublicationJourney.test_admission_failure_has_no_intent_and_retry_uses_real_validator',
                'test_field_collection_validator_resources_db.ResourcePublicationJourney.test_cancelled_http_and_shutdown_reap_children_without_intent',
                'test_field_collection_startup_db.StartupJourney.test_cancellation_concurrent_startup_restart_and_host_failure_close_resources',
                'test_field_collection_startup_db.StartupJourney.test_close_timeout_terminates_only_owned_inbox_pool',
                'test_field_collection_publication_db.PublicationJourney.test_validator_unavailable_rejection_and_export_policy_drift_do_not_publish',
                'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                'test_field_collection_startup_db.ManagedPublicationJourney.test_managed_real_validator_publication_issue_capture_review',
            ]
        elif STARTUP:
            from test_field_collection_startup_db import StartupJourney
            module = 'test_field_collection_startup_db.StartupJourney'
            critical = ('test_managed_asgi_job_capture_separate_review_and_shutdown',
                        'test_extra_permissive_policy_refuses_startup_and_recovers',
                        'test_schema_guard_and_tenant_reference_drift_refuse_startup')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(StartupJourney)
                      if name not in critical]
            names += [
                'test_field_collection_jobs_db.JobJourney.test_job_event_failure_rolls_back_checkpoint_then_lease_retries',
                'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                'test_field_collection_startup_db.ManagedPublicationJourney.test_managed_real_validator_publication_issue_capture_review',
            ]
        elif MIGRATION:
            names = [
                'test_field_collection_jobs_db.JobJourney.test_job_prepare_capture_and_separate_review',
                'test_field_collection_jobs_db.JobJourney.test_cancel_during_capture_rolls_back_progress_but_retains_raw',
                'test_field_collection_jobs_db.JobJourney.test_job_event_failure_rolls_back_checkpoint_then_lease_retries',
                'test_field_collection_jobs_db.JobJourney.test_current_authority_strict_contracts_rls_and_immutable_audit',
                'test_field_collection_jobs_db.JobJourney.test_exclusive_claim_expired_lease_and_duplicate_step_fencing',
                'test_field_collection_jobs_db.JobJourney.test_pending_media_job_retries_same_saved_page_and_repairs',
                'test_field_collection_discovery_db.DiscoveryJourney.test_raw_commit_then_checkpoint_failure_is_recoverable',
                'test_field_collection_review_guard_db.ReviewGuardJourney.test_conflict_generic_acceptance_rolls_back_then_rejection_works',
                'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                'test_field_collection_publication_db.PublicationJourney.test_real_validator_prepare_publish_issue_capture_and_review',
            ]
        elif JOBS:
            from test_field_collection_jobs_db import JobJourney
            module = 'test_field_collection_jobs_db.JobJourney'
            critical = ('test_job_prepare_capture_and_separate_review',
                        'test_cancel_during_capture_rolls_back_progress_but_retains_raw',
                        'test_job_event_failure_rolls_back_checkpoint_then_lease_retries')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(JobJourney)
                      if name not in critical]
            names += ['test_field_collection_discovery_db.DiscoveryJourney.test_raw_commit_then_checkpoint_failure_is_recoverable',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize']
        elif DISCOVERY:
            from test_field_collection_discovery_db import DiscoveryJourney
            module = 'test_field_collection_discovery_db.DiscoveryJourney'
            critical = ('test_discover_capture_checkpoint_and_existing_review',
                        'test_ready_receipt_later_conflict_is_rechecked_and_new_revision_recovers',
                        'test_raw_commit_then_checkpoint_failure_is_recoverable',
                        'test_concurrent_prepare_and_capture_advance_once')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(DiscoveryJourney)
                      if name not in critical]
            names += ['test_field_collection_delivery_db.DeliveryJourney.test_manual_assignment_brief_capture_forward_and_separate_review',
                      'test_field_collection_intake_db.IntakeJourney.test_raw_commit_before_link_failure_is_recoverable_without_ack',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize']
        elif DELIVERY:
            from test_field_collection_delivery_db import DeliveryJourney
            module = 'test_field_collection_delivery_db.DeliveryJourney'
            critical = ('test_manual_assignment_brief_capture_forward_and_separate_review',
                        'test_concurrent_delivery_retry_records_one_packet')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(DeliveryJourney)
                      if name not in critical]
            names += ['test_field_collection_publication_db.PublicationJourney.test_real_validator_prepare_publish_issue_capture_and_review',
                      'test_field_collection_intake_db.IntakeJourney.test_concurrent_capture_requests_link_one_receipt',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize']
        elif PUBLICATION:
            from test_field_collection_publication_db import PublicationJourney
            module = 'test_field_collection_publication_db.PublicationJourney'
            critical = ('test_real_validator_prepare_publish_issue_capture_and_review',
                        'test_remote_success_local_failure_recovers_without_second_create',
                        'test_concurrent_prepare_and_publish_produce_one_intent_and_confirmation')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(PublicationJourney)
                      if name not in critical]
            names += ['test_field_collection_issuance_db.IssuanceJourney.test_concurrent_issuance_replay_is_single_and_different_payload_conflicts',
                      'test_field_collection_intake_db.IntakeJourney.test_concurrent_capture_requests_link_one_receipt',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize']
        elif ISSUANCE:
            from test_field_collection_issuance_db import IssuanceJourney
            module = 'test_field_collection_issuance_db.IssuanceJourney'
            critical = ('test_issued_assignment_capture_forward_and_separate_review',
                        'test_concurrent_issuance_replay_is_single_and_different_payload_conflicts')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(IssuanceJourney)
                      if name not in critical]
            names += ['test_field_collection_intake_db.IntakeJourney.test_binding_contract_requires_reviewer_required_reference_and_exact_artifact',
                      'test_field_collection_intake_db.IntakeJourney.test_concurrent_capture_requests_link_one_receipt',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                      'test_field_collection_bridge_db.BridgeDatabaseJourney.test_failed_evidence_upload_rolls_back_submission_and_link']
        elif INTAKE:
            from test_field_collection_intake_db import IntakeJourney
            module = 'test_field_collection_intake_db.IntakeJourney'
            critical = ('test_capture_pending_status_forward_replay_and_existing_review',
                        'test_concurrent_capture_requests_link_one_receipt')
            names = [f'{module}.{name}' for name in critical]
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(IntakeJourney)
                      if name not in critical]
            names += ['test_field_collection_api_db.CollectionApiJourney.test_assigned_metadata_forward_replay_and_review_with_transfer_disabled',
                      'test_field_collection_api_db.CollectionApiJourney.test_connection_disabled_during_provider_wait_rolls_back_forward',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                      'test_field_collection_bridge_db.BridgeDatabaseJourney.test_failed_evidence_upload_rolls_back_submission_and_link']
        elif COLLECTION_API:
            from test_field_collection_api_db import CollectionApiJourney
            module = 'test_field_collection_api_db.CollectionApiJourney'
            critical = ('test_assigned_metadata_forward_replay_and_review_with_transfer_disabled',
                        'test_connection_disabled_during_provider_wait_rolls_back_forward')
            names = [f'{module}.{name}' for name in critical]
            names += ['test_field_collection_review_guard_db.ReviewGuardJourney.test_generic_and_wrapper_reviews_serialize',
                      'test_field_collection_review_guard_db.ReviewGuardJourney.test_review_and_different_forward_serialize_on_existing_design_lock']
            names += [f'{module}.{name}' for name in unittest.defaultTestLoader.getTestCaseNames(CollectionApiJourney)
                      if name not in critical]
            names += ['test_field_collection_bridge_db.BridgeDatabaseJourney.test_failed_evidence_upload_rolls_back_submission_and_link',
                      'test_field_collection_bridge_db.BridgeDatabaseJourney.test_stale_work_item_is_blocked_before_submission']
        elif REVIEW_GUARD:
            critical = ('test_generic_and_wrapper_reviews_serialize',
                        'test_review_and_different_forward_serialize_on_existing_design_lock')
            module = 'test_field_collection_review_guard_db'
            from test_field_collection_review_guard_db import ReviewGuardJourney
            remaining = [name for name in unittest.defaultTestLoader.getTestCaseNames(ReviewGuardJourney)
                         if name not in critical]
            names = [f'{module}.ReviewGuardJourney.{name}' for name in critical]
            names += ['test_field_collection_bridge_db']
            names += [f'{module}.ReviewGuardJourney.{name}' for name in remaining]
        else:
            names = ['test_field_collection_bridge_db']
        suite = unittest.defaultTestLoader.loadTestsFromNames(names)
        name = 'tests'
    with mutation, (EVIDENCE / f'{name}.txt').open('w', encoding='utf-8', buffering=1) as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2, failfast=True).run(suite)
    print((EVIDENCE / f'{name}.txt').read_text())
    (EVIDENCE / ('test-counts.json' if mode == '--test' else f'{name}-counts.json')).write_text(json.dumps(
        {'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
         'skipped': len(result.skipped), 'python': sys.version}, indent=2))
    if mode == '--guard-red':
        intended = len(result.failures) == 1 and '200 != 409' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--discovery-red':
        intended = len(result.failures) == 1 and '1 != 0' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--job-red':
        intended = len(result.failures) == 1 and '200 != 409' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--application-red':
        intended = len(result.failures) == 1 and '500 != 409' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--credentials-red':
        intended = len(result.failures) == 1 and 'New adapter reused stale startup token' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--resources-red':
        intended = len(result.failures) == 1 and 'Owned validator child was not reaped' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    if mode == '--startup-policy-red':
        intended = len(result.failures) == 1 and 'InstallationError not raised' in result.failures[0][1]
        return 0 if intended and not result.errors and not result.skipped else 1
    return 0 if result.wasSuccessful() and not result.skipped else 1


async def toggle_guard(database, enabled):
    conn = await asyncpg.connect(**configure(database, True))
    try:
        action = 'ENABLE' if enabled else 'DISABLE'
        await conn.execute(f'ALTER TABLE public.field_submissions {action} TRIGGER if_receipt_review_guard')
    finally:
        await conn.close()


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 3:
        mode, database = sys.argv[1:]
        if not re.fullmatch(r'if_bridge_[0-9a-f]{16}', database):
            raise RuntimeError('Refusing a non-generated bridge test database.')
        if mode == '--bootstrap':
            bootstrap(database)
            return 0
        if mode in ('--test', '--guard-red', '--guard-restored', '--discovery-red', '--discovery-restored', '--job-red', '--job-restored',
                    '--startup-policy-red', '--startup-policy-restored', '--resources-red', '--resources-restored',
                    '--credentials-red', '--credentials-restored', '--application-red', '--application-restored',
                    '--application-role-probe'):
            return run_tests(database, mode)
        raise RuntimeError('Unknown bridge runner mode.')
    before = source_hashes()
    manifest_path = (EVIDENCE / 'source-snapshot.json' if APPLICATION else EVIDENCE_ROOT / 'IF-4B.10/source-snapshot.json' if STARTUP
                     else EVIDENCE / 'source-snapshot.json' if MIGRATION else EVIDENCE_ROOT / 'IF-4B/source-snapshot.json')
    manifest = json.loads(manifest_path.read_text())
    if before != manifest['files']:
        raise RuntimeError('Snapshot does not match its captured provenance manifest.')
    (EVIDENCE / 'source-before.json').write_text(json.dumps(before, indent=2))
    database = 'if_bridge_' + uuid4().hex[:16]
    asyncio.run(create_database(database))
    modes = (('--bootstrap', '--application-red', '--application-restored', '--test') if APPLICATION else
             ('--bootstrap', '--credentials-red', '--credentials-restored', '--test') if CREDENTIALS else
             ('--bootstrap', '--resources-red', '--resources-restored', '--test') if RESOURCES else
             ('--bootstrap', '--startup-policy-red', '--startup-policy-restored', '--test') if STARTUP else
             ('--bootstrap', '--guard-red', '--guard-restored', '--test') if REVIEW_GUARD and not COLLECTION_API
             else ('--bootstrap', '--test'))
    for mode in modes:
        if mode == '--guard-red':
            asyncio.run(toggle_guard(database, False))
        try:
            result = subprocess.run([sys.executable, str(Path(__file__)), mode, database], cwd=ROOT,
                                    capture_output=True, text=True, errors='replace', check=False)
        finally:
            if mode == '--guard-red':
                asyncio.run(toggle_guard(database, True))
        values = json.loads((PRIVATE / 'credentials.json').read_text())
        output = result.stdout + result.stderr
        for secret in values.values():
            output = output.replace(secret, '[REDACTED]')
        # Bootstrap seed/migration output stays private; no raw credentials in evidence.
        if mode == '--bootstrap':
            (PRIVATE / 'bridge-bootstrap.log').write_text(output)
        else:
            # Keep lengthy fixture/debug output private; exported test logs and
            # counts provide the behavioral evidence without noisy raw traces.
            (PRIVATE / f'bridge-{mode.lstrip("-")}.log').write_text(output)
            name = 'tests' if mode == '--test' else mode.lstrip('-')
            test_log = EVIDENCE / f'{name}.txt'
            if test_log.exists():
                print(test_log.read_text())
        if result.returncode:
            print(f'Bridge {mode} failed (details in private bootstrap log or test evidence).')
            return result.returncode
    after = source_hashes()
    (EVIDENCE / 'source-after.json').write_text(json.dumps(after, indent=2))
    if before != after:
        raise RuntimeError('Frozen lifecycle source changed during verification; evidence is invalid.')
    summary = {'source_files_hashed': len(before), 'source_unchanged_during_run': True,
               'source_is_frozen_uncommitted_main_snapshot': True, 'database': database,
               'shared_source_modified': APPLICATION, 'app_route_registered': APPLICATION,
               'receipt_guard_staged_in_test_db': REVIEW_GUARD,
               'guard_negative_and_restored': REVIEW_GUARD and not COLLECTION_API,
               'collection_api_in_isolated_test_app': COLLECTION_API,
               'assigned_intake_in_isolated_test_app': INTAKE,
               'work_issuance_in_isolated_test_app': ISSUANCE,
               'publication_in_isolated_test_app': PUBLICATION,
               'manual_assignment_delivery_in_isolated_test_app': DELIVERY,
               'checkpointed_discovery_in_isolated_test_app': DISCOVERY,
               'authenticated_discovery_jobs_in_isolated_test_app': JOBS,
               'owned_alembic_candidate_installed_in_test_db': MIGRATION,
               'managed_startup_in_isolated_test_app': STARTUP,
               'bounded_validator_resources_in_isolated_test_app': RESOURCES,
               'approved_reference_rotation_in_isolated_test_app': CREDENTIALS,
               'actual_shared_factory_verified': APPLICATION,
               'development_stack_migrated': False, 'production_rollout': False,
               'migration_round_trips_rerun': MIGRATION and not STARTUP,
               'lifecycle_snapshot_head': manifest.get('expected_head', '0127')}
    (EVIDENCE / 'summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
