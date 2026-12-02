from app.workers.celery_app import celery_app


@celery_app.task
def daily_health_task() -> str:
    return "worker-ok"


@celery_app.task
def validate_media_task(media_id: int) -> dict:
    # Extend this with ffprobe duration validation and image metadata extraction.
    return {"media_id": media_id, "status": "VALIDATED"}


@celery_app.task(name="app.workers.tasks.auto_forward_overdue_task")
def auto_forward_overdue_task() -> dict:
    from datetime import datetime, timezone
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.services.auto_forward import auto_forward_overdue
    if not settings.AUTO_FORWARD_ENABLED:
        return {"status": "disabled"}
    if not settings.AUTO_FORWARD_ACTIVATED_AT:
        return {"status": "not_configured", "message": "Activation timestamp required"}
    activated = datetime.fromisoformat(settings.AUTO_FORWARD_ACTIVATED_AT.replace("Z", "+00:00"))
    if activated.tzinfo is not None:
        activated = activated.astimezone(timezone.utc).replace(tzinfo=None)
    db = SessionLocal()
    try:
        return auto_forward_overdue(db, activated_at=activated)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.monthly_billing_cycle_task")
def monthly_billing_cycle_task() -> dict:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.core.database import SessionLocal
    from app.services.billing_cycle_service import ensure_cycle_for_fifth
    day = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    db = SessionLocal()
    try:
        return ensure_cycle_for_fifth(db, day, require_fifth=True)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
