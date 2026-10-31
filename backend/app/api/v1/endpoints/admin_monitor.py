"""Admin-only operational activity feed and per-user presence heartbeats."""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.all_models import AuditLog, User
from app.models.monitoring import DbChangeEvent, UserPresence
from app.services.audit_service import audit_log

router = APIRouter()
ADMIN_ROLES = {'SUPER_ADMIN', 'HK_CELL_ADMIN'}


class PresencePayload(BaseModel):
    route: str = Field(default='/', max_length=200)


def _stamp(value):
    return value.isoformat(timespec='seconds') + 'Z' if value else None


def _require_admin(user):
    if user.role.code.value not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail='Administrator access required')


@router.post('/presence')
def heartbeat(payload: PresencePayload, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.utcnow()
    # Only store a relative page path; no URL parameters, fragments or freeform text.
    route = payload.route.split('?', 1)[0].split('#', 1)[0]
    if not route.startswith('/') or route.startswith('//'):
        route = '/'
    row = db.get(UserPresence, user.id)
    changed_page = row is None or row.route != route
    if changed_page:
        audit_log(db, actor=user, action='PAGE_VISITED', entity_type='Page',
                  new_value={'route': route})
    if row is None:
        db.add(UserPresence(user_id=user.id, route=route, last_seen_at=now))
    else:
        row.route = route
        row.last_seen_at = now
    db.commit()
    return {'ok': True}


@router.get('/snapshot')
def snapshot(
    limit: int = Query(default=60, ge=1, le=150),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_admin(user)
    now = datetime.utcnow()
    online_cutoff = now - timedelta(seconds=90)
    presence = (db.query(UserPresence, User).join(User, User.id == UserPresence.user_id)
                .options(joinedload(User.role))
                .filter(UserPresence.last_seen_at >= online_cutoff, User.is_active.is_(True))
                .order_by(UserPresence.last_seen_at.desc()).limit(500).all())
    audits = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    changes = db.query(DbChangeEvent).order_by(DbChangeEvent.id.desc()).limit(limit).all()
    ids = {r.actor_user_id for r in audits if r.actor_user_id} | {r.actor_user_id for r in changes if r.actor_user_id}
    names = {u.id: {'username': u.username, 'name': u.name} for u in db.query(User).filter(User.id.in_(ids)).all()} if ids else {}
    actor = lambda uid: names.get(uid, {'username': 'system', 'name': 'System / DB client'})
    return {
        'server_time': _stamp(now),
        'online_count': len(presence),
        'online_users': [
            {'user_id': u.id, 'username': u.username, 'name': u.name,
             'role': u.role.code.value, 'route': p.route, 'last_seen_at': _stamp(p.last_seen_at)}
            for p, u in presence
        ],
        'activities': [
            {'id': r.id, 'actor_id': r.actor_user_id, 'actor': actor(r.actor_user_id),
             'action': r.action, 'entity_type': r.entity_type, 'entity_id': r.entity_id,
             'created_at': _stamp(r.created_at),
             'page': (r.new_value_json or {}).get('route') if r.action == 'PAGE_VISITED' and isinstance(r.new_value_json, dict) else None}
            for r in audits
        ],
        'db_changes': [
            {'id': r.id, 'table': r.table_name, 'operation': r.operation,
             'record_key': r.record_key, 'changed_fields': r.changed_fields or [],
             'actor_id': r.actor_user_id, 'actor': actor(r.actor_user_id),
             'created_at': _stamp(r.created_at)}
            for r in changes
        ],
    }
