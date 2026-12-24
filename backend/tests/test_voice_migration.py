"""Upgrade a populated 0010 database without losing simulated calls or conversations."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.config import settings

pytestmark = pytest.mark.skipif(os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1', reason='requires isolated PostgreSQL')
SEED = """INSERT INTO tenants(id,name,status) VALUES ('t','T','active');
INSERT INTO users(id,email,password_hash,active) VALUES ('u','u@example.invalid','x',true);
INSERT INTO shipments(id,tenant_id,awb,status) VALUES ('s','t','A','open');
INSERT INTO ndr_events(id,tenant_id,shipment_id,external_event_id,reason,attempt,occurred_at)
    VALUES ('n','t','s','e','R',1,now());
INSERT INTO conversations(id,tenant_id,ndr_event_id,state,owner,language,revision)
    VALUES ('c','t','n','CONTACTED','AI','ta',3);
INSERT INTO voice_calls(id,tenant_id,conversation_id,authorized_by,status,created_at,scheduled_at)
    VALUES ('v','t','c','u','completed',now(),now());
INSERT INTO voice_call_events(id,call_id,event_key,kind,created_at) VALUES ('ve','v','k','completed',now());"""
LIVE = """INSERT INTO voice_calls(id,tenant_id,conversation_id,authorized_by,status,created_at,scheduled_at,mode,
    provider,provider_call_id,attempt_number) VALUES (:id,'t','c','u',:status,now(),now(),:mode,:provider,:call,:n)"""


@pytest.fixture
def database(monkeypatch):
    name = f'artioq_migration_{uuid4().hex[:12]}'
    url = make_url(settings().database_url)
    admin = create_engine(url, isolation_level='AUTOCOMMIT')
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE {name}'))
    monkeypatch.setattr(settings(), 'database_url', url.set(database=name).render_as_string(hide_password=False))
    engine = create_engine(url.set(database=name))
    config = Config()  # No ini file, so Alembic leaves test logging alone.
    config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'migrations'))
    yield engine, config
    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE {name}'))
    admin.dispose()


def test_upgrade_preserves_simulated_calls_and_enforces_live_constraints(database):
    engine, config = database
    command.upgrade(config, '0010_voice_simulator')
    with engine.begin() as db:
        db.execute(text(SEED))
    command.upgrade(config, 'head')
    with engine.begin() as db:
        row = db.execute(text('SELECT * FROM voice_calls')).mappings().one()
        assert (row['id'], row['mode'], row['provider'], row['attempt_number'], row['reserved_paise']) == (
            'v', 'simulator', None, 1, 0)
        assert db.scalar(text('SELECT count(*) FROM voice_call_events')) == 1
        assert tuple(db.execute(text('SELECT language, revision FROM conversations')).one()) == ('ta', 3)

    def insert(**values):
        with engine.begin() as db:
            db.execute(text(LIVE), {'id': uuid4().hex, 'status': 'scheduled', 'mode': 'live', 'provider': 'sarvam',
                                    'call': None, 'n': 1, **values})

    for invalid in ({'provider': None}, {'mode': 'simulator', 'n': 2}, {'mode': 'other'}, {'status': 'invented'}):
        with pytest.raises(IntegrityError):
            insert(**invalid)
    insert(status='completed', call='provider-1')
    insert(n=2)
    for duplicate in ({'n': 3}, {'n': 2, 'status': 'failed'}, {'n': 4, 'status': 'failed', 'call': 'provider-1'}):
        with pytest.raises(IntegrityError):
            insert(**duplicate)
    with pytest.raises(RuntimeError, match='Genuine call records exist'):
        command.downgrade(config, '0010_voice_simulator')


def test_downgrade_without_live_calls_restores_the_previous_schema(database):
    engine, config = database
    command.upgrade(config, '0010_voice_simulator')
    with engine.begin() as db:
        db.execute(text(SEED))
    command.upgrade(config, 'head')
    command.downgrade(config, '0010_voice_simulator')
    with engine.begin() as db:
        assert db.scalar(text('SELECT id FROM voice_calls')) == 'v'
        assert not db.scalar(text("SELECT to_regclass('voice_control')"))
    command.upgrade(config, 'head')
