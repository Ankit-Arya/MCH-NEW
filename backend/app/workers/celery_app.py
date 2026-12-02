from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "mch_inspection_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.timezone = "Asia/Kolkata"
from celery.schedules import crontab

celery_app.conf.beat_schedule = {
    "daily-health-task": {
        "task": "app.workers.tasks.daily_health_task",
        "schedule": 60 * 60 * 24,
    },
    "inspection-auto-forward": {
        "task": "app.workers.tasks.auto_forward_overdue_task",
        "schedule": 300,
    },
    "monthly-billing-cycle-fifth": {
        "task": "app.workers.tasks.monthly_billing_cycle_task",
        "schedule": crontab(day_of_month=5, hour=0, minute=30),
    }
}
