"""Exercise the built console and live FastAPI routes with isolated PostgreSQL fixtures."""
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
from sqlalchemy import select, text
from playwright.sync_api import expect, sync_playwright

from app.db import SessionLocal, engine
from app.models import Conversation, Membership, Message, NDREvent, Proposal, Shipment, Tenant, User
from app.recovery import INDIA_TIME
from app.security import passwords


def check_accessibility(page, name):
    axe = os.getenv('ARTIOQ_AXE_SCRIPT')
    if not axe:
        return
    page.add_script_tag(path=axe)
    violations = page.evaluate("""async () => (await axe.run({
      runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa'] }
    })).violations.map(v => ({ id: v.id, targets: v.nodes.map(n => n.target) }))""")
    assert not violations, (name, violations)


def main():
    if (os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql'
            or engine.url.host not in {'localhost', '127.0.0.1', '::1'}):
        raise SystemExit('Use an explicitly enabled isolated local PostgreSQL database')
    suffix = uuid4().hex[:10]
    email = f'console-{suffix}@example.invalid'
    password = 'SmokeTest-' + uuid4().hex
    awb = f'CONSOLE-{suffix}'
    with SessionLocal.begin() as db:
        tenant = Tenant(name='Browser smoke test')
        other = Tenant(name='Separate browser workspace')
        user = User(email=email, password_hash=passwords.hash(password))
        db.add_all([tenant, other, user])
        db.flush()
        shipment = Shipment(tenant_id=tenant.id, awb=awb, payment_mode='COD')
        db.add(shipment)
        db.flush()
        db.add_all([Membership(tenant_id=tenant.id, user_id=user.id, role='operator'),
                    NDREvent(tenant_id=tenant.id, shipment_id=shipment.id, reason='ADDRESS_ISSUE',
                             external_event_id=awb)])

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    command = [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1',
               '--port', str(port), '--no-access-log']
    with subprocess.Popen(command, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as server:
        try:
            for _ in range(60):
                try:
                    if httpx.get(base + '/health/ready', timeout=1).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                raise AssertionError('Isolated API did not start')
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=os.getenv('ARTIOQ_BROWSER_CHANNEL') or None)
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.goto(base)
                check_accessibility(page, 'sign in')
                page.get_by_label('Email').fill(email)
                page.get_by_label('Password').fill('incorrect')
                page.get_by_role('button', name='Sign in').click()
                expect(page.get_by_role('alert')).to_contain_text('Sign in failed')
                page.get_by_label('Password').fill(password)
                page.get_by_role('button', name='Sign in').click()
                expect(page.get_by_role('heading', name='Delivery recovery')).to_be_visible()
                expect(page.get_by_role('button', name=awb)).to_be_visible()
                check_accessibility(page, 'overview')
                token = page.evaluate("sessionStorage.getItem('artioq_token')")
                cross_tenant = page.request.get(base + f'/api/v1/tenants/{other.id}/operations/queue',
                                                headers={'Authorization': 'Bearer ' + token})
                assert cross_tenant.status == 403
                expect(page.get_by_role('heading', name='Verified courier updates')).to_be_visible()
                page.get_by_role('button', name='NDR queue').click()
                page.get_by_label('Search AWB').fill('missing')
                expect(page.get_by_text('No records match this view.')).to_be_visible()
                page.get_by_label('Search AWB').fill(awb)
                page.get_by_role('button', name=awb).press('Enter')
                expect(page.get_by_role('heading', name='Shipment timeline')).to_be_visible()
                expect(page.get_by_role('heading', name=awb)).to_be_focused()
                check_accessibility(page, 'shipment details')
                day = datetime.now(INDIA_TIME).date()
                if day.weekday() == 6:
                    day += timedelta(days=1)
                page.get_by_label('Reattempt date').fill(day.isoformat())
                page.get_by_role('button', name='Create proposal').click()
                with page.expect_popup() as popup:
                    page.get_by_role('link', name='Open customer recovery link').click()
                customer = popup.value
                expect(customer.get_by_text('The courier couldn’t locate', exact=False)).to_be_visible()
                check_accessibility(customer, 'customer chat')
                with SessionLocal.begin() as db:
                    conversation = db.scalar(select(Conversation).where(Conversation.tenant_id == tenant.id))
                    proposal = db.scalar(select(Proposal).where(Proposal.conversation_id == conversation.id))
                    db.execute(text("""INSERT INTO tms_reattempts(operation_id, tenant_id, awb, attempt_date, slot, status)
                        VALUES (CAST(:id AS uuid),:tenant,:awb,CAST(:day AS date),'morning','verified')"""),
                        {'id': proposal.id, 'tenant': tenant.id, 'awb': awb, 'day': day.isoformat()})
                customer.reload()
                expect(customer.get_by_text('Courier verified the new delivery slot.')).to_be_visible()
                with SessionLocal.begin() as db:
                    db.execute(text('DELETE FROM tms_reattempts WHERE tenant_id=:tenant'), {'tenant': tenant.id})
                page.get_by_role('button', name='Take over').click()
                page.get_by_label('Reply to customer').fill('Please check the proposed delivery date.')
                page.get_by_role('button', name='Send to web chat').click()
                customer.reload()
                expect(customer.get_by_text('Please check the proposed delivery date.')).to_be_visible()
                with SessionLocal.begin() as db:
                    db.add_all([Message(tenant_id=tenant.id, conversation_id=conversation.id,
                                       actor='agent', channel='chat', protected_text=f'Fixture note {i}')
                                for i in range(51)])
                page.get_by_role('button', name='Refresh').click()
                page.get_by_role('button', name='Older messages').click()
                expect(page.get_by_text('The courier couldn’t locate', exact=False)).to_be_visible()
                customer.get_by_role('combobox').select_option('ta')
                expect(customer.get_by_role('heading', name='டெலிவரி உதவி')).to_be_visible()
                customer.get_by_role('combobox').select_option('en')
                page.get_by_role('button', name='Release to automation').click()
                expect(page.get_by_role('button', name='Take over')).to_be_visible()
                page.get_by_role('button', name='Take over').press('Enter')
                expect(page.get_by_role('button', name='Release to automation')).to_be_visible()
                customer.get_by_label('Reply', exact=True).fill('செய்தி அனுப்ப வேண்டாம்')
                customer.get_by_role('button', name='Send reply').click()
                expect(customer.get_by_role('status')).to_contain_text('opted out')
                page.get_by_role('button', name='Refresh').click()
                expect(page.get_by_role('row').filter(has_text=awb).get_by_role('cell', name='Opted out')).to_be_visible()
                expect(page.get_by_role('button', name='Release to automation')).to_have_count(0)
                page.get_by_role('button', name='Integration health').click()
                expect(page.get_by_role('heading', name='Dellivery TMS')).to_be_visible()
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                check_accessibility(page, 'mobile integration health')
                page.get_by_role('button', name='Sign out').click()
                expect(page.get_by_role('heading', name='Operations sign in')).to_be_visible()
                browser.close()
            print('Browser smoke passed: login, queue search, proposal, takeover, operator chat, STOP, health and mobile layout')
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == '__main__':
    main()
