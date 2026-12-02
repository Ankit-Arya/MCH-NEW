"""Regression tests for financial date policy and score classification."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from app.models.all_models import InspectionType
from app.services.billing_calendar import fifth_on_or_after_period_end
from app.services.billing_cycle_service import previous_month_period
from app.services.inspection_scoring import mean_percent, monthly_weight_group


def test_billing_processing_date_fifth_year_rollover():
    assert fifth_on_or_after_period_end(date(2026, 12, 31)) == date(2027, 1, 5)
    assert fifth_on_or_after_period_end(date(2026, 11, 30)) == date(2026, 12, 5)
    assert previous_month_period(date(2027, 1, 5)) == (date(2026, 12, 1), date(2026, 12, 31), '2026-12')


def test_score_mean_not_weighted_by_entries_or_missing_values():
    assert mean_percent([90, 80, 100]) == 90.0
    assert mean_percent([]) is None
    assert mean_percent([Decimal('94.35'), Decimal('90.00')]) == 92.18


def test_emergency_eit_counts_as_sm_not_twice():
    eit_emergency = SimpleNamespace(device_info={'emergency_inspection': True}, inspection_type=InspectionType.EIT_INSPECTION)
    eit_regular = SimpleNamespace(device_info={}, inspection_type=InspectionType.EIT_INSPECTION)
    sm_regular = SimpleNamespace(device_info={}, inspection_type=InspectionType.SM_INSPECTION)
    assert monthly_weight_group(eit_emergency) == 'SM'
    assert monthly_weight_group(eit_regular) == 'EIT'
    assert monthly_weight_group(sm_regular) == 'SM'
