# ============================================================
# OPSYN — tests/unit/test_boq_numbering.py
# Chunk 2.6, pure: the master / child numbering rule (boq_numbering),
# shared by submission and by migration 0119's backfill.
# ============================================================

import datetime

from app.modules.design.boq_numbering import Event, backfill, boq_number, next_number, project_prefix


def t(h):
    return datetime.datetime(2026, 11, 7, h, tzinfo=datetime.timezone.utc)


def test_the_project_number_or_a_short_id():
    assert project_prefix("PRJ-2026-0001", "x") == "PRJ-2026-0001"
    assert project_prefix(None, "0a000000-0000-4000-8000-0000000000a1") == "PRJ-0A000000"
    assert project_prefix("  ", "abcdef12-3456") == "PRJ-ABCDEF12"


def test_master_until_something_is_approved_then_children():
    assert next_number("PRJ-1", None, None).number == "PRJ-1-MBOQ-0001"
    first = next_number("PRJ-1", 1, "b1")
    assert (first.role, first.number, first.parent) == ("child", "PRJ-1-BOQ-0002", "b1")
    assert boq_number("PRJ-1", "child", 12) == "PRJ-1-BOQ-0012"


def test_backfill_follows_the_rule_in_submission_order():
    events = [
        Event("r1", t(8), None),        # rejected: nothing approved yet -> master
        Event("r2", t(9), t(10)),       # submitted before any approval -> master too; approved at 10
        Event("r3", t(11), t(12)),      # after r2's approval -> child of r2; approved at 12
        Event("r4", t(13), None),       # child of the chain head r3
        Event("r5", t(9, ), None),      # same time as r2: ordered by id after it, still before any approval
    ]
    got = backfill("PRJ-X", events)
    assert [(k, got[k].number, got[k].parent) for k in ("r1", "r2", "r5", "r3", "r4")] == [
        ("r1", "PRJ-X-MBOQ-0001", None), ("r2", "PRJ-X-MBOQ-0002", None), ("r5", "PRJ-X-MBOQ-0003", None),
        ("r3", "PRJ-X-BOQ-0004", "r2"), ("r4", "PRJ-X-BOQ-0005", "r3")]
    assert sorted(n.seq for n in got.values()) == [1, 2, 3, 4, 5]                       # one sequence, no gaps, no reuse
