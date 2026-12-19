import base64
import logging
from pathlib import Path
import re
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from flask import request
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from teamserver import create_app, manage_admin

ADMIN = ('081234560001', 'admin.demo', secrets.token_urlsafe(18))
STAFF = ('081234560002', 'sari_demo', secrets.token_urlsafe(18))
PREVIEW = '**/api/auth/qr/preview'
REDEEM = '**/api/auth/qr'


def phone(browser, base, errors):
    context = browser.new_context(viewport={'width': 360, 'height': 800},
                                  is_mobile=True, has_touch=True, locale='id-ID')
    page = context.new_page()
    page.set_default_timeout(14000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('dialog', lambda dialog: dialog.accept())


    def external(route):
        errors.append('External QR destination was requested')
        route.abort()
    context.route('https://example.invalid/**', external)
    page.goto(base, wait_until='domcontentloaded')
    expect(page.locator('#login-form')).to_be_visible()
    return page


def layout(page, selector):
    box = page.locator(selector)
    expect(box).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), selector
    assert box.evaluate("""e => {
        const r = e.getBoundingClientRect();
        return r.left >= -1 && r.right <= innerWidth + 1 && e.scrollWidth <= e.clientWidth + 1;
    }"""), selector


def login(page, account, admin_only=False, expected=200):
    phone_number, username, password = account
    page.fill('#login-phone', phone_number)
    page.fill('#login-username', username)
    page.fill('#login-password', password)
    if admin_only:
        expect(page.locator('#admin-back')).to_be_visible()
        assert not page.is_visible('#remember-me') or page.is_disabled('#remember-me')
    else:
        page.check('#remember-me')
    with page.expect_response('**/api/auth/login') as sent:
        page.click('#login-submit')
    response = sent.value
    data = response.request.post_data_json
    assert response.status == expected, response.status
    assert bool(data.get('admin_only')) == admin_only
    assert bool(data.get('remember')) == (not admin_only)
    if expected != 200:
        expect(page.locator('#auth-message')).to_contain_text(re.compile('admin', re.I))
        expect(page.locator('#app-shell')).to_be_hidden()
        return
    expect(page.locator('#app-shell')).to_be_visible()
    assert response.json()['user']['is_primary']
    assert page.evaluate("Boolean(localStorage.getItem('dathafa.remember'))") == (not admin_only)
    if admin_only:
        expect(page.locator('#admin-dialog')).to_be_visible()
        assert 'max-age=' not in (response.header_value('set-cookie') or '').lower()
    else:
        page.click('#mode-open')
        page.click('#open-admin')
    page.locator('#admin-users [data-user-id]').first.wait_for()


def register(page):
    page.click('#show-register')
    for field, value in [('name', 'Sari Demo'), ('phone', STAFF[0]), ('username', STAFF[1]),
                         ('password', STAFF[2]), ('confirm', STAFF[2])]:
        page.fill('#register-' + field, value)
    with page.expect_response('**/api/auth/register') as registered:
        page.click('#register-submit')
    assert registered.value.status == 201
    expect(page.locator('#auth-message')).to_contain_text('Pendaftaran terkirim')


def png(data_url):
    prefix, encoded = data_url.split(',', 1)
    assert prefix == 'data:image/png;base64'
    return {'name': 'scan.png', 'mimeType': 'image/png', 'buffer': base64.b64decode(encoded)}


def capture(owner):
    layout(owner, '#qr-display')
    layout(owner, '#qr-image')
    return png(owner.locator('#qr-image').evaluate("c => c.toDataURL('image/png')"))


def sample(owner, text):

    return png(owner.evaluate("""value => {
        const q = window.qrcode(0, 'M');
        q.addData(value);
        q.make();
        const n = q.getModuleCount(), scale = 6;
        const c = document.createElement('canvas');
        c.width = c.height = (n + 8) * scale;
        const ctx = c.getContext('2d');
        ctx.fillStyle = 'white';
        ctx.fillRect(0, 0, c.width, c.height);
        ctx.fillStyle = 'black';
        for (let y = 0; y < n; y++) for (let x = 0; x < n; x++)
            if (q.isDark(y,x)) ctx.fillRect((x+4)*scale, (y+4)*scale, scale, scale);
        return c.toDataURL('image/png');
    }""", text))


def scan(page, image):
    page.click('#scan-qr')
    layout(page, '#qr-scanner')
    page.locator('#qr-file').set_input_files(image)


