# ============================================================
# OPSYN — app/modules/design/device_codes.py
# Chunk C.9: a device or cable a person adds to a design takes its
# project's abbreviation, like the auto run's tags: FAT-KKO-0001 for a
# project holding KKO, FAT-0001 (as before) for one without. Each tag has
# its own sequence in the tenant, counting live and retired codes too
# (network/codes.next_codes), so a reused abbreviation never repeats a code.
# ============================================================

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design
from app.modules.network.codes import next_codes
from app.modules.projects import abbreviation


async def next_code(db: AsyncSession, design: Design, kind: str, key: str) -> str:
    tag = await abbreviation.held(db, design.project_id)
    return (await next_codes(db, design.tenant_id, kind, key, tag=tag))[0]
