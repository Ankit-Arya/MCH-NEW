"""Auditable invoice entry and monitoring backed by existing KPI-6 penalty rules."""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.permissions import get_accessible_contract_ids
from app.models.all_models import BillingCycle, Contract, MonthlyBillValue, PenaltyCalculation, RoleCode, User
from app.models.invoice import Invoice
from app.services.audit_service import audit_log
from app.services.billing_calendar import fifth_on_or_after_period_end
from app.services.kpi_calculation_service import calculate_monthly_kpi6

router = APIRouter()
WRITE_ROLES = {RoleCode.SUPER_ADMIN, RoleCode.HK_CELL_ADMIN}
AMOUNT = Decimal('0.01')

class InvoiceIn(BaseModel):
    invoice_number: str = Field(min_length=1, max_length=120)
    invoice_date: date
    billing_cycle_id: int
    contract_id: int
    invoice_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    notes: str | None = Field(default=None, max_length=2000)

class InvoiceStatusIn(BaseModel):
    status: str
    notes: str | None = Field(default=None, max_length=2000)


def _require_write(actor: User):
    if not actor.role or actor.role.code not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail='Invoice management restricted to authorized admins')


def _scoped_contract(db: Session, actor: User, contract_id: int) -> Contract:
    allowed = get_accessible_contract_ids(db, actor)
    if allowed is not None and contract_id not in allowed:
        raise HTTPException(status_code=403, detail='Contract outside your authorized scope')
    contract = db.get(Contract, contract_id)
    if contract is None or not contract.is_active:
        raise HTTPException(status_code=404, detail='Active contract not found')
    return contract


def _dto(row: Invoice, cycle: BillingCycle) -> dict:
    return {
        'id': row.id, 'invoice_number': row.invoice_number, 'invoice_date': row.invoice_date.isoformat(),
        'contract_id': row.contract_id, 'billing_cycle_id': row.billing_cycle_id,
        'billing_processing_date': fifth_on_or_after_period_end(cycle.end_date).isoformat(),
        'invoice_amount': float(row.invoice_amount), 'penalty_amount': float(row.penalty_amount),
        'payable_amount': float(row.payable_amount), 'status': row.status, 'notes': row.notes,
        'entered_by': row.entered_by, 'processed_by': row.processed_by,
        'created_at': row.created_at.isoformat() if row.created_at else None,
        'processed_at': row.processed_at.isoformat() if row.processed_at else None,
    }


def _penalties(db: Session, cycle_id: int, contract_id: int) -> Decimal:
    rows = db.query(PenaltyCalculation).filter(
        PenaltyCalculation.billing_cycle_id == cycle_id,
        PenaltyCalculation.contract_id == contract_id,
    ).all()
    if not rows:
        raise HTTPException(status_code=409, detail='Calculate and finalize KPI penalties before entering an invoice')
    for p in rows:
        if p.status not in ('GENERATED_AFTER_GM_APPROVAL', 'APPROVED'):
            raise HTTPException(status_code=409, detail=f'KPI penalty {p.kpi_code} is not yet finalized')
    return sum((Decimal(str(p.penalty_amount or 0)) for p in rows), Decimal('0')).quantize(AMOUNT)


