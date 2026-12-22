import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.state import transition


def test_health():
    response = TestClient(app).get('/health/live')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_private_route_rejects_anonymous():
    assert TestClient(app).get('/api/v1/tenants/other/shipments').status_code in (401, 403)


def test_state_rejects_shortcut():
    with pytest.raises(ValueError): transition('CONTACTED', 'RESOLVED')
