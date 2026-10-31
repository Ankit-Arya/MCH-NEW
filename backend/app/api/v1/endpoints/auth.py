from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import (
    create_access_token, create_refresh_token, decode_token,
    generate_token_id, get_password_hash, hash_token, verify_password,
)
from app.models.all_models import User
from app.models.auth_session import UserRefreshSession
from app.models.monitoring import UserSecurityState
from app.schemas.auth import (
    LoginRequest, RefreshRequest, TokenResponse, UserMe,
    ChangePasswordRequest,
)
from app.services.audit_service import audit_log
from app.services.login_security import (
    captcha_image, verify_captcha, throttle,
)

router = APIRouter()


def _utcnow() -> datetime:
    return datetime.utcnow()


def _client_ip(request: Request) -> str | None:
    # Do not trust user-supplied X-Forwarded-For headers.
    return request.client.host[:50] if request.client else None


def _user_agent(request: Request) -> str | None:
    value = request.headers.get('user-agent')
    return value[:250] if value else None


def _refresh_expires_at() -> datetime:
    return _utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


def _issue_token_pair(db: Session, user: User, request: Request) -> tuple[TokenResponse, UserRefreshSession]:
    token_id = generate_token_id()
    refresh_token = create_refresh_token(user.id, token_id=token_id)
    refresh_session = UserRefreshSession(
        user_id=user.id, refresh_token_jti=token_id,
        refresh_token_hash=hash_token(refresh_token),
        issued_at=_utcnow(), expires_at=_refresh_expires_at(),
        user_agent=_user_agent(request), ip_address=_client_ip(request),
    )
    db.add(refresh_session)
    db.flush()
    access_token = create_access_token(user.id, extra={'role': user.role.code.value})
    return TokenResponse(access_token=access_token, refresh_token=refresh_token), refresh_session


def _extract_refresh_token(payload: RefreshRequest | None, token: str | None) -> str:
    refresh_token = payload.refresh_token if payload else token
    if not refresh_token:
        raise HTTPException(status_code=400, detail='Refresh token is required')
    return refresh_token


def _decode_refresh_payload(refresh_token: str) -> dict:
    try:
        payload = decode_token(refresh_token)
        if payload.get('type') != 'refresh' or not payload.get('jti'):
            raise ValueError('Invalid refresh token')
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail='Invalid refresh token')


def _revoke_active_sessions_for_user(db: Session, user_id: int, now: datetime) -> None:
    sessions = (db.query(UserRefreshSession).filter(
        UserRefreshSession.user_id == user_id,
        UserRefreshSession.revoked_at.is_(None),
    ).all())
    for session in sessions:
        session.revoked_at = now


@router.get('/captcha')
def get_captcha(request: Request):
    throttle(request, 'captcha', '', limit=3000, period=60)
    return captcha_image()


@router.post('/login', response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    throttle(request, 'login', payload.username, limit=12, period=300)
    if not verify_captcha(payload.captcha_id, payload.captcha_answer):
        raise HTTPException(status_code=400, detail='Invalid or expired CAPTCHA. Request a new image.')
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash) or not user.is_active:
        audit_log(db, actor=None, action='LOGIN_FAILED', entity_type='User',
                  new_value={'username': payload.username[:80]}, ip_address=_client_ip(request))
        db.commit()
        raise HTTPException(status_code=401, detail='Invalid credentials')

    user.last_login_at = _utcnow()
    tokens, _ = _issue_token_pair(db, user, request)
    audit_log(db, actor=user, action='LOGIN_SUCCESS', entity_type='User', entity_id=user.id,
              ip_address=_client_ip(request), user_agent=_user_agent(request))
    db.commit()
    return tokens


