import os
import uuid
from pathlib import Path
from secrets import compare_digest
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from app.config import settings
from app.db import get_db
from app.models import Conversation, Membership, NDREvent, Shipment, User
from app.security import current_user, issue_token, passwords, require_membership
from app.worker import run_scheduled_jobs, run_scheduled_sync
from app.reconciliation_jobs import courier_linked
from app.tms import TMSError
from app.tms_health import integration_state
from app.tms_writes import recover_confirmed_reattempt
from app.recovery import router as recovery_router
from app.operations import router as operations_router
from app.evaluator import router as evaluator_router
from app.voice_simulator import router as voice_simulator_router
from app.voice_live import router as voice_live_router
from app.voice_test import router as voice_test_router
from app.voice_tools import router as voice_tools_router

from app.brand_policy import router as brand_router
from app.demo import purge_expired, router as demo_router
from app.insights import router as insights_router
from app.telegram_chat import router as telegram_router
from app.web_chat_test import router as web_test_router
from app.models import DemoWorkspace
from app.system_status import courier_report, router as status_router
from app.web_security import Throttle, WebSecurity

production = settings().app_env == 'production'
app = FastAPI(title='Artioq', docs_url=None if production else '/docs', redoc_url=None,
              openapi_url=None if production else '/openapi.json')
app.include_router(recovery_router)
app.include_router(operations_router)
app.include_router(evaluator_router)
app.include_router(voice_simulator_router)
app.include_router(voice_live_router)
app.include_router(voice_test_router)
app.include_router(voice_tools_router)
app.include_router(brand_router)
app.include_router(insights_router)
app.include_router(demo_router)
app.include_router(status_router)
app.include_router(telegram_router)
app.include_router(web_test_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path.startswith('/api/eval/'):
        return JSONResponse(status_code=422, content={'detail': 'Invalid evaluator request'})
    if request.url.path.startswith('/api/v1/voice/'):
        # The default response echoes the body, which carries a session token and customer words.
        return JSONResponse(status_code=422, content={'detail': 'Invalid voice request'})
    if request.url.path.startswith('/api/v1/telegram/'):
        return JSONResponse(status_code=422, content={'detail': 'Invalid update'})
    return await request_validation_exception_handler(request, error)
app.add_middleware(CORSMiddleware, allow_origins=settings().allowed_origins.split(','), allow_methods=['GET', 'POST'], allow_headers=['Authorization', 'Content-Type'])

app.add_middleware(WebSecurity, production=production)


@app.middleware('http')
async def request_id(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Request-ID'] = str(uuid.uuid4())
    return response


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)


sign_in_failures = Throttle(limit=10, seconds=300)
# Checked when the account does not exist, so both cases take the same time.
UNKNOWN_USER_HASH = passwords.hash('no account uses this value')


@app.get('/health')
@app.get('/health/live')
def live(): return {'status': 'ok'}


@app.post('/internal/run-jobs', include_in_schema=False)
def scheduled_jobs(authorization: str = Header(default='')):
    token = settings().cron_job_token
    if not token:
        raise HTTPException(404)
    if not compare_digest(authorization.encode(), f'Bearer {token}'.encode()):
        raise HTTPException(401, 'Invalid scheduler credentials')
    result = run_scheduled_jobs()
    purge_expired()
    result['sync'] = run_scheduled_sync()
    if result['failed']:
        raise HTTPException(503, detail=result)
    return result


@app.get('/health/ready')
def ready(db: Session = Depends(get_db)):
    db.execute(text('SELECT 1'))
    return {'status': 'ready'}


@app.get('/api/v1/system/info')
def info(): return {'name': 'Artioq', 'phase': 8,
                     'revision': os.environ.get('RENDER_GIT_COMMIT', 'local')[:7]}


@app.post('/api/v1/auth/login')
def login(data: Login, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if sign_in_failures.blocked(email):
        raise HTTPException(429, 'Too many attempts. Try again in a few minutes.')
    # Guest accounts have no password and cannot use this form.
    user = None if email.endswith('@guest.invalid') else db.scalar(select(User).where(User.email == email))
    correct = passwords.verify(data.password, user.password_hash if user else UNKNOWN_USER_HASH)
    if not user or not user.active or not correct:
        sign_in_failures.hit(email)
        raise HTTPException(401, 'Invalid credentials')
    sign_in_failures.clear(email)
    return {'access_token': issue_token(user.id), 'token_type': 'bearer'}


@app.get('/api/v1/auth/me')
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    workspace = db.scalar(select(DemoWorkspace).where(DemoWorkspace.user_id == user.id))
    return {'id': user.id, 'email': None if workspace else user.email,
            'guest': {'name': workspace.display_name, 'expires_at': workspace.expires_at} if workspace else None,
            'memberships': [{'tenant_id': m.tenant_id, 'role': m.role} for m in memberships]}


@app.get('/api/v1/tenants/{tenant_id}/integrations/tms')
def tms_status(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    row = db.execute(text(
        'SELECT next_page, last_success FROM tms_checkpoints WHERE tenant_id=:tenant'
    ), {'tenant': tenant_id}).mappings().one_or_none()
    metrics = db.execute(text("""SELECT last_batch_success, last_batch_failure,
        requests, latency_ms, rate_limited, server_errors, retries, duplicates
        FROM tms_health WHERE tenant_id=:tenant"""), {'tenant': tenant_id}).mappings().one_or_none()
    writes = dict(db.execute(text("""SELECT status,count(*) FROM tms_reattempts
        WHERE tenant_id=:tenant GROUP BY status"""), {'tenant': tenant_id}).all())
    return {
        'next_page': row['next_page'] if row else None,
        'last_completed_scan_at': row['last_success'] if row else None,
        'metrics': dict(metrics) if metrics else None,
        'status': integration_state(metrics),
        'uncertain_writes': writes.get('uncertain', 0),
        'reconciled_operations': writes.get('observed_match', 0),
        'report': courier_report(db, tenant_id, courier_linked(tenant_id)),
        'events_stored': db.scalar(select(func.count()).select_from(NDREvent).where(NDREvent.tenant_id == tenant_id)),
    }


@app.post('/api/v1/tenants/{tenant_id}/tms/reattempts/{proposal_id}')
async def confirmed_reattempt(tenant_id: str, proposal_id: uuid.UUID, reconcile: bool = False,
                              user: User = Depends(current_user)):
    try:
        status = await recover_confirmed_reattempt(tenant_id, user.id, proposal_id, reconcile=reconcile)
    except TMSError as error:
        code = {'forbidden': 403, 'operation_not_found': 404, 'action_not_confirmed': 409,
                'operation_conflict': 409, 'invalid_action': 422}.get(error.category, 503)
        raise HTTPException(code, error.category) from None
    return {'operation_id': proposal_id, 'status': status}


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


web_root = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
if web_root.is_dir():
    @app.get('/recovery', include_in_schema=False)
    @app.get('/signin', include_in_schema=False)
    @app.get('/start', include_in_schema=False)
    @app.get('/try', include_in_schema=False)
    @app.get('/app', include_in_schema=False)
    @app.get('/app/{page:path}', include_in_schema=False)
    def console_page(page: str = ''):
        return FileResponse(web_root / 'index.html', headers={'Cache-Control': 'no-store'})

    app.mount('/', StaticFiles(directory=web_root, html=True), name='frontend')