def desktop_camera(browser, base, image, errors):
    context = browser.new_context(viewport={'width': 1366, 'height': 860})
    page = context.new_page()
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.goto(base, wait_until='domcontentloaded')
    page.evaluate("""async url => {
        const src = new Image();
        src.src = url;
        await src.decode();
        const c = document.createElement('canvas');
        c.width = 800;
        c.height = 600;
        const pen = c.getContext('2d');
        navigator.mediaDevices.getUserMedia = async () => {
            const video = c.captureStream(10);
            window.testTrack = video.getVideoTracks()[0];
            return video;
        };
        setInterval(() => {
            pen.fillStyle = '#fff';
            pen.fillRect(0,0,800,600);
            if (window.showQR) pen.drawImage(src,200,100,400,400);
        }, 100);
    }""", 'data:image/png;base64,' + base64.b64encode(image['buffer']).decode('ascii'))
    for display in (False, True):
        page.click('#scan-qr')
        page.click('#qr-camera')
        expect(page.locator('#qr-video')).to_be_visible()
        expect(page.locator('#qr-scan-message')).to_contain_text('Posisikan')
        if display:
            page.evaluate('window.showQR = true')
            expect(page.locator('#admin-back')).to_be_visible(timeout=10000)
            expect(page.locator('#app-shell')).to_be_hidden()
        else:
            page.click('#qr-cancel')
            expect(page.locator('#qr-video')).to_have_js_property('srcObject', None)
            assert page.evaluate("window.testTrack.readyState") == 'ended'
    context.close()
    print('PASS desktop video scanning and webcam release on cancel')


def close_code(owner):
    owner.click('#qr-close')
    expect(owner.locator('#qr-display')).to_be_hidden()
    expect(owner.locator('#admin-dialog')).to_be_visible()


def issue(owner, action):
    with owner.expect_event('dialog') as prompt, owner.expect_response('**/api/admin/users/*/qr') as sent:
        action.click()
    assert prompt.value.type == 'confirm'
    assert sent.value.status == 200
    code = sent.value.json()['token']
    assert re.fullmatch(r'[A-Za-z0-9_-]{43}', code)
    image = capture(owner)
    expect(owner.locator('#qr-revoke')).to_be_visible()
    return code, image


def preview(page, image, token, base, usable):
    with page.expect_response(PREVIEW) as pending:
        scan(page, image)
    response = pending.value
    assert response.request.method == 'POST'
    assert response.request.post_data_json['token'] == token
    assert response.status == (200 if usable else 401), response.status
    assert page.url.split('?')[0] == base and '#' not in page.url
    assert not page.evaluate("""token => [document.body.innerText,
        JSON.stringify(localStorage), JSON.stringify(sessionStorage)]
        .some(value => value.includes(token))""", token)
    expect(page.locator('#app-shell')).to_be_hidden()
    if usable:
        expect(page.locator('#qr-confirm')).to_be_visible()
        expect(page.locator('#qr-confirm')).to_be_enabled()
        expect(page.locator('#qr-employee-info')).to_contain_text(STAFF[1], ignore_case=True)
        layout(page, '#auth-gate')
    else:
        expect(page.locator('#auth-message')).to_contain_text(re.compile('tidak berlaku|dipakai|kedaluwarsa|dicabut', re.I))
        assert not page.is_visible('#qr-confirm') or page.is_disabled('#qr-confirm')
        if page.is_visible('#qr-back'):
            page.click('#qr-back')
        else:
            page.goto(base, wait_until='domcontentloaded')
        expect(page).to_have_url(base)
        expect(page.locator('#login-form')).to_be_visible()


