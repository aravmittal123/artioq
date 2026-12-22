import os
from sqlalchemy import select
from app.db import SessionLocal
from app.models import Membership, Tenant, User
from app.security import passwords

email = os.getenv('BOOTSTRAP_ADMIN_EMAIL', '').strip().lower()
password = os.getenv('BOOTSTRAP_ADMIN_PASSWORD', '')
if not email or len(password) < 12:
    raise SystemExit('Set BOOTSTRAP_ADMIN_EMAIL and a password of at least 12 characters')
with SessionLocal() as db:
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit('User already exists')
    tenant = Tenant(name='Artioq Demo')
    user = User(email=email, password_hash=passwords.hash(password))
    db.add_all([tenant, user])
    db.flush()
    db.add(Membership(tenant_id=tenant.id, user_id=user.id, role='admin'))
    db.commit()
    print('Bootstrap admin created')
