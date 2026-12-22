import uuid
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db
from app.models import Conversation, Membership, NDREvent, Shipment, User
from app.security import current_user, issue_token, passwords, require_membership

app = FastAPI(title='Artioq', docs_url='/docs' if settings().app_env != 'production' else None)
app.add_middleware(CORSMiddleware, allow_origins=settings().allowed_origins.split(','), allow_methods=['GET', 'POST'], allow_headers=['Authorization', 'Content-Type'])


@app.middleware('http')
async def request_id(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Request-ID'] = str(uuid.uuid4())
    return response


class Login(BaseModel):
    email: str
    password: str


@app.get('/health/live')
def live(): return {'status': 'ok'}


@app.get('/health/ready')
def ready(db: Session = Depends(get_db)):
    db.execute(text('SELECT 1'))
    return {'status': 'ready'}


@app.get('/api/v1/system/info')
def info(): return {'name': 'Artioq', 'phase': 1}


@app.post('/api/v1/auth/login')
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not user.active or not passwords.verify(data.password, user.password_hash):
        raise HTTPException(401, 'Invalid credentials')
    return {'access_token': issue_token(user.id), 'token_type': 'bearer'}


@app.get('/api/v1/auth/me')
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return {'id': user.id, 'email': user.email, 'memberships': [{'tenant_id': m.tenant_id, 'role': m.role} for m in memberships]}


@app.get('/api/v1/tenants/{tenant_id}/shipments')
def shipments(tenant_id: str, limit: int = 50, offset: int = 0, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    rows = db.scalars(select(Shipment).where(Shipment.tenant_id == tenant_id).order_by(Shipment.awb).offset(offset).limit(min(max(limit, 1), 100))).all()
    return [{'id': s.id, 'awb': s.awb, 'status': s.status} for s in rows]


@app.get('/api/v1/tenants/{tenant_id}/conversations')
def conversations(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    rows = db.scalars(select(Conversation).where(Conversation.tenant_id == tenant_id).limit(100)).all()
    return [{'id': c.id, 'state': c.state, 'language': c.language, 'owner': c.owner} for c in rows]
