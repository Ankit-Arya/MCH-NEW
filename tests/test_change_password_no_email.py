"""Run under project's backend environment: python -m pytest ../tests/test_change_password_no_email.py"""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.v1.endpoints import auth
from app.models.all_models import User
from app.models.auth_session import UserRefreshSession
from app.models.monitoring import UserSecurityState
from app.schemas.auth import ChangePasswordRequest


def payload(**overrides):
    params = dict(
        username='worker01', current_password='OldPassword4!', new_password='NewPassword5!',
        captcha_id='one-time-id', captcha_answer='A4B2C',
    )
    params.update(overrides)
    return ChangePasswordRequest(**params)


def request():
    return Request({'type': 'http', 'client': ('127.0.0.1', 50000), 'headers': []})


def fixture_db(monkeypatch, known_user=True):
    user = SimpleNamespace(id=42, username='worker01', password_hash='hash-current', is_active=True, updated_at=None) if known_user else None
    state = SimpleNamespace(password_changed_at=datetime(2026, 1, 1))
    session = SimpleNamespace(revoked_at=None)
    db = Mock()
    db.get.side_effect = lambda model, user_id: state if model is UserSecurityState else None

    def query(model):
        result = Mock()
        if model is User:
            result.filter.return_value.with_for_update.return_value.first.return_value = user
        elif model is UserRefreshSession:
            result.filter.return_value.all.return_value = [session]
        return result

    db.query.side_effect = query
    audits = Mock()
    throttles = Mock()
    monkeypatch.setattr(auth, 'audit_log', audits)
    monkeypatch.setattr(auth, 'throttle', throttles)
    monkeypatch.setattr(auth, 'verify_captcha', lambda challenge, answer: True)
    monkeypatch.setattr(auth, 'verify_password', lambda provided, password_hash: provided == 'OldPassword4!')
    monkeypatch.setattr(auth, 'get_password_hash', lambda provided: 'new-hash')
    return db, user, state, session, audits, throttles


def test_change_requires_old_password_and_invalidates_sessions(monkeypatch):
    db, user, state, session, audits, throttles = fixture_db(monkeypatch)
    result = auth.change_password(payload(), request(), db)
    assert result['message'].startswith('Password changed successfully')
    assert user.password_hash == 'new-hash'
    assert state.password_changed_at > datetime(2026, 1, 1)
    assert session.revoked_at is not None
    assert db.commit.call_count == 1
    assert throttles.call_count == 2
    assert audits.call_args.kwargs['action'] == 'PASSWORD_CHANGED_BY_USER'
    assert 'password' not in str(audits.call_args.kwargs.get('new_value', {}))


def test_wrong_old_password_does_not_change_password(monkeypatch):
    db, user, state, session, audits, _ = fixture_db(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        auth.change_password(payload(current_password='wrong'), request(), db)
    assert exc.value.status_code == 401
    assert user.password_hash == 'hash-current'
    assert session.revoked_at is None
    assert audits.call_args.kwargs['action'] == 'PASSWORD_CHANGE_FAILED'


def test_unknown_username_does_not_disclose_account_status(monkeypatch):
    db, user, state, session, audits, _ = fixture_db(monkeypatch, known_user=False)
    with pytest.raises(HTTPException) as exc:
        auth.change_password(payload(username='nonexistent'), request(), db)
    assert exc.value.status_code == 401
    assert exc.value.detail == 'Invalid username or current password'


def test_expired_captcha_blocks_change(monkeypatch):
    db, user, state, session, audits, _ = fixture_db(monkeypatch)
    monkeypatch.setattr(auth, 'verify_captcha', lambda *args: False)
    with pytest.raises(HTTPException) as exc:
        auth.change_password(payload(), request(), db)
    assert exc.value.status_code == 400
    assert db.query.call_count == 0


def test_reject_same_password(monkeypatch):
    db, user, state, session, audits, _ = fixture_db(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        auth.change_password(payload(new_password='OldPassword4!'), request(), db)
    assert exc.value.status_code == 422
    assert user.password_hash == 'hash-current'


def test_no_email_password_reset_routes():
    paths = {route.path for route in auth.router.routes}
    assert '/change-password' in paths
    assert '/password-reset/request' not in paths
    assert '/password-reset/confirm' not in paths
