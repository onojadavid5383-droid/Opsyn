"""
Every scheduled task must be registered with the worker and every task module
must be scheduled if it is periodic. The export monitor existed but was in
neither list, so its hourly alerts and weekly digest never ran.
"""

from celery.schedules import crontab

from app.core.celery_app import celery_app


def _registered_names() -> set[str]:
    celery_app.loader.import_default_modules()
    return set(celery_app.tasks.keys())


def test_export_monitor_tasks_are_registered():
    names = _registered_names()
    assert "security.monitor_exports" in names
    assert "security.weekly_export_report" in names


def test_export_monitor_tasks_are_scheduled():
    by_task = {entry["task"]: entry["schedule"] for entry in celery_app.conf.beat_schedule.values()}
    assert by_task["security.monitor_exports"] == 3600.0
    weekly = by_task["security.weekly_export_report"]
    assert isinstance(weekly, crontab)
    assert weekly.day_of_week == {1}          # Monday
    assert (weekly.hour, weekly.minute) == ({6}, {0})


def test_every_scheduled_task_is_registered():
    names = _registered_names()
    missing = {e["task"] for e in celery_app.conf.beat_schedule.values()} - names
    assert not missing, f"beat schedules tasks no worker would load: {sorted(missing)}"


def test_tasks_never_use_the_apps_global_session_pool():
    """Each task invocation runs in its own asyncio.run() loop. The app's global
    pools are bound to the first one, so a second run in the same worker failed
    with "'NoneType' object has no attribute 'send'". Tasks use task_session()."""
    import pathlib
    import re
    tasks_dir = pathlib.Path(__file__).resolve().parents[2] / "app" / "tasks"
    offenders = [
        p.name for p in tasks_dir.glob("*.py")
        if p.name != "_db.py"
        and re.search(r"\b(AsyncSessionLocal|SystemSessionLocal|create_system_notification)\b",
                      p.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"use app.tasks._db.task_session() instead in: {offenders}"
