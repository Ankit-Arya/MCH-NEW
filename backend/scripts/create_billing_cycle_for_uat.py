#!/usr/bin/env python3
"""Read-only by default. Create last calendar month billing cycle for UAT on demand."""
import argparse
from datetime import datetime, date
from zoneinfo import ZoneInfo
from app.core.database import SessionLocal, engine
from app.models.all_models import BillingCycle
from app.services.billing_cycle_service import previous_month_period, ensure_cycle_for_fifth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--run-date', type=date.fromisoformat, default=datetime.now(ZoneInfo('Asia/Kolkata')).date())
    args = ap.parse_args()
    if engine.url.database != 'mch_uat':
        raise SystemExit('Refusing: expected mch_uat database')
    start, end, code = previous_month_period(args.run_date)
    print(f'Billing cycle {code}: {start} .. {end}; process on monthly 5th.')
    with SessionLocal() as db:
        existing = db.query(BillingCycle).filter(BillingCycle.code == code).first()
        if not args.apply:
            print('DRY_RUN: ' + ('already exists' if existing else 'would create cycle'))
            return
        print(ensure_cycle_for_fifth(db, args.run_date, require_fifth=False))

if __name__ == '__main__':
    main()
