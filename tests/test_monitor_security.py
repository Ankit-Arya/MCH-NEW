"""Run from backend/ after copying patch: python -m pytest ../tests/test_monitor_security.py"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.admin_monitor import _require_admin
from app.core.security import create_access_token, decode_token
from app.services import login_security


def role(code):
    return SimpleNamespace(role=SimpleNamespace(code=SimpleNamespace(value=code)))


def test_monitor_rejects_non_admin():
    with pytest.raises(HTTPException) as exc:
        _require_admin(role('SM'))
    assert exc.value.status_code == 403


def test_monitor_allows_admin_roles():
    _require_admin(role('SUPER_ADMIN'))
    _require_admin(role('HK_CELL_ADMIN'))


def test_access_tokens_have_auth_timestamp():
    decoded = decode_token(create_access_token(73))
    assert decoded['type'] == 'access'
    assert decoded['sub'] == '73'
    assert isinstance(decoded['auth_at_ms'], int)
    assert abs(decoded['auth_at_ms'] - int(datetime.now(timezone.utc).timestamp() * 1000)) < 2000


def test_captcha_single_use(monkeypatch):
    challenge = 'random-challenge'
    answer = 'A234B'
    digest = login_security._digest(challenge, answer).encode()
    cache = Mock()
    cache.getdel.side_effect = [digest, None]
    monkeypatch.setattr(login_security, '_cache', lambda: cache)
    assert login_security.verify_captcha(challenge, 'a234b') is True
    assert login_security.verify_captcha(challenge, answer) is False


def test_invalid_captcha_does_not_call_cache(monkeypatch):
    monkeypatch.setattr(login_security, '_cache', lambda: (_ for _ in ()).throw(AssertionError('cache was called')))
    assert not login_security.verify_captcha('', 'abc')
    assert not login_security.verify_captcha('id', '')