@router.get('')
def list_invoices(contract_id: int | None = Query(None), billing_cycle_id: int | None = Query(None),
                  status: str | None = Query(None), db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    q = db.query(Invoice).order_by(Invoice.created_at.desc(), Invoice.id.desc())
    accessible = get_accessible_contract_ids(db, actor)
    if accessible is not None:
        if not accessible:
            return []
        q = q.filter(Invoice.contract_id.in_(accessible))
    if contract_id is not None:
        q = q.filter(Invoice.contract_id == contract_id)
    if billing_cycle_id is not None:
        q = q.filter(Invoice.billing_cycle_id == billing_cycle_id)
    if status is not None:
        q = q.filter(Invoice.status == status)
    rows = q.limit(500).all()
    cycles = {c.id: c for c in db.query(BillingCycle).filter(BillingCycle.id.in_({r.billing_cycle_id for r in rows})).all()} if rows else {}
    return [_dto(row, cycles[row.billing_cycle_id]) for row in rows]


@router.post('')
def create_invoice(payload: InvoiceIn, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    _require_write(actor)
    _scoped_contract(db, actor, payload.contract_id)
    cycle = db.get(BillingCycle, payload.billing_cycle_id)
    if not cycle:
        raise HTTPException(status_code=404, detail='Billing cycle not found')
    if cycle.is_closed:
        raise HTTPException(status_code=409, detail='Cannot create invoices for a closed billing cycle')
    if payload.invoice_date < fifth_on_or_after_period_end(cycle.end_date):
        raise HTTPException(status_code=422, detail='Invoice date cannot precede the standard fifth-day billing processing date')
    if db.query(Invoice).filter(Invoice.invoice_number == payload.invoice_number.strip()).first():
        raise HTTPException(status_code=409, detail='Invoice number already exists')
    amount = payload.invoice_amount.quantize(AMOUNT, rounding=ROUND_HALF_UP)
    # KPI-6's existing rule uses monthly_bill_values, not invoice records. Align
    # the source amount first, or reject discrepancies instead of calculating a
    # misleading 0% penalty from synthetic contract defaults.
    billed = db.query(MonthlyBillValue).filter(
        MonthlyBillValue.billing_cycle_id == cycle.id,
        MonthlyBillValue.contract_id == payload.contract_id,
    ).with_for_update().one_or_none()
    if billed is None:
        billed = MonthlyBillValue(billing_cycle_id=cycle.id, contract_id=payload.contract_id,
                                  bill_value=float(amount), uploaded_by=actor.id)
        db.add(billed)
        db.flush()
    elif Decimal(str(billed.bill_value)).quantize(AMOUNT) != amount:
        raise HTTPException(status_code=409,
                            detail='Invoice amount differs from the existing monthly billing value. Reconcile billing master before entering invoice.')
    # Recalculate from GM-final inspection decisions using the existing service.
    calculate_monthly_kpi6(db, payload.billing_cycle_id, payload.contract_id, commit=False)
    penalty = _penalties(db, payload.billing_cycle_id, payload.contract_id)
    payable = amount - penalty
    if payable < 0:
        raise HTTPException(status_code=422, detail='Calculated penalties exceed the submitted invoice amount; manual review required')
    row = Invoice(invoice_number=payload.invoice_number.strip(), invoice_date=payload.invoice_date,
                  billing_cycle_id=cycle.id, contract_id=payload.contract_id,
                  invoice_amount=amount, penalty_amount=penalty, payable_amount=payable,
                  entered_by=actor.id, notes=payload.notes, status='DRAFT')
    db.add(row)
    db.flush()
    audit_log(db, actor=actor, action='INVOICE_CREATED', entity_type='Invoice', entity_id=row.id,
              new_value={'contract_id': row.contract_id, 'cycle_id': cycle.id, 'penalty': str(penalty), 'payable': str(payable)})
    db.commit()
    db.refresh(row)
    return _dto(row, cycle)


@router.put('/{invoice_id}/status')
def change_invoice_status(invoice_id: int, payload: InvoiceStatusIn,
                          db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    _require_write(actor)
    row = db.query(Invoice).filter(Invoice.id == invoice_id).with_for_update().one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail='Invoice not found')
    _scoped_contract(db, actor, row.contract_id)
    nexts = {'DRAFT': {'SUBMITTED'}, 'SUBMITTED': {'PROCESSED', 'RETURNED'}, 'RETURNED': {'SUBMITTED'}, 'PROCESSED': set()}
    if payload.status not in nexts.get(row.status, set()):
        raise HTTPException(status_code=409, detail=f'Invalid invoice status transition from {row.status} to {payload.status}')
    if payload.status == 'PROCESSED':
        new_penalty = _penalties(db, row.billing_cycle_id, row.contract_id)
        if new_penalty != row.penalty_amount:
            raise HTTPException(status_code=409, detail='Underlying penalty changed; invoice requires reconciliation before processing')
        row.processed_at = datetime.utcnow()
        row.processed_by = actor.id
    old_status = row.status
    row.status = payload.status
    if payload.notes is not None:
        row.notes = payload.notes
    audit_log(db, actor=actor, action='INVOICE_STATUS_CHANGED', entity_type='Invoice', entity_id=row.id,
              old_value={'status': old_status}, new_value={'status': row.status})
    db.commit()
    db.refresh(row)
    return _dto(row, db.get(BillingCycle, row.billing_cycle_id))
