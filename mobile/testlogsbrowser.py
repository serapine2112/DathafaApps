import logging
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from teamserver import create_app, manage_admin


ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(phone='081234560001', username='admin.demo', password=secrets.token_urlsafe(18))
STAFF = dict(phone='081234560002', username='sari_demo', password=secrets.token_urlsafe(18))
LAPTOP, PHONE, TABLET = 'Laptop kantor', 'HP Sari', 'Tablet kandang 02'
LOGS, DEVICES = '/api/admin/logs', '/api/admin/devices'
IPHONE = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 '
          '(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1')
ANDROID = ('Mozilla/5.0 (Linux; Android 13; SM-X200 Build/DEMO) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36')


def profile(browser, origin, errors, agent=None):
    settings = dict(base_url=origin, locale='id-ID',
                    viewport={'width': 360 if agent else 1280, 'height': 860})
    if agent:
        settings.update(is_mobile=True, has_touch=True, user_agent=agent)
    page = browser.new_context(**settings).new_page()
    page.set_default_timeout(15000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('dialog', lambda dialog: dialog.accept())
    page.goto('/app-v3', wait_until='domcontentloaded')
    expect(page.locator('#login-form')).to_be_visible()
    expect(page.locator('#logs-nav')).to_be_hidden()
    return page


def login(page, credentials, label):
    for field, value in credentials.items():
        page.fill('#login-' + field, value)
    with page.expect_response('**/api/auth/login') as attempt:
        page.click('#login-submit')
    assert attempt.value.status == 200
    detected = attempt.value.request.post_data_json['device']
    if label == PHONE:
        assert detected['platform'] == 'iPhone' and detected['browser'] == 'Safari'
    if label == TABLET:
        assert detected['platform'] == 'Android' and detected['browser'] == 'Chrome'
        assert detected['model'] == 'SM-X200'
    expect(page.locator('#app-shell')).to_be_visible()
    page.click('#mode-open')
    page.fill('#device-label', label)
    with page.expect_response(lambda r: r.url.endswith('/api/me/device') and
                              r.request.method == 'POST' and
                              r.request.post_data_json.get('label') == label) as saved:
        page.click('#device-save')
    assert saved.value.ok
    expect(page.locator('#device-feedback')).to_contain_text('Nama perangkat disimpan')
    page.click('#mode-close')


def viewport(page):
    expect(page.locator('#logs-page')).to_be_visible()
    expect(page.locator('#admin-dialog')).to_be_hidden()
    for selector in ['#library-nav + #logs-nav', '#logs-page', '#logs-devices', '#logs-list']:
        target = page.locator(selector)
        expect(target).to_be_visible()
        assert target.evaluate("""e => {
            const r = e.getBoundingClientRect();
            return document.documentElement.scrollWidth <= innerWidth + 1 &&
                   r.left >= -1 && r.right <= innerWidth + 1 &&
                   e.scrollWidth <= e.clientWidth + 1;
        }"""), selector


def scenario(browser, origin, name):
    errors = []
    owner = profile(browser, origin, errors)
    phone = profile(browser, origin, errors, IPHONE)
    tablet = profile(browser, origin, errors, ANDROID)
    for route in (DEVICES, LOGS):
        assert phone.request.get(route).status == 401
    login(owner, ADMIN, LAPTOP)
    assert phone.request.post('/api/auth/register', data=dict(STAFF, name='Sari Demo')).status == 201
    users = owner.request.get('/api/admin/users').json()['users']
    worker = next(u for u in users if u['username'] == STAFF['username'])
    url = '/api/admin/users/' + str(worker['id']) + '/status'
    assert owner.request.post(url, data={'status': 'active'}).ok
    for page, label in [(phone, PHONE), (tablet, TABLET)]:
        login(page, STAFF, label)
        expect(page.locator('nav a:visible')).to_have_count(3)
        expect(page.locator('#logs-nav')).to_be_hidden()
        assert page.request.get(DEVICES).status == 403
        assert page.request.get(LOGS).status == 403
    phone.goto('/app-v3#log', wait_until='domcontentloaded')
    expect(phone.locator('#screen')).to_be_visible()
    expect(phone.locator('#logs-page')).to_be_hidden()
    expect(phone.locator('#logs-nav')).to_be_hidden()
    phone.reload(wait_until='domcontentloaded')
    expect(phone.locator('#app-shell')).to_be_visible()
    expect(phone.locator('#logs-nav')).to_be_hidden()
    phone.click('#mode-open')
    expect(phone.locator('#device-label')).to_have_value(PHONE)
    phone.click('#mode-close')
    print('PASS private log routes, direct navigation, device name after reload', name)

    today = phone.request.get('/api/monthly').json()['today']
    observation = dict(date=today, coop='02', counts={'sick':2,'dead':1})
    report = dict(observation, case_id='DA-ABCD1234')
    assert phone.request.post('/api/reports', data=report).status == 201
    assert tablet.request.post('/api/activity/export', data={}).ok
    assert owner.request.post('/api/records', data=dict(observation, counts={'recovered':1})).status == 201
    totals = owner.request.get('/api/monthly').json()['totals']
    assert (totals['healthy'], totals['sick'], totals['dead'], totals['total']) == (1, 1, 1, 3)
    response = owner.request.get(DEVICES)
    assert response.ok and 'no-store' in response.headers.get('cache-control', '')
    rows = response.json()['devices']
    assert len(rows) == len({row['id'] for row in rows}) == 3
    assert all(row['online'] and row['last_seen'] for row in rows)
    assert any(r['device'] == PHONE and r['platform'] == 'iPhone' and r['browser'] == 'Safari' for r in rows)
    assert any(r['device'] == TABLET and r['model'] == 'SM-X200' for r in rows)
    assert [row['device'] for row in rows if row['current']] == [LAPTOP]
    assert {row['device'] for row in rows if row['role'] == 'user'} == {PHONE, TABLET}
    phone_id = next(row['id'] for row in rows if row['device'] == PHONE)

    owner.click('#library-nav')
    expect(owner.locator('#library')).to_be_visible()
    owner.click('#logs-nav')
    expect(owner).to_have_url(origin + '/app-v3#log')
    expect(owner.locator('#library')).to_be_hidden()
    expect(owner.locator('#screen')).to_be_hidden()
    expect(owner.locator('#flock')).to_be_hidden()
    cards = owner.locator('#logs-devices .device-card')
    history = owner.locator('#logs-list')
    expect(cards).to_have_count(3)
    for label, account in [(LAPTOP, ADMIN), (PHONE, STAFF), (TABLET, STAFF)]:
        expect(cards.filter(has_text=label)).to_contain_text(account['username'])
    expect(history).to_contain_text('Kirim laporan')
    expect(history).to_contain_text('Tambah catatan')
    expect(history).to_contain_text(PHONE)
    expect(history).to_contain_text(TABLET)
    viewport(owner)
    owner.screenshot(path=str(ROOT/'.venv'/f'v3-devices-{name}.png'), full_page=True)
    owner.set_viewport_size({'width': 360, 'height': 820})
    viewport(owner)
    assert owner.locator('#logs-devices').evaluate('e => e.scrollHeight <= e.clientHeight + 1'), (
        'The three test sessions should fit without cutting off the third device on a phone')
    owner.screenshot(path=str(ROOT/'.venv'/f'v3-devices-phone-{name}.png'), full_page=True)
    for width in [320, 390, 768, 900, 961, 1024, 1100, 1366, 360]:
        owner.set_viewport_size({'width':width, 'height':820})
        viewport(owner)
    owner.fill('#device-search', 'Sari_demo')
    expect(cards).to_have_count(2)
    owner.select_option('#device-status','idle')
    expect(cards).to_have_count(0)
    owner.select_option('#device-status','online')
    owner.fill('#device-search','')
    expect(cards).to_have_count(3)
    print('PASS admin Log tab beside library, two sessions of one employee, responsive layout', name)

    cards.filter(has_text=PHONE).locator('[data-device-log]').click()
    expect(history).not_to_contain_text('Minta ekspor Excel')
    expect(history).not_to_contain_text('Tambah catatan')
    expect(history).to_contain_text('Kirim laporan')
    expect(history).to_contain_text(PHONE)
    owner.click('#logs-clear')
    expect(history).to_contain_text(TABLET)
    owner.click('[data-log=login]')
    expect(history).to_contain_text('Masuk manual')
    expect(history).not_to_contain_text('Kirim laporan')
    owner.click('[data-log=username]')
    expect(history).to_contain_text('Setujui akun')
    owner.click('[data-log=activity]')
    expect(history).to_contain_text('Minta ekspor Excel')
    owner.select_option('#logs-role', 'admin')
    owner.click('#logs-apply')
    expect(history).not_to_contain_text('Kirim laporan')
    expect(history).to_contain_text('Tambah catatan')
    expect(history).to_contain_text(LAPTOP)
    owner.select_option('#logs-role', 'user')
    owner.fill('#logs-name', '@SARI_')
    owner.click('#logs-apply')
    expect(history).not_to_contain_text('Tambah catatan')
    expect(history).to_contain_text('Kirim laporan')
    expect(history).to_contain_text('Minta ekspor Excel')
    owner.click('#logs-clear')
    expect(history).to_contain_text('Setujui akun')
    print('PASS device, action, role and username log filters', name)

    owner.click('#flock-nav')
    expect(owner.locator('#flock')).to_be_visible()
    expect(owner.locator('#logs-page')).to_be_hidden()
    owner.click('#logs-nav')
    expect(cards).to_have_count(3)
    owner.reload(wait_until='domcontentloaded')
    expect(owner).to_have_url(origin + '/app-v3#log')
    expect(owner.locator('#logs-page')).to_be_visible()
    expect(cards).to_have_count(3)
    phone.click('#mode-open')
    phone.click('#logout')
    expect(phone.locator('#login-form')).to_be_visible()
    owner.click('#logs-refresh')
    expect(cards).to_have_count(2)
    expect(cards.filter(has_text=PHONE)).to_have_count(0)
    expect(cards.filter(has_text=TABLET)).to_have_count(1)
    assert tablet.request.get('/api/me').ok
    events = owner.request.get(LOGS, params={'device': phone_id}).json()['items']
    assert events and all(event['device_id'] == phone_id for event in events)
    assert any(event['action'] == 'Keluar' and event['device'] == PHONE for event in events)
    assert any(event['action'] == 'Kirim laporan' for event in events)
    owner.click('[data-log=login]')
    expect(history).to_contain_text('Keluar')
    expect(history).to_contain_text(PHONE)
    history.locator('.device-history').filter(has_text=PHONE).first.click()
    expect(history).to_contain_text('Kirim laporan')
    expect(history).to_contain_text('Keluar')
    expect(history).not_to_contain_text(TABLET)
    owner.click('#logs-all-devices')
    expect(history).to_contain_text(TABLET)
    owner.click('#mode-open')
    owner.click('#logout')
    expect(owner.locator('#login-form')).to_be_visible()
    login(owner, STAFF, 'Laptop cadangan')
    expect(owner.locator('#logs-nav')).to_be_hidden()
    expect(owner.locator('#logs-page')).to_be_hidden()
    expect(owner.locator('#screen')).to_be_visible()
    assert owner.request.get(DEVICES).status == 403
    assert not errors, errors
    print('PASS navigation, reload, session logout, historical device log, account switch', name)


def main():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with sync_playwright() as pw:
        for name in sys.argv[1:] or ['chromium', 'webkit']:
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                with patch('accounts.getpass', return_value=ADMIN['password']):
                    manage_admin(folder, 'admin', 'Admin Demo', ADMIN['phone'], ADMIN['username'])
                with make_server('127.0.0.1', 0, create_app(folder), threaded=True) as server:
                    thread = Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    try:
                        options = {'channel': 'chrome'} if name == 'chromium' else {}
                        browser = getattr(pw, name).launch(**options)
                        try:
                            scenario(browser, 'http://127.0.0.1:' + str(server.server_port), name)
                        finally:
                            browser.close()
                    finally:
                        server.shutdown()
                        thread.join()


if __name__ == '__main__':
    main()
