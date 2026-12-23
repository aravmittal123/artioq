import logging
import time
from app.db import SessionLocal
from app.jobs import claim_due, finish

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')


def run_batch():
    completed = 0
    failed = 0
    with SessionLocal() as db:
        for job in claim_due(db):
            if job.kind == 'heartbeat':
                finish(db, job, True)
                completed += 1
            else:
                logging.warning('No handler for job %s', job.id)
                finish(db, job, False)
                failed += 1
    return {'completed': completed, 'failed': failed}


def run():
    while True:
        run_batch()
        time.sleep(2)


if __name__ == '__main__':
    run()
