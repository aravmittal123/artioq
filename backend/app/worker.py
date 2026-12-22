import logging
import time
from app.db import SessionLocal
from app.jobs import claim_due, finish

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')


def run():
    while True:
        with SessionLocal() as db:
            for job in claim_due(db):
                try:
                    if job.kind != 'heartbeat':
                        raise ValueError('Job handler unavailable')
                    finish(db, job, True)
                except Exception:
                    logging.exception('Job failed: %s', job.id)
                    finish(db, job, False)
        time.sleep(2)


if __name__ == '__main__':
    run()
