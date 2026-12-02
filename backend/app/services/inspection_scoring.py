"""One authoritative score calculation for entry previews, reports and KPI-6.

Only saved, non-deleted inspection entries count. For legacy inspections with no
entries the previously recorded attribute scores are used.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy.orm import Session
from app.models.all_models import Inspection, InspectionEntry, InspectionAttributeScore, InspectionType


def mean_percent(values) -> float | None:
    vals = [Decimal(str(x)) for x in values if x is not None]
    if not vals:
        return None
    return float((sum(vals) / len(vals)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def inspection_percent(db: Session, inspection_id: int) -> float | None:
    values = [row.grade_percentage for row in db.query(InspectionEntry.grade_percentage).filter(
        InspectionEntry.inspection_id == inspection_id, InspectionEntry.is_deleted.is_(False)
    ).all()]
    if values:
        return mean_percent(values)
    legacy = [row.grade_percentage for row in db.query(InspectionAttributeScore.grade_percentage).filter(
        InspectionAttributeScore.inspection_id == inspection_id
    ).all()]
    return mean_percent(legacy)


def is_emergency(inspection: Inspection) -> bool:
    info = inspection.device_info if isinstance(inspection.device_info, dict) else {}
    return info.get('emergency_inspection') is True


def monthly_weight_group(inspection: Inspection) -> str:
    """Emergency inspection takes the SM portion, independent of inspector role.

    This prevents EIT emergency inspections from being counted in both buckets.
    """
    if is_emergency(inspection):
        return 'SM'
    if inspection.inspection_type == InspectionType.SM_INSPECTION:
        return 'SM'
    if inspection.inspection_type == InspectionType.EIT_INSPECTION:
        return 'EIT'
    return 'OTHER'
