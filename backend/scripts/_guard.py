# ============================================================
# OPSYN SEED GUARD — scripts/_guard.py
# Seed scripts create accounts with published passwords and demo
# data. They may only ever run against a development or test
# database; anything else (production, staging, a typo) is refused.
# ============================================================

import sys

from app.core.config import settings

SEED_ENVIRONMENTS = {"development", "testing"}


def ensure_seed_allowed(script: str) -> None:
    if settings.ENVIRONMENT not in SEED_ENVIRONMENTS:
        sys.exit(
            f"Refusing to run {script}: ENVIRONMENT={settings.ENVIRONMENT!r}. Seed scripts "
            f"create accounts with published passwords and only run when ENVIRONMENT is "
            f"one of {sorted(SEED_ENVIRONMENTS)}."
        )
