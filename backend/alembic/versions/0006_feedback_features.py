"""UAT feedback: system auto-forward actor and invoice monitoring.

Revision ID: 0006_feedback_features
Revises: 0005_admin_monitoring_security
"""
from alembic import op
import sqlalchemy as sa

revision = '0006_feedback_features'
down_revision = '0005_admin_monitoring_security'
branch_labels = None
depends_on = None


# The application may have registered this model before Alembic ran. If
# AUTO_CREATE_TABLES was enabled, create_all() can make contract_invoices while
# alembic_version still points to 0005. Reconcile, do not discard that data.
def _validate_existing_invoice_table(inspector):
    expected = {
        'id': ('integer', False, None),
        'invoice_number': ('string', False, 120),
        'invoice_date': ('date', False, None),
        'billing_cycle_id': ('integer', False, None),
        'contract_id': ('integer', False, None),
        'invoice_amount': ('decimal', False, (14, 2)),
        'penalty_amount': ('decimal', False, (14, 2)),
        'payable_amount': ('decimal', False, (14, 2)),
        'status': ('string', False, 32),
        'notes': ('string', True, None),
        'entered_by': ('integer', False, None),
        'processed_by': ('integer', True, None),
        'created_at': ('timestamp', False, None),
        'updated_at': ('timestamp', False, None),
        'processed_at': ('timestamp', True, None),
    }
    cols = {col['name']: col for col in inspector.get_columns('contract_invoices')}
    missing = sorted(set(expected) - set(cols))
    if missing:
        raise RuntimeError('Existing contract_invoices does not match the application model; missing columns: ' + ', '.join(missing))

    for name, (kind, nullable, detail) in expected.items():
        col = cols[name]
        typ = col['type']
        valid = {
            'integer': isinstance(typ, sa.Integer),
            'string': isinstance(typ, sa.String) and (detail is None or typ.length == detail),
            'date': isinstance(typ, sa.Date) and not isinstance(typ, sa.DateTime),
            'timestamp': isinstance(typ, sa.DateTime) and not bool(getattr(typ, 'timezone', False)),
            'decimal': isinstance(typ, sa.Numeric) and (typ.precision, typ.scale) == detail,
        }[kind]
        if not valid or bool(col['nullable']) != nullable:
            raise RuntimeError(
                f'Existing contract_invoices.{name} is incompatible: '
                f'type={typ!s}, nullable={col["nullable"]}; expected {kind}, nullable={nullable}'
            )

    pk = set(inspector.get_pk_constraint('contract_invoices').get('constrained_columns') or [])
    if pk != {'id'}:
        raise RuntimeError('Existing contract_invoices has an unexpected primary key')

    uniques = {
        frozenset(u.get('column_names') or [])
        for u in inspector.get_unique_constraints('contract_invoices')
    }
    for required in [frozenset(['invoice_number']), frozenset(['billing_cycle_id', 'contract_id', 'invoice_number'])]:
        if required not in uniques:
            raise RuntimeError('Existing contract_invoices is missing unique constraint on ' + ', '.join(sorted(required)))

    fks = {
        (tuple(f.get('constrained_columns') or []), f.get('referred_table'), tuple(f.get('referred_columns') or []))
        for f in inspector.get_foreign_keys('contract_invoices')
    }
    for name, table in [('billing_cycle_id', 'billing_cycles'), ('contract_id', 'contracts'),
                        ('entered_by', 'users'), ('processed_by', 'users')]:
        if ((name,), table, ('id',)) not in fks:
            raise RuntimeError(f'Existing contract_invoices is missing expected foreign key {name} -> {table}.id')


def _ensure_invoice_index(inspector, name, col):
    existing = {i['name']: i for i in inspector.get_indexes('contract_invoices')}
    if name in existing:
        if existing[name].get('column_names') != [col] or existing[name].get('unique', False):
            raise RuntimeError(f'Existing index {name} is not the expected nonunique index on {col}')
    else:
        op.create_index(name, 'contract_invoices', [col])


def _ensure_invoice_audit_trigger(bind):
    existing = bind.execute(sa.text("""
        SELECT pg_get_triggerdef(t.oid)
        FROM pg_trigger t
        JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname = 'contract_invoices'
          AND t.tgname = 'mch_audit_change' AND NOT t.tgisinternal
    """)).scalar()
    if existing:
        if 'mch_capture_db_change' not in existing:
            raise RuntimeError('contract_invoices audit trigger has an unexpected handler')
    else:
        op.execute('CREATE TRIGGER mch_audit_change AFTER INSERT OR UPDATE OR DELETE ON public.contract_invoices FOR EACH ROW EXECUTE FUNCTION public.mch_capture_db_change()')


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    # Safe to reapply in a clean transaction, even if the model is already present.
    op.alter_column('inspection_workflow_history', 'action_by', existing_type=sa.Integer(), nullable=True)
    if inspector.has_table('contract_invoices'):
        _validate_existing_invoice_table(inspector)
        # create_all adds ORM insert defaults, not SQL server defaults.
        op.alter_column('contract_invoices', 'status', existing_type=sa.String(32),
                        existing_nullable=False, server_default='DRAFT')
    else:
        op.create_table('contract_invoices',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('invoice_number', sa.String(120), nullable=False, unique=True),
            sa.Column('invoice_date', sa.Date(), nullable=False),
            sa.Column('billing_cycle_id', sa.Integer(), sa.ForeignKey('billing_cycles.id'), nullable=False),
            sa.Column('contract_id', sa.Integer(), sa.ForeignKey('contracts.id'), nullable=False),
            sa.Column('invoice_amount', sa.Numeric(14, 2), nullable=False),
            sa.Column('penalty_amount', sa.Numeric(14, 2), nullable=False),
            sa.Column('payable_amount', sa.Numeric(14, 2), nullable=False),
            sa.Column('status', sa.String(32), nullable=False, server_default='DRAFT'),
            sa.Column('notes', sa.Text()),
            sa.Column('entered_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('processed_by', sa.Integer(), sa.ForeignKey('users.id')),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
            sa.Column('processed_at', sa.DateTime()),
            sa.UniqueConstraint('billing_cycle_id', 'contract_id', 'invoice_number', name='uq_contract_invoice_code'),
        )

    # Refresh inspection metadata after CREATE TABLE, and check each index.
    for name, col in [
        ('ix_contract_invoices_contract_id', 'contract_id'),
        ('ix_contract_invoices_billing_cycle_id', 'billing_cycle_id'),
        ('ix_contract_invoices_status', 'status'),
    ]:
        _ensure_invoice_index(sa.inspect(bind), name, col)
    _ensure_invoice_audit_trigger(bind)


def downgrade():
    # Running downgrade after automated history exists must not destroy system attribution.
    bind = op.get_bind()
    count = bind.execute(sa.text('SELECT COUNT(*) FROM inspection_workflow_history WHERE action_by IS NULL')).scalar()
    if count:
        raise RuntimeError('Cannot downgrade: system auto-forward history exists with NULL actor')
    op.execute('DROP TRIGGER IF EXISTS mch_audit_change ON public.contract_invoices')
    op.drop_index('ix_contract_invoices_status', table_name='contract_invoices')
    op.drop_index('ix_contract_invoices_billing_cycle_id', table_name='contract_invoices')
    op.drop_index('ix_contract_invoices_contract_id', table_name='contract_invoices')
    op.drop_table('contract_invoices')
    op.alter_column('inspection_workflow_history', 'action_by', existing_type=sa.Integer(), nullable=False)
