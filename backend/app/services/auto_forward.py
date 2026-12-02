"""Auditable, race-safe and opt-in 48-hour stage escalation.

No GM approval is automated. Only LM->DGM and DGM->GM forwarding is allowed.
The prior stage's most recent entry in workflow history starts its clock.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, select, String, cast, func
from app.models.all_models import Inspection, InspectionStatus, InspectionWorkflowHistory
from app.services.audit_service import audit_log

logger = logging.getLogger(__name__)
AUTO_FORWARD_HOURS = 48
STAGES = {
    InspectionStatus.UNDER_LINE_MANAGER_REVIEW: (
        InspectionStatus.LINE_MANAGER_RECOMMENDED, 'AUTO_FORWARD_LM_TO_DGM', 'AM/Line Manager',
    ),
    InspectionStatus.LINE_MANAGER_RECOMMENDED: (
        InspectionStatus.GM_REVIEW_REQUIRED, 'AUTO_FORWARD_DGM_TO_GM', 'DGM',
    ),
}


def auto_forward_overdue(db: Session, *, now: datetime | None = None, activated_at: datetime | None = None, limit: int = 100) -> dict:
    """Process candidate rows with DB row locks. Run from a single scheduled task.

    activating_from prevents retroactive auto-forward when first enabling on UAT.
    Manual reviewers must also lock the same inspection row to avoid a race.
    """
    now = now or datetime.utcnow()
    deadline = now - timedelta(hours=AUTO_FORWARD_HOURS)
    # Filter on the *latest entry* into the currently active approval stage.
    # Filtering by submitted_at alone can starve other overdue records after the
    # first automatic LM->DGM forward. It also risks retroactively forwarding
    # inspections that were pending before the feature was enabled.
    latest_stage = (
        select(InspectionWorkflowHistory.created_at)
        .where(InspectionWorkflowHistory.inspection_id == Inspection.id)
        .where(InspectionWorkflowHistory.to_status == cast(Inspection.status, String()))
        .order_by(InspectionWorkflowHistory.created_at.desc(), InspectionWorkflowHistory.id.desc())
        .limit(1).correlate(Inspection).scalar_subquery()
    )
    entered = func.coalesce(latest_stage, Inspection.submitted_at)
    q = (
        db.query(Inspection)
        .filter(Inspection.status.in_(list(STAGES)), entered <= deadline)
    )
    if activated_at is not None:
        q = q.filter(entered >= activated_at)
    candidates = (
        q.order_by(entered.asc(), Inspection.id.asc())
        .with_for_update(skip_locked=True)
        .limit(limit)
        .all()
    )
    applied = []
    for inspection in candidates:
        target, action, stage = STAGES[inspection.status]
        history = (
            db.query(InspectionWorkflowHistory)
            .filter(InspectionWorkflowHistory.inspection_id == inspection.id,
                    InspectionWorkflowHistory.to_status == inspection.status.value)
            .order_by(InspectionWorkflowHistory.created_at.desc(), InspectionWorkflowHistory.id.desc())
            .first()
        )
        entered = history.created_at if history else (
            inspection.submitted_at if inspection.status == InspectionStatus.UNDER_LINE_MANAGER_REVIEW else None
        )
        if not entered or entered > deadline or (activated_at and entered < activated_at):
            continue
        old = inspection.status
        inspection.status = target
        remark = f'System auto-forwarded: {stage} did not act within {AUTO_FORWARD_HOURS} hours of receipt.'
        db.add(InspectionWorkflowHistory(
            inspection_id=inspection.id, from_status=old.value, to_status=target.value,
            action_by=None, action=action, remarks=remark,
        ))
        audit_log(db, actor=None, action=action, entity_type='Inspection', entity_id=inspection.id,
                  old_value={'status': old.value}, new_value={'status': target.value, 'reason': remark})
        applied.append(inspection.id)
    db.commit()
    return {'processed': len(candidates), 'forwarded': len(applied), 'inspection_ids': applied}
