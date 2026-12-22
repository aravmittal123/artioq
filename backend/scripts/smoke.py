"""Container smoke test for a migrated PostgreSQL database."""
import secrets
import time
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from app.db import SessionLocal
from app.main import app
from app.models import Job, Membership, NDREvent, Shipment, Tenant, User
from app.security import passwords

email = f'smoke-{secrets.token_hex(5)}@example.invalid'
password = secrets.token_urlsafe(20)
with SessionLocal() as db:
    tenant = Tenant(name='Smoke test')
    other = Tenant(name='Other tenant')
    user = User(email=email, password_hash=passwords.hash(password))
    db.add_all([tenant, other, user])
    db.flush()
    db.add(Membership(tenant_id=tenant.id, user_id=user.id, role='operator'))
    shipment = Shipment(tenant_id=tenant.id, awb=f'SMOKE-{secrets.token_hex(4)}')
    db.add(shipment)
    db.flush()
    db.add(Job(tenant_id=tenant.id, kind='heartbeat', idempotency_key=f'smoke-{shipment.id}', due_at=datetime.now(timezone.utc)))
    db.commit()
    tenant_id, other_id, awb, job_id = tenant.id, other.id, shipment.awb, db.query(Job).filter_by(tenant_id=tenant.id).first().id

client = TestClient(app)
assert client.get('/api/v1/tenants/' + tenant_id + '/shipments').status_code in (401, 403)
login = client.post('/api/v1/auth/login', json={'email': email, 'password': password})
assert login.status_code == 200, login.text
headers = {'Authorization': 'Bearer ' + login.json()['access_token']}
own = client.get(f'/api/v1/tenants/{tenant_id}/shipments', headers=headers)
assert own.status_code == 200 and any(row['awb'] == awb for row in own.json())
assert client.get(f'/api/v1/tenants/{other_id}/shipments', headers=headers).status_code == 403
for _ in range(20):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job.status == 'completed':
            break
    time.sleep(1)
else:
    raise AssertionError('Worker did not complete heartbeat job')
print('PASS: login, tenant isolation, persisted shipment, worker execution')
