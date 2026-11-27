# ============================================================
# OPSYN CELERY APP — app/core/celery_app.py
# Task queue for async email dispatch and notifications
# ============================================================

from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "opsyn",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.modules.notifications.service",
        "app.tasks.smartolt_polling",
        "app.tasks.sla_checker",
        "app.tasks.customer_notifications",
        "app.tasks.channel_dispatch",
        "app.tasks.infrastructure_sync",
        "app.tasks.capacity_monitor",
        "app.tasks.staff_efficiency",
        "app.tasks.task_reminders",
        "app.tasks.fttx_design_run",
        "app.tasks.metric_snapshots",
        "app.tasks.export_monitor",
        "app.tasks.handover_events",
        "app.tasks.fieldwork_grace",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=3600,
    # chunk 6.5 (DC-12, measured): an auto-design run is single-threaded CPU work that takes minutes (10,000
    # homepasses: about 6 min) and hundreds of MB. On the shared worker it held up every other task (handover
    # events, snapshots) for its whole run. Runs get their own queue and worker (docker-compose celery-design).
    task_routes={"fttx_designer.run_design": {"queue": "design_runs"}},
    beat_schedule={
        # field collection phase 9: reassignment grace windows that closed
        "expire-fieldwork-grace": {
            "task": "fieldwork.expire_grace",
            "schedule": 600.0,
        },
        "deliver-handover-events": {
            "task": "network.deliver_handover_events",
            "schedule": 30.0,
        },
        "poll-smartolt-alarms": {
            "task":     "smartolt.poll_alarms",
            "schedule": 60.0,
        },
        "check-sla-breaches": {
            "task":     "smartolt.check_sla_breaches",
            "schedule": 300.0,
        },
        # infrastructure.sync_smartolt_ports and infrastructure.check_capacity are retired (6.2): they wrote and read
        # the legacy port register. Monitoring of the live network is planned with the virtual cabinet (section 5).
        "score-staff-efficiency": {
            "task":     "staff.score_efficiency",
            "schedule": 3600.0,
        },
        "send-task-deadline-reminders": {
            "task":     "tasks.send_deadline_reminders",
            "schedule": 86400.0,
        },
        "capture-metric-snapshots": {
            "task":     "reports.capture_metric_snapshots",
            "schedule": 3600.0,
        },
        "monitor-export-anomalies": {
            "task":     "security.monitor_exports",
            "schedule": 3600.0,
        },
        # Cron rather than a 7-day interval: an interval restarts whenever beat
        # does, so the digest would drift away from a fixed weekday.
        "weekly-export-report": {
            "task":     "security.weekly_export_report",
            "schedule": crontab(day_of_week="mon", hour=6, minute=0),
        },
    },
)
