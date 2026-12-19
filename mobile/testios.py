import logging
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from flask import request
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from teamserver import create_app, manage_admin


PHONE = '081234560001'
USER = 'admin.demo'
PASSWORD = secrets.token_urlsafe(20)
BLOCK_STORAGE = """
for (const key of ['localStorage','sessionStorage']) {
  Object.defineProperty(window,key,{get() { throw new DOMException('Blocked','SecurityError'); }});
}
"""


def prepare(folder):
    with patch('accounts.getpass', return_value=PASSWORD):
        manage_admin(folder, 'admin', 'Admin Demo', PHONE, USER)
    app = create_app(folder)

    @app.after_request
    def simulate_cookie_rejection(response):
        if request.headers.get('X-Test-Cookies') == 'reject':
            response.headers.pop('Set-Cookie', None)
        return response

    owner = app.test_client()
    credentials = dict(phone='\u061c+62\u202f812\u22123456\u20600001', username='＠ ADMIN.DEMO', password=PASSWORD)
    assert owner.post('/api/auth/login', json=credentials).status_code == 200
    employee = dict(name='Sari Demo', phone='081234560002', username='sari_demo', password=secrets.token_urlsafe(20))
    assert app.test_client().post('/api/auth/register', json=employee).status_code == 201
    rows = owner.get('/api/admin/users').json['users']
    path = '/api/admin/users/' + str(next(u['id'] for u in rows if u['username'] == employee['username']))
    assert owner.post(path + '/status', json={'status':'active'}).status_code == 200
    return app, lambda: owner.post(path + '/qr', json={}).json['token']


def manual(page, password=PASSWORD, expected=200):
    page.fill('#login-phone', '\u061c+62\u202f812\u22123456\u20600001')
    page.fill('#login-username', '＠ ADMIN.DEMO\u200d')
    page.fill('#login-password', password)
    with page.expect_response('**/api/auth/login') as sent:
        page.click('#login-submit')
    assert sent.value.status == expected
    data = sent.value.request.post_data_json
    assert data['phone'] == PHONE and data['username'] == USER
    assert data['password'] == password and not data['remember']


def scenario(browser, device, url, issue):
    errors = []

    def open_page(suffix='', script='', headers=None):
        context = browser.new_context(**device, service_workers='block', extra_http_headers=headers)
        if script:
            context.add_init_script(script)
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(url + suffix, wait_until='domcontentloaded')
        return page

    page = open_page(script=BLOCK_STORAGE)
    expect(page.locator('#remember-me')).to_be_hidden()
    attempts = []
    page.on('request', lambda req: attempts.append(1) if req.url.endswith('/api/auth/login') else None)
    for invalid, hint in [(PASSWORD + '’', 'tanda baca'), (PASSWORD + '\u00a0x', 'spasi khusus')]:
        manual(page, invalid, 401)
        expect(page.locator('#auth-message')).to_contain_text(hint)
    page.fill('#login-username', '+62 812-3456-0001')
    page.click('#login-submit')
    expect(page.locator('#auth-message')).to_contain_text('tampak seperti nomor HP')
    assert len(attempts) == 2
    manual(page)
    expect(page.locator('#app-shell')).to_be_visible()
    page.click('#mode-open')
    expect(page.locator('#open-admin')).to_be_visible()
    page.click('#logout')
    expect(page.locator('#login-form')).to_be_visible()
    assert page.request.get(url.replace('/app-v3','/api/me')).status == 401
    page.context.close()

    page = open_page('?masuk=admin', 'Storage.prototype.setItem = () => { throw new DOMException("Full","QuotaExceededError"); };')
    expect(page.locator('#login-form')).to_be_visible()
    expect(page.locator('#app-shell')).to_be_hidden()
    manual(page)
    expect(page.locator('#admin-dialog')).to_be_visible()
    page.context.close()

    ticket = '?masuk=pegawai#' + issue()
    page = open_page(ticket, 'Object.defineProperty(navigator,"cookieEnabled",{value:false});')
    page.click('#qr-confirm')
    expect(page.locator('#auth-message')).to_contain_text('cookie')
    expect(page.locator('#app-shell')).to_be_hidden()
    page.context.close()
    page = open_page(ticket, BLOCK_STORAGE)
    page.click('#qr-confirm')
    expect(page.locator('#app-shell')).to_be_visible()
    page.click('#mode-open')
    expect(page.locator('#profile-role')).to_contain_text('sari_demo')
    expect(page.locator('#open-admin')).to_be_hidden()
    page.context.close()

    for suffix in ('', '?masuk=pegawai#' + issue()):
        page = open_page(suffix, headers={'X-Test-Cookies':'reject'})
        if suffix:
            page.click('#qr-confirm')
            expect(page.locator('#qr-employee-info')).to_contain_text('sudah digunakan')
            expect(page.locator('#qr-confirm')).to_be_hidden()
        else:
            manual(page)
        expect(page.locator('#auth-message')).to_contain_text('cookie')
        expect(page.locator('#app-shell')).to_be_hidden()
        assert page.evaluate("!Mobile.user && !sessionStorage.getItem('dathafa.signed')")
        page.context.close()
    assert not errors, errors


def main():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with sync_playwright() as playwright, TemporaryDirectory() as tmp:
        app, issue = prepare(Path(tmp))
        with make_server('127.0.0.1', 0, app, threaded=True) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for name in sys.argv[1:] or ['webkit']:
                    options = {'channel':'chrome'} if name == 'chromium' else {}
                    browser = getattr(playwright, name).launch(**options)
                    try:
                        scenario(browser, playwright.devices['iPhone 13'],
                                 f'http://127.0.0.1:{server.server_port}/app-v3', issue)
                        print('PASS', name, 'manual, admin QR, employee QR, storage, cookies, logout')
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    main()
