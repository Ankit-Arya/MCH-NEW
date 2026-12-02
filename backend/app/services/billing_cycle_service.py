"""Idempotent monthly billing-cycle register, processed on the fifth.

Evidence periods remain calendar months, matching the pre-existing seed and
KPI calculations. Processing runs on the following month's fifth.
"""
from calendar import monthrange
from datetime import date
from sqlalchemy.orm import Session
from app.models.all_models import BillingCycle
from app.services.billing_calendar import BILLING_PROCESSING_DAY


def previous_month_period(run_date: date) -> tuple[date, date, str]:
    if run_date.month == 1:
        year, month = run_date.year - 1, 12
    else:
        year, month = run_date.year, run_date.month - 1
    return date(year, month, 1), date(year, month, monthrange(year, month)[1]), f'{year}-{month:02d}'


def ensure_cycle_for_fifth(db: Session, run_date: date, *, require_fifth: bool = True) -> dict:
    if require_fifth and run_date.day != BILLING_PROCESSING_DAY:
        return {'created': False, 'status': 'not_processing_day'}
    start, end, code = previous_month_period(run_date)
    existing = db.query(BillingCycle).filter(BillingCycle.code == code).first()
    if existing:
        if existing.start_date != start or existing.end_date != end:
            raise ValueError(f'Existing billing cycle {code} conflicts with calendar-month policy; reconcile manually')
        return {'created': False, 'status': 'existing', 'cycle_id': existing.id, 'code': code}
    cycle = BillingCycle(code=code, name=start.strftime('%B %Y'), start_date=start, end_date=end, is_closed=False)
    db.add(cycle)
    db.commit()
    db.refresh(cycle)
    return {'created': True, 'status': 'created', 'cycle_id': cycle.id, 'code': code}