def scenario(browser, origin, requests, name):
    errors = []
    base = origin + '/app-v3'
    admin_url = base + '?masuk=admin'
    owner = phone(browser, base, errors)
    worker = phone(browser, base, errors)
    register(worker)
    login(owner, ADMIN)
    rows = owner.locator('#admin-users [data-user-id]')
    sari = rows.filter(has_text=STAFF[1])
    expect(sari).to_have_count(1)
    expect(rows.locator('[data-action=qr]')).to_have_count(0)
    sari.locator('[data-action=approve]').click()
    action = sari.locator('[data-action=qr]')
    expect(action).to_be_visible()
    expect(rows.locator('[data-action=qr]')).to_have_count(1)
    layout(owner, '#admin-dialog')

    owner.click('#admin-qr-download')
    download = capture(owner)
    expect(owner.locator('#qr-revoke')).to_be_hidden()
    close_code(owner)
    owner.click('#admin-qr-login')
    admin_image = capture(owner)
    expect(owner.locator('#qr-revoke')).to_be_hidden()
    close_code(owner)
    assert admin_image['buffer'] != download['buffer']
    print('PASS registration, approval and primary admin QR controls', name)
    if name == 'chromium':
        desktop_camera(browser, base, admin_image, errors)

    for value in ('https://example.invalid/app-v3?masuk=admin', 'not-a-DathafaApps-code'):
        scan(worker, sample(owner, value))
        expect(worker.locator('#qr-scan-message')).to_contain_text(
            re.compile('salah|hanya|tidak|bukan|ditolak|invalid|luar|khusus', re.I))
        expect(worker.locator('#app-shell')).to_be_hidden()
        assert worker.url == base
        worker.click('#qr-cancel')
    scan(worker, download)
    expect(worker).to_have_url(origin + '/unduh')
    expect(worker.locator('#open-web')).to_be_visible()
    worker.locator('#public-qr summary').click()
    layout(worker, '#download-code')
    assert png(worker.get_attribute('#download-code-save', 'href')) == download
    worker.click('#open-web')
    expect(worker.locator('#login-form')).to_be_visible()
    scan(worker, admin_image)
    expect(worker.locator('#admin-back')).to_be_visible()
    expect(worker.locator('#login-form')).to_be_visible()
    expect(worker.locator('#app-shell')).to_be_hidden()
    login(worker, STAFF, admin_only=True, expected=403)
    login(worker, ADMIN, admin_only=True)
    worker.context.close()
    print('PASS reject external and invalid QR, download QR and admin-only sign-in', name)


    owner.goto(admin_url, wait_until='domcontentloaded')
    expect(owner.locator('#login-form')).to_be_visible()
    expect(owner.locator('#app-shell')).to_be_hidden()
    login(owner, ADMIN, admin_only=True)
    expect(action).to_be_visible()
    worker = phone(browser, base, errors)
    old, revoked = issue(owner, action)
    with owner.expect_response('**/api/admin/users/*/qr/revoke') as revoked_response:
        owner.click('#qr-revoke')
    assert revoked_response.value.status == 200
    if owner.is_visible('#qr-close'):
        owner.locator('#qr-close').click(timeout=3000)
    expect(owner.locator('#qr-display')).to_be_hidden()
    preview(worker, revoked, old, base, False)
    print('PASS remembered session cannot skip manual admin login, revoked QR rejected', name)

    issue(owner, action)
    close_code(owner)
    revoke = sari.locator('[data-action=revoke]')
    expect(revoke).to_be_visible()
    revoke.click()
    expect(revoke).to_have_count(0)
    code, image = issue(owner, action)
    assert code != old
    close_code(owner)
    preview(worker, image, code, base, True)
    assert worker.request.get(origin + '/api/me').status == 401
    with worker.expect_response(REDEEM) as redeemed:
        worker.click('#qr-confirm')
    assert redeemed.value.status == 200 and redeemed.value.request.post_data_json['token'] == code
    expect(worker.locator('#app-shell')).to_be_visible()
    worker.click('#mode-open')
    expect(worker.locator('#profile-role')).to_contain_text(STAFF[1])
    expect(worker.locator('#open-admin')).to_be_hidden()
    assert worker.request.get(origin + '/api/admin/users').status == 403
    assert worker.request.get(origin + '/api/admin/qr').status == 403
    assert not worker.evaluate("localStorage.getItem('dathafa.remember')")
    worker.context.close()
    retry = phone(browser, base, errors)
    preview(retry, image, code, base, False)
    assert retry.request.get(origin + '/api/me').status == 401
    assert all(code not in line and old not in line for line in requests)
    assert not errors, errors
    print('PASS real QR image, employee preview, confirmation, no admin access, single use', name)


def main():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                with patch('accounts.getpass', return_value=ADMIN[2]):
                    manage_admin(folder, 'admin', 'Admin Demo', ADMIN[0], ADMIN[1])
                app = create_app(folder)
                requests = []

                @app.before_request
                def observe():
                    requests.append(request.full_path + ' ' + (request.referrer or ''))

                with make_server('127.0.0.1', 0, app, threaded=True) as server:
                    thread = Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    try:
                        options = {'channel': 'chrome'} if name == 'chromium' else {}
                        browser = getattr(playwright, name).launch(**options)
                        try:
                            scenario(browser, 'http://127.0.0.1:' + str(server.server_port), requests, name)
                        finally:
                            browser.close()
                    finally:
                        server.shutdown()
                        thread.join()


if __name__ == '__main__':
    main()
