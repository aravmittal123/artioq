import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Brand, Membership, Tenant, User
from app.recovery_copy import opening
from app.security import issue_token


@pytest.mark.skipif(os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1', reason='Requires PostgreSQL')
def test_policy_is_tenant_scoped_and_revision_checked():
    with SessionLocal.begin() as db:
        tenant, other = Tenant(name='Policy tenant'), Tenant(name='Another tenant')
        admin = User(email=f'brand-{uuid4().hex}@example.invalid', password_hash='unused')
        db.add_all([tenant, other, admin])
        db.flush()
        own, foreign = Brand(name='Own', tenant_id=tenant.id), Brand(name='Other', tenant_id=other.id)
        db.add_all([own, foreign, Membership(tenant_id=tenant.id, user_id=admin.id, role='admin')])
        db.flush()
    headers = {'Authorization': f'Bearer {issue_token(admin.id)}'}
    route = f'/api/v1/tenants/{tenant.id}/brands'
    body = {'version': 0, 'default_language': 'ta', 'languages': ['ta'], 'actions': ['address']}
    with TestClient(app) as client:
        assert client.post(f'{route}/{foreign.id}/policy', headers=headers, json=body).status_code == 404
        result = client.post(f'{route}/{own.id}/policy', headers=headers, json=body)
        assert result.status_code == 200
        assert result.json()['version'] == 1
        assert client.post(f'{route}/{own.id}/policy', headers=headers, json=body).status_code == 409
    with SessionLocal() as db:
        assert db.get(Brand, own.id).policy['actions'] == ['address']


def test_native_opening_and_concise_tone():
    assert 'पता' in opening('ADDRESS_ISSUE', 'hi')
    assert 'முகவரி' in opening('ADDRESS_ISSUE', 'ta')
    assert opening('ADDRESS_ISSUE', 'ta') != opening('ADDRESS_ISSUE', 'ta', 'concise')

