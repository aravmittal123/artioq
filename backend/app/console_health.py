from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal


def observe(component: str, status: str):
    try:
        with SessionLocal.begin() as db:
            db.execute(text("""INSERT INTO console_health(component,status,observed_at)
                VALUES (:component,:status,clock_timestamp()) ON CONFLICT (component)
                DO UPDATE SET status=excluded.status, observed_at=excluded.observed_at"""),
                {'component': component, 'status': status})
    except SQLAlchemyError:
        # Health telemetry must not interrupt customer turns or recovery.
        return
