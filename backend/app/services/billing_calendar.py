"""Standard billing *processing date* is the fifth, not a rewrite of old cycles.

Existing BillingCycle.start_date/end_date determine the period of KPI evidence.
The fifth is the invoice processing date after that period ends, avoiding
retroactive changes to saved billing-cycle boundaries.
"""
from datetime import date
from calendar import monthrange

BILLING_PROCESSING_DAY = 5


def fifth_on_or_after_period_end(period_end: date) -> date:
    """Next monthly fifth strictly after period end (e.g. Oct 31 => Nov 5)."""
    if period_end.day < BILLING_PROCESSING_DAY:
        return date(period_end.year, period_end.month, BILLING_PROCESSING_DAY)
    year, month = period_end.year, period_end.month
    if month == 12:
        return date(year + 1, 1, BILLING_PROCESSING_DAY)
    return date(year, month + 1, BILLING_PROCESSING_DAY)


def validate_invoice_processing_date(period_end: date, submitted_on: date) -> bool:
    return submitted_on >= fifth_on_or_after_period_end(period_end)