@router.post('/change-password')
def change_password(payload: ChangePasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Change a known password without email. This is NOT a forgot-password bypass.

    Username, current password, new password and a fresh CAPTCHA are required.
    Refresh sessions and previously issued access JWTs are invalidated on success.
    """
    # Dual throttles: per-client IP and per-(IP, username), including failed attempts.
    throttle(request, 'password-change-ip', '', limit=300, period=900)
    throttle(request, 'password-change-user', payload.username, limit=6, period=900)
    if not verify_captcha(payload.captcha_id, payload.captcha_answer):
        raise HTTPException(status_code=400, detail='Invalid or expired CAPTCHA. Request a new image.')

    user = (db.query(User).filter(User.username == payload.username)
            .with_for_update().first())
    if not user or not user.is_active or not verify_password(payload.current_password, user.password_hash):
        # No password values or account-existence details are written into the log.
        audit_log(db, actor=None, action='PASSWORD_CHANGE_FAILED', entity_type='User',
                  ip_address=_client_ip(request), user_agent=_user_agent(request))
        db.commit()
        raise HTTPException(status_code=401, detail='Invalid username or current password')

    if len(payload.new_password.encode('utf-8')) > 72:
        raise HTTPException(status_code=422, detail='New password is too long for the current hashing scheme')
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(status_code=422, detail='New password must differ from the current password')
    new = payload.new_password
    groups = sum((any(c.isalpha() for c in new), any(c.isdigit() for c in new),
                  any(not c.isalnum() for c in new)))
    if groups < 2:
        raise HTTPException(status_code=422, detail='Use a mix of letters, numbers, or symbols')

    now = _utcnow()
    user.password_hash = get_password_hash(new)
    user.updated_at = now
    state = db.get(UserSecurityState, user.id)
    if state:
        state.password_changed_at = now
    else:
        db.add(UserSecurityState(user_id=user.id, password_changed_at=now))
    _revoke_active_sessions_for_user(db, user.id, now)
    audit_log(db, actor=user, action='PASSWORD_CHANGED_BY_USER', entity_type='User',
              entity_id=user.id, ip_address=_client_ip(request), user_agent=_user_agent(request))
    db.commit()
    return {'message': 'Password changed successfully. Sign in using your new password.'}


@router.post('/refresh', response_model=TokenResponse)
def refresh(
    request: Request,
    payload: RefreshRequest | None = Body(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    refresh_token = _extract_refresh_token(payload, token)
    jwt_payload = _decode_refresh_payload(refresh_token)
    user = db.get(User, int(jwt_payload['sub']))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail='Invalid refresh token')
    now = _utcnow()
    session = (db.query(UserRefreshSession).filter(
        UserRefreshSession.user_id == user.id,
        UserRefreshSession.refresh_token_jti == jwt_payload['jti'],
        UserRefreshSession.refresh_token_hash == hash_token(refresh_token),
    ).first())
    if not session:
        raise HTTPException(status_code=401, detail='Invalid refresh token')
    if session.revoked_at is not None:
        session.reuse_detected_at = now
        _revoke_active_sessions_for_user(db, user.id, now)
        audit_log(db, actor=user, action='REFRESH_TOKEN_REUSE_DETECTED',
                  entity_type='UserRefreshSession', entity_id=session.id,
                  ip_address=_client_ip(request), user_agent=_user_agent(request))
        db.commit()
        raise HTTPException(status_code=401, detail='Refresh token reuse detected. Please login again.')
    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail='Refresh token expired')
    session.revoked_at = now
    session.last_used_at = now
    tokens, new_session = _issue_token_pair(db, user, request)
    session.replaced_by_session_id = new_session.id
    audit_log(db, actor=user, action='REFRESH_TOKEN_ROTATED',
              entity_type='UserRefreshSession', entity_id=session.id,
              new_value={'new_session_id': new_session.id},
              ip_address=_client_ip(request), user_agent=_user_agent(request))
    db.commit()
    return tokens


@router.get('/me', response_model=UserMe)
def me(user: User = Depends(get_current_user)):
    return UserMe(id=user.id, username=user.username, name=user.name,
                  role=user.role.code.value, permissions=[user.role.code.value])


@router.post('/logout')
def logout(
    request: Request,
    payload: RefreshRequest | None = Body(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    refresh_token = payload.refresh_token if payload else token
    if not refresh_token:
        return {'message': 'Logged out. Remove token on client.'}
    try:
        jwt_payload = _decode_refresh_payload(refresh_token)
        session = (db.query(UserRefreshSession).filter(
            UserRefreshSession.refresh_token_jti == jwt_payload['jti'],
            UserRefreshSession.refresh_token_hash == hash_token(refresh_token),
        ).first())
        if session and session.revoked_at is None:
            session.revoked_at = _utcnow()
            user = db.get(User, session.user_id)
            audit_log(db, actor=user, action='LOGOUT_REFRESH_SESSION_REVOKED',
                      entity_type='UserRefreshSession', entity_id=session.id,
                      ip_address=_client_ip(request), user_agent=_user_agent(request))
            db.commit()
    except Exception:
        db.rollback()
    return {'message': 'Logged out. Refresh session revoked on server if it existed.'}
