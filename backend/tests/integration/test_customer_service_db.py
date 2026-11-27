"""
CustomerService on the real database (coverage work).

Customer creation (payment request + audit), stage-scoped field values
(validation, role/department filtering, insert vs update audit), and the
payment-confirmation pipeline bootstrap: a matching department template when
one exists, the 5-stage fallback when not.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.modules.all_modules import Role
from app.modules.customers.models import (
    Customer, CustomerAuditLog, CustomerFieldValue, FieldDefinition, FieldVisibilityRule,
)
from app.modules.customers.service import CustomerService, _actor_label
from app.modules.forms.models import LegacyFormSchema
from app.modules.organisation.models import Department
from app.modules.projects.models import (
    PipelineTemplate, PipelineTemplateStage, Project, ProjectPipelineStage,
)
from app.modules.staff.models import StaffProfile, User
from app.modules.tenants.models import Tenant
from tests.integration.test_webhook_endpoints import db  # noqa: F401  (rolled-back session)

svc = CustomerService()


@pytest.fixture
async def w(db):
    tag = uuid.uuid4().hex[:8]
    t = Tenant(id=uuid.uuid4(), name=f"cs {tag}", slug=f"cs-{tag}",
               plan="starter", is_active=True, settings={})
    db.add(t)
    await db.flush()
    tech_role = Role(tenant_id=t.id, name="Technician", level=1, is_system_role=False)
    admin_role = Role(tenant_id=t.id, name="Admin", level=5, is_system_role=True)
    sales = Department(tenant_id=t.id, name=f"Sales {tag}")
    field = Department(tenant_id=t.id, name=f"Field {tag}")
    db.add_all([tech_role, admin_role, sales, field])
    await db.flush()

    async def person(name, role, dept):
        u = User(tenant_id=t.id, username=f"{name}-{tag}", email=f"{name}-{tag}@cs.test",
                 password_hash="x", role_id=role.id, is_active=True)
        db.add(u)
        await db.flush()
        db.add(StaffProfile(tenant_id=t.id, user_id=u.id, staff_code=f"{name[:4].upper()}-{tag}",
                            first_name=name.title(), last_name="Test", department_id=dept.id))
        await db.flush()
        return (await db.execute(select(User).options(
            selectinload(User.role), selectinload(User.staff_profile)).where(User.id == u.id))).scalar_one()

    tech = await person("tech", tech_role, field)
    admin = await person("admin", admin_role, sales)

    schema = LegacyFormSchema(tenant_id=t.id, context="customer", title="Customer intake")
    db.add(schema)
    await db.flush()

    def fd(key, ftype="text", stage=1, required=False, roles=None, owner=None, order=0, rules=None):
        f = FieldDefinition(tenant_id=t.id, form_schema_id=schema.id, key=key, label=key.title(),
                            field_type=ftype, is_required=required, visible_from_stage_order=stage,
                            roles_can_edit=roles or [], owner_department_id=owner, field_order=order,
                            validation_rules=rules)
        db.add(f)
        return f

    fields = {
        "address":  fd("address", order=1),
        "olt_port": fd("olt_port", "number", stage=1, roles=["technician"], owner=field.id, order=2),
        "contract": fd("contract", stage=1, roles=["sales_lead"], order=3),
        "survey":   fd("survey", stage=3, order=4),
        "sales_note": fd("sales_note", owner=sales.id, order=5),
    }
    await db.flush()
    db.add(FieldVisibilityRule(tenant_id=t.id, field_definition_id=fields["olt_port"].id,
                               stage_order=1, department_id=field.id, is_required_to_advance=True))
    await db.flush()
    return SimpleNamespace(db=db, tenant=t, sales=sales, field=field, tech=tech, admin=admin,
                           fields=fields)


async def _customer(w, dept=None):
    c, pr = await svc.create_customer(
        w.db, w.tenant.id, w.admin, "Ada", "Lovelace", "ada@example.com", "08012345678",
        "1 Marina", "sales", "EXT-1", (dept or w.field).id, amount=15000, currency="NGN")
    await w.db.flush()
    return c, pr


# ── Creation ──────────────────────────────────────────────────

async def test_create_customer_with_payment_request_and_audit(w):
    c, pr = await _customer(w)
    assert c.status == "pending" and c.created_by == w.admin.id
    assert pr.customer_id == c.id and pr.status == "pending" and pr.expires_at is not None
    # No payment provider configured: falls back without breaking the transaction.
    assert pr.payment_link == f"https://pay.opsyn.internal/pending/{pr.id}"
    audit = (await w.db.execute(select(CustomerAuditLog).where(
        CustomerAuditLog.customer_id == c.id))).scalars().all()
    assert [a.action for a in audit] == ["customer_created"]
    assert (await w.db.execute(select(func.count()).select_from(Customer).where(
        Customer.tenant_id == w.tenant.id))).scalar_one() == 1


def test_actor_label():
    assert _actor_label(None) == "System"
    assert _actor_label(SimpleNamespace(staff_profile=SimpleNamespace(full_name="A B"), username="ab")) == "A B"
    assert _actor_label(SimpleNamespace(staff_profile=None, username="ab")) == "ab"


# ── Field values ──────────────────────────────────────────────

async def test_visible_fields_filtered_by_stage_role_and_department(w):
    c, _ = await _customer(w)
    keys = [f["key"] for f in await svc.get_visible_fields(w.db, w.tenant.id, c.id, w.tech, 1)]
    # tech (Technician, Field dept): not 'contract' (sales_lead only), not 'survey' (stage 3),
    # not 'sales_note' (owned by Sales)
    assert keys == ["address", "olt_port"]
    olt = next(f for f in await svc.get_visible_fields(w.db, w.tenant.id, c.id, w.tech, 1)
               if f["key"] == "olt_port")
    assert olt["is_required_at_stage"] is True

    admin_keys = [f["key"] for f in await svc.get_visible_fields(w.db, w.tenant.id, c.id, w.admin, 3)]
    assert admin_keys == ["address", "olt_port", "contract", "survey", "sales_note"]


async def test_submit_field_values_inserts_then_updates_with_audit(w):
    c, _ = await _customer(w)
    errs = await svc.submit_field_values(w.db, w.tenant.id, c.id, w.tech, 1,
                                         {"address": "2 Marina", "olt_port": 7})
    assert errs == {}
    await w.db.flush()
    vals = {str(v.field_definition_id): v.value for v in (await w.db.execute(
        select(CustomerFieldValue).where(CustomerFieldValue.customer_id == c.id))).scalars().all()}
    assert vals[str(w.fields["olt_port"].id)] == "7"
    assert vals[str(w.fields["address"].id)] == "2 Marina"

    errs = await svc.submit_field_values(w.db, w.tenant.id, c.id, w.tech, 1, {"olt_port": 8})
    assert errs == {}
    await w.db.flush()
    actions = [a.action for a in (await w.db.execute(select(CustomerAuditLog).where(
        CustomerAuditLog.customer_id == c.id))).scalars().all()]
    assert actions.count("field_set") == 2 and actions.count("field_updated") == 1

    current = next(f for f in await svc.get_visible_fields(w.db, w.tenant.id, c.id, w.tech, 1)
                   if f["key"] == "olt_port")
    assert current["current_value"] == "8"


async def test_submit_field_values_validation_errors(w):
    c, _ = await _customer(w)
    errs = await svc.submit_field_values(w.db, w.tenant.id, c.id, w.tech, 1, {"olt_port": "abc"})
    assert "olt_port" in errs
    # a field the technician may not edit is unknown to them
    errs = await svc.submit_field_values(w.db, w.tenant.id, c.id, w.tech, 1, {"contract": "x"})
    assert errs


# ── Payment confirmation → pipeline ───────────────────────────

async def test_confirm_payment_seeds_fallback_pipeline(w):
    c, pr = await _customer(w)
    project = await svc.confirm_payment_and_create_pipeline(
        w.db, pr.id, w.tenant.id, "finance", {"amount_paid": 15000}, None)
    await w.db.flush()
    await w.db.refresh(c)
    assert pr.status == "paid" and c.status == "active"
    assert project.customer_id == c.id and project.pipeline_status == "active"
    stages = (await w.db.execute(select(ProjectPipelineStage).where(
        ProjectPipelineStage.project_id == project.id).order_by(ProjectPipelineStage.stage_order))).scalars().all()
    assert [s.stage_name for s in stages] == ["New", "Assigned", "In Progress", "Review", "Done"]
    assert stages[0].status == "active" and project.current_stage_id == stages[0].id


async def test_confirm_payment_uses_department_template(w):
    tmpl = PipelineTemplate(tenant_id=w.tenant.id, name="Install", is_active=True, created_by=w.admin.id)
    w.db.add(tmpl)
    await w.db.flush()
    w.db.add_all([
        PipelineTemplateStage(template_id=tmpl.id, stage_order=1, stage_name="Survey", department_id=w.field.id),
        PipelineTemplateStage(template_id=tmpl.id, stage_order=2, stage_name="Install", department_id=w.field.id),
    ])
    await w.db.flush()
    c, pr = await _customer(w)
    project = await svc.confirm_payment_and_create_pipeline(
        w.db, pr.id, w.tenant.id, "finance", {"amount_paid": 15000}, w.admin)
    await w.db.flush()
    stages = (await w.db.execute(select(ProjectPipelineStage).where(
        ProjectPipelineStage.project_id == project.id).order_by(ProjectPipelineStage.stage_order))).scalars().all()
    assert [s.stage_name for s in stages] == ["Survey", "Install"]


async def test_confirm_payment_unknown_request(w):
    with pytest.raises(ValueError, match="not found"):
        await svc.confirm_payment_and_create_pipeline(
            w.db, uuid.uuid4(), w.tenant.id, "finance", {"amount_paid": 1}, None)


async def test_confirm_payment_without_department_skips_pipeline(w):
    c, pr = await svc.create_customer(
        w.db, w.tenant.id, None, "No", "Dept", None, None, None, "sales", None, None, amount=10)
    await w.db.flush()
    project = await svc.confirm_payment_and_create_pipeline(
        w.db, pr.id, w.tenant.id, "finance", {"amount_paid": 10}, None)
    assert project.pipeline_status == "not_started"
    assert (await w.db.execute(select(func.count()).select_from(ProjectPipelineStage).where(
        ProjectPipelineStage.project_id == project.id))).scalar_one() == 0
    assert (await w.db.execute(select(func.count()).select_from(Project).where(
        Project.customer_id == c.id))).scalar_one() == 1
