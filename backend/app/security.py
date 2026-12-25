from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db
from app.models import Membership, User

passwords = PasswordHash.recommended()
bearer = HTTPBearer()
# Guests are left out of the default roles, so a route refuses them unless it opts in with CONSOLE.
CONSOLE = ('admin', 'operator', 'guest')


def issue_token(user_id: str, expires_at: datetime | None = None) -> str:
    return jwt.encode({'sub': user_id, 'exp': expires_at or datetime.now(timezone.utc) + timedelta(hours=8)}, settings().app_secret_key, algorithm='HS256')


def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    try:
        user_id = jwt.decode(credentials.credentials, settings().app_secret_key, algorithms=['HS256'])['sub']
    except (jwt.PyJWTError, KeyError):
        raise HTTPException(401, 'Invalid token') from None
    user = db.get(User, user_id)
    if not user or not user.active:
        raise HTTPException(401, 'Invalid user')
    return user


def require_membership(tenant_id: str, user: User, db: Session, roles: tuple[str, ...] = ('admin', 'operator')) -> Membership:
    membership = db.scalar(select(Membership).where(Membership.tenant_id == tenant_id, Membership.user_id == user.id))
    if not membership or membership.role not in roles:
        raise HTTPException(403, 'Forbidden')
    return membership
