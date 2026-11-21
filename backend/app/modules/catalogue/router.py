# ============================================================
# OPSYN CATALOGUE ROUTER — app/modules/catalogue/router.py
# Chunk 2.3. Reads: network.view (BOQ preparers need them). Writes:
# catalogue.manage, which the admin grants (DC-20).
#   GET    /catalogue/access                   {can_manage} for the UI
#   GET    /catalogue/feature-types            what templates/mappings can link to
#   GET    /catalogue/products?q=&include_inactive=&category=
#   POST   /catalogue/products
#   PATCH  /catalogue/products/{id}            (is_active=false to retire one)
#   DELETE /catalogue/products/{id}           admin only; unused products
#   GET    /catalogue/templates?include_inactive=
#   GET    /catalogue/templates/{id}           with its items
#   POST   /catalogue/templates                name, feature link, items
#   PATCH  /catalogue/templates/{id}           fields and/or the full items list
#   GET    /catalogue/mappings
#   POST   /catalogue/mappings
#   DELETE /catalogue/mappings/{id}
#   GET    /catalogue/length-classes
#   POST   /catalogue/length-classes
#   DELETE /catalogue/length-classes/{id}
# ============================================================

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies.permissions import check_permission
from app.dependencies.auth import require_admin
from app.modules.catalogue import service
from app.modules.staff.models import User

router = APIRouter()
VIEW, MANAGE = check_permission("network.view"), check_permission("catalogue.manage")


def _ok(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data}


@router.get("/catalogue/feature-types")
async def feature_types(caller: User = Depends(VIEW)):
    return _ok(service.feature_types())


@router.get("/catalogue/access")
async def access(db: AsyncSession = Depends(get_db), caller: User = Depends(VIEW)):
    """Whether the caller may change the catalogue (a UI hint; every write is checked again)."""
    from app.modules.approval.service import can
    return _ok({"can_manage": await can(db, caller, "catalogue.manage"),
                "can_delete": bool(caller.role and caller.role.level >= 5)})


@router.get("/catalogue/products")
async def list_products(q: str | None = Query(None), include_inactive: bool = Query(False),
                        category: str | None = Query(None), db: AsyncSession = Depends(get_db),
                        caller: User = Depends(VIEW)):
    return _ok(await service.list_products(db, caller.tenant_id, q, None if include_inactive else True, category))


@router.post("/catalogue/products", status_code=201)
async def create_product(body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(MANAGE)):
    return _ok(await service.create_product(db, caller.tenant_id, caller, body))


@router.patch("/catalogue/products/{product_id}")
async def update_product(product_id: str, body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(MANAGE)):
    product = await service.update_product(db, caller.tenant_id, caller, product_id, body)
    # Persist the edit and audit before the client refreshes the catalogue.
    await db.commit()
    return _ok(product)


@router.delete("/catalogue/products/{product_id}")
async def delete_product(product_id: str, db: AsyncSession = Depends(get_db),
                         caller: User = Depends(require_admin())):
    await service.delete_product(db, caller.tenant_id, caller, product_id)
    return _ok({"deleted": product_id})


@router.get("/catalogue/templates")
async def list_templates(include_inactive: bool = Query(False), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(VIEW)):
    return _ok(await service.list_templates(db, caller.tenant_id, None if include_inactive else True))


@router.get("/catalogue/templates/{template_id}")
async def get_template(template_id: str, db: AsyncSession = Depends(get_db), caller: User = Depends(VIEW)):
    return _ok(await service.get_template(db, caller.tenant_id, template_id))


@router.post("/catalogue/templates", status_code=201)
async def create_template(body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(MANAGE)):
    return _ok(await service.create_template(db, caller.tenant_id, caller, body))


@router.patch("/catalogue/templates/{template_id}")
async def update_template(template_id: str, body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                          caller: User = Depends(MANAGE)):
    return _ok(await service.update_template(db, caller.tenant_id, caller, template_id, body))


@router.get("/catalogue/mappings")
async def list_mappings(db: AsyncSession = Depends(get_db), caller: User = Depends(VIEW)):
    return _ok(await service.list_mappings(db, caller.tenant_id))


@router.post("/catalogue/mappings", status_code=201)
async def create_mapping(body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                         caller: User = Depends(MANAGE)):
    return _ok(await service.create_mapping(db, caller.tenant_id, caller, body))


@router.delete("/catalogue/mappings/{mapping_id}")
async def delete_mapping(mapping_id: str, db: AsyncSession = Depends(get_db), caller: User = Depends(MANAGE)):
    await service.delete_mapping(db, caller.tenant_id, caller, mapping_id)
    return _ok({"deleted": mapping_id})


@router.get("/catalogue/length-classes")
async def list_length_classes(db: AsyncSession = Depends(get_db), caller: User = Depends(VIEW)):
    return _ok(await service.list_length_classes(db, caller.tenant_id))


@router.post("/catalogue/length-classes", status_code=201)
async def create_length_class(body: dict[str, Any] = Body(...), db: AsyncSession = Depends(get_db),
                              caller: User = Depends(MANAGE)):
    return _ok(await service.create_length_class(db, caller.tenant_id, caller, body))


@router.delete("/catalogue/length-classes/{class_id}")
async def delete_length_class(class_id: str, db: AsyncSession = Depends(get_db), caller: User = Depends(MANAGE)):
    await service.delete_length_class(db, caller.tenant_id, caller, class_id)
    return _ok({"deleted": class_id})
