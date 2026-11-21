# ============================================================
# OPSYN BOQ NUMBERING — app/modules/design/boq_numbering.py
#
# The master / child chain of a project's BOQs (chunk 2.6; DC-17, DC-19,
# DC-27). Pure, so the submission path and migration 0119's backfill apply
# exactly the same rule:
#
#   - one sequence per project, never reused
#   - a BOQ submitted while the project has NO approved BOQ yet is a
#     master:  {project}-MBOQ-{seq:04}
#   - otherwise it is a child of the project's latest approved BOQ (the
#     head of the chain):  {project}-BOQ-{seq:04}
#   - {project} is the project's ticket number (e.g. PRJ-2026-0001), or
#     PRJ- + the first 8 characters of the project id when it has none
# ============================================================

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


def project_prefix(ticket_number: str | None, project_id: Any) -> str:
    t = (ticket_number or "").strip()
    return t if t else "PRJ-" + str(project_id).replace("-", "")[:8].upper()


def package_number(prefix: str, seq: int) -> str:
    """A construction package (chunk 3.1, DC-9): {project}-PKG-000k, one sequence per project."""
    return f"{prefix}-PKG-{seq:04d}"


def boq_number(prefix: str, role: str, seq: int) -> str:
    return f"{prefix}-{'MBOQ' if role == 'master' else 'BOQ'}-{seq:04d}"


@dataclass(frozen=True)
class Numbered:
    role: str                 # master | child
    seq: int
    number: str
    parent: Any               # the parent BOQ's id (a child), else None


def next_number(prefix: str, last_seq: int | None, chain_head: Any) -> Numbered:
    """The number of the next BOQ submitted in a project. chain_head: the latest approved BOQ, or None."""
    seq = (last_seq or 0) + 1
    role = "child" if chain_head is not None else "master"
    return Numbered(role, seq, boq_number(prefix, role, seq), chain_head)


@dataclass(frozen=True)
class Event:
    """One BOQ of a project, for the backfill: its id, when it was submitted, and when (if ever) it was approved."""
    id: Any
    submitted_at: Any
    approved_at: Any


def backfill(prefix: str, events: Iterable[Event]) -> dict[Any, Numbered]:
    """Number a project's existing BOQs as if each had been submitted in order under the rule above."""
    out: dict[Any, Numbered] = {}
    ordered = sorted(events, key=lambda e: (e.submitted_at, str(e.id)))
    approved: list[Event] = []
    for n, e in enumerate(ordered, start=1):
        # the chain head at this submission: the latest approval that happened before it
        head = max((a for a in approved if a.approved_at is not None and a.approved_at <= e.submitted_at),
                   key=lambda a: a.approved_at, default=None)
        out[e.id] = next_number(prefix, n - 1, head.id if head else None)
        approved.append(e)
    return out
