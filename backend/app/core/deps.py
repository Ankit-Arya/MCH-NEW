from datetime import timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models.all_models import User
from app.models.monitoring import UserSecurityState

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_token(credentials.credentials)
        if payload.get('type') != 'access':
            raise ValueError('Invalid token type')
        user_id = int(payload.get('sub'))
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or missing user")
    # After a password reset, invalidate every prior access JWT (including old JWTs
    # without the auth_at_ms claim). Refresh sessions are revoked by reset handler.
    security_state = db.get(UserSecurityState, user.id)
    if security_state and int(payload.get('auth_at_ms') or 0) < int(security_state.password_changed_at.replace(tzinfo=timezone.utc).timestamp() * 1000):
        raise HTTPException(status_code=401, detail='Please sign in again after password reset')
    # SET LOCAL only for the current request's transaction / connection; the DB
    # audit trigger can then attribute ORM writes to the authenticated user.
    db.execute(text("SELECT set_config('app.actor_user_id', :id, true)"), {'id': str(user.id)})
    return user
