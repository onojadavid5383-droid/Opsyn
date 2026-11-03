#!/usr/bin/env python3
# ============================================================
# OPSYN — scripts/create_platform_admin.py
# Bootstrap the first organisation and its Admin on a fresh install.
#
# Tenant registration is platform-admin only, and seed scripts refuse to
# run in production, so without this a new deployment has no way to get
# its first user. Unlike the seeds it is allowed in every environment: it
# needs shell access to the server and uses no published password.
#
#   docker compose -f docker-compose.prod.yml run --rm backend \
#       python -m scripts.create_platform_admin \
#       --org-name "Acme Fibre" --slug acme --email ops@acme.example \
#       --first-name Ada --last-name Ops
#
# The password is asked for twice at a hidden prompt (run with `-it`), or
# read from OPSYN_BOOTSTRAP_PASSWORD for automation -- never from argv,
# which ends up in shell history and process listings.
# Then add the printed id to PLATFORM_ADMIN_USER_IDS and restart.
# ============================================================

import argparse
import asyncio
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import HTTPException  # noqa: E402
from pydantic import TypeAdapter, EmailStr, ValidationError  # noqa: E402

import main  # noqa: E402,F401  -- registers every ORM model, as the server does;
             # without it User's relationship to Role cannot resolve
from app.core.database import SystemSessionLocal, system_engine  # noqa: E402
from app.modules.auth.router import RegisterTenantRequest  # noqa: E402
from app.modules.tenants.provisioning import provision_tenant  # noqa: E402

MIN_PASSWORD = 12


def _password() -> str:
    from_env = os.environ.get("OPSYN_BOOTSTRAP_PASSWORD")
    if from_env is not None:
        return from_env
    if not sys.stdin.isatty():
        sys.exit("No terminal for the password prompt: run with `-it`, or set OPSYN_BOOTSTRAP_PASSWORD.")
    first = getpass.getpass("Password for the new admin: ")
    if first != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    return first


async def _create(args: argparse.Namespace, password: str) -> None:
    try:
        async with SystemSessionLocal() as db:
            try:
                created = await provision_tenant(
                    db, org_name=args.org_name, slug=args.slug, first_name=args.first_name,
                    last_name=args.last_name, email=args.email, password=password,
                )
                await db.commit()
            except HTTPException as exc:
                sys.exit(f"Not created: {exc.detail}")
    finally:
        # Close pooled connections inside this event loop; a later
        # asyncio.run() in the same process must not inherit them.
        await system_engine.dispose()
    print(f"Created organisation '{created.tenant.name}' ({created.tenant.slug}) "
          f"and admin {created.admin.email}.")
    print(f"Admin user id: {created.admin.id}")
    print("To let this admin provision further organisations, add the id to "
          "PLATFORM_ADMIN_USER_IDS (a JSON array) and restart the backend.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__ or "Create the first platform admin.")
    for flag in ("--org-name", "--slug", "--email", "--first-name", "--last-name"):
        parser.add_argument(flag, required=True)
    args = parser.parse_args(argv)

    password = _password()
    if len(password) < MIN_PASSWORD:
        sys.exit(f"Password must be at least {MIN_PASSWORD} characters.")
    try:
        # Same validation as the API (slug format, email syntax).
        RegisterTenantRequest(org_name=args.org_name, slug=args.slug, first_name=args.first_name,
                              last_name=args.last_name, email=args.email, password=password)
        TypeAdapter(EmailStr).validate_python(args.email)
    except ValidationError as exc:
        sys.exit("Invalid input: " + "; ".join(e["msg"] for e in exc.errors()))
    args.slug = args.slug.lower().strip()

    asyncio.run(_create(args, password))


if __name__ == "__main__":
    main()
