"""Invoice amounts are recorded independently from KPI penalty calculations."""
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class Invoice(Base):
    __tablename__ = 'contract_invoices'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    billing_cycle_id: Mapped[int] = mapped_column(ForeignKey('billing_cycles.id'), nullable=False, index=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey('contracts.id'), nullable=False, index=True)
    invoice_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    penalty_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payable_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='DRAFT')
    notes: Mapped[str | None] = mapped_column(Text)
    entered_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    processed_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (UniqueConstraint('billing_cycle_id', 'contract_id', 'invoice_number', name='uq_contract_invoice_code'),)
