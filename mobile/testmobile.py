from pathlib import Path
import logging
from tempfile import TemporaryDirectory
import threading
from unittest.mock import patch
import sys
import time

from zipfile import ZipFile
from mimetypes import guess_type
from flask import request, Response
from playwright.sync_api import sync_playwright, expect, Error as BrowserError
import xlrd
from werkzeug.serving import make_server
from teamserver import create_app, manage_admin
from evidence import SIGNS, lookup, RESEARCH_PAPERS

ROOT = Path(__file__).resolve().parents[1]
logging.getLogger('werkzeug').setLevel(logging.ERROR)
PWD = 'simulated-only-89271'


def eventually(p,expr):

    for _ in range(150):
        try:
            if p.evaluate(expr):
                return
        except BrowserError as exc:

            if 'Execution context was destroyed' not in str(exc):
                raise
            p.wait_for_load_state('domcontentloaded')
        p.wait_for_timeout(200)
    raise AssertionError(expr)


def layout(p,label):
    dims = p.evaluate('() => [document.documentElement.scrollWidth,innerWidth]')
    assert dims[0]<=dims[1]+1, (label,dims)


def open_page(browser,url,width,errors,ctx=None):
    if ctx is None:
        ctx = browser.new_context(viewport={'width':width,'height':820},is_mobile=True,has_touch=True,
                                  locale='id-ID',accept_downloads=True)
    p = ctx.new_page()
    p.set_default_timeout(12000)
    p.on('pageerror',lambda e: (errors.append(str(e)),print('Page error',str(e)[:240])))
    p.on('dialog',lambda d:d.accept())
    p.goto(url,wait_until='domcontentloaded')
    return p


def public_download(name,browser,url):
    errors=[]
    p=open_page(browser,url,360,errors)
    apk=ROOT/'dist/Akun-v3/DathafaApps-Android.apk'
    try:
        expect(p.locator('#login-form')).to_be_visible()
        p.click('#download-link')
        expect(p).to_have_url(url+'unduh')
        expect(p.locator('body')).to_contain_text('Tambahkan ke Layar Utama')
        expect(p.locator('#share-app')).to_be_visible()
        expect(p.locator('#open-web')).to_have_attribute('href','/app-v3')
        link=p.locator('#download-apk')
        if apk.is_file():
            from hashlib import sha256
            expected=apk.read_bytes()
            expect(p.locator('details code')).to_have_text(sha256(expected).hexdigest())
            expect(link).to_be_visible()
            expect(link).to_have_attribute('href','/unduh/'+apk.name)
            target=link.evaluate('a => a.href')
            assert target==url+'unduh/'+apk.name, target

            response=p.request.get(target,max_redirects=0)
            try:
                assert response.status==200, response.status
                assert response.headers['content-type']=='application/vnd.android.package-archive'
                assert response.headers['content-disposition']=='attachment; filename='+apk.name
                assert response.body()==expected
            finally:
                response.dispose()
            print('PASS public APK link, headers and HTTP bytes',name,len(expected))
        else:
            expect(link).to_have_count(0)
        layout(p,'download 360')
        p.set_viewport_size({'width':375,'height':820})
        layout(p,'download 375')
        p.screenshot(path=str(ROOT/'.venv'/f'v3-download-{name}.png'),full_page=True)
        p.evaluate("Object.defineProperty(navigator,'share',{value:async data=>{window.sharedURL=data.url}})")
        p.click('#share-app')
        assert p.evaluate('window.sharedURL')==url+'unduh'
        if apk.is_file():
            with p.expect_download() as pending:
                link.click()
            download=pending.value
            assert download.url==target, download.url
            assert download.suggested_filename==apk.name, download.suggested_filename
            failure=download.failure()
            if failure=='canceled' and name=='chromium' and url.startswith('http://127.0.0.1:'):
                print('SKIP browser APK file comparison: Chromium canceled the local download')
            else:
                assert failure is None, (name, failure)
                assert download.path().read_bytes()==expected
                print('PASS APK file saved by browser and compared byte for byte',name)
        p.click('#open-web')
        expect(p).to_have_url(url+'app-v3')
        expect(p.locator('#login-form')).to_be_visible()
        expect(p.locator('#app-shell')).not_to_be_visible()
        assert not errors, errors
        print('PASS public download page, mobile layout and return to login',name)
    finally:
        p.context.close()


def login(p,phone,password=PWD,remember=False):
    p.fill('#login-phone',phone)
    local = '0'+phone[3:] if phone.startswith('+62') else phone
    expect(p.locator('#login-phone')).to_have_value('-'.join(local[i:i+4] for i in range(0,len(local),4)))
    p.fill('#login-username','admin.demo' if phone.endswith('01') else 'sari_demo')
    p.fill('#login-password',password)
    p.set_checked('#remember-me',remember)
    with p.expect_request('**/api/auth/login') as sent:
        p.click('#login-submit')
    assert sent.value.post_data_json['phone']==local


def book(p,name,corrected='',*,sick=2,dead=1):
    with p.expect_download() as xls:
        p.click('#xls')
    wb = xlrd.open_workbook(xls.value.path())
    assert wb.sheet_names()==['Ringkasan','Status ayam','Riwayat']
    summary = wb.sheet_by_name('Ringkasan')
    assert summary.row_values(summary.nrows-1)==['01',0,sick,dead,sick+dead,sick]
    status = wb.sheet_by_name('Status ayam')
    assert 'Kode ayam' not in status.row_values(3)
    assert status.row_values(4)==['01',0,sick,sick,dead],status.row_values(4)
    sheet = wb.sheet_by_name('Riwayat')
    assert sheet.row_values(3)[1:7]==['Kandang','Sehat masuk','Sakit baru','Mati','Dari sakit','Sembuh']
    assert sheet.row_values(3)[-2:]==['Pelapor','Dikoreksi oleh']
    assert sheet.nrows==5, 'A single group report must produce just one history row'
    assert sheet.row_values(4)[1:7]==['01',0,sick,dead,0,0],sheet.row_values(4)
    assert sheet.row_values(4)[-2:]==[name,corrected],sheet.row_values(4)
    if corrected:
        xls.value.save_as(ROOT/'.venv'/'v3-rekap-simulasi.xls')


def admin_open(p):
    p.click('#mode-open')
    p.click('#open-admin')
    p.locator('.admin-user').first.wait_for()


def record(p,note):
    for key in ['record-open','batch-open','actions-heading']:
        expect(p.locator('#'+key)).not_to_be_visible()
    p.click('#screen-nav')
    expect(p.locator('#bird, #entry-bird, #batch-prefix')).to_have_count(0)
    p.fill('#coop','01')
    p.fill('#screen-sick','2')
    p.fill('#screen-dead','1')
    p.fill('#note',note)
    layout(p,'screening counts')
    p.click('#submit')
    expect(p.locator('#entry-title')).to_have_text('Kirim laporan')
    expect(p.locator('#entry-sick')).to_have_value('2')
    expect(p.locator('#entry-dead')).to_have_value('1')
    expect(p.locator('#entry-note')).to_have_value(note)
    layout(p,'group confirmation')
    assert p.is_disabled('#entry-day')
    expect(p.locator('#entry-delete')).not_to_be_visible()
    p.click('#entry-save')
    expect(p.locator('#entry-dialog')).not_to_be_visible()
    expect(p.locator('#count-total')).to_have_text('3')
    expect(p.locator('#count-sick')).to_have_text('2')
    expect(p.locator('#count-dead')).to_have_text('1')
    expect(p.locator('#bird-rows tr')).to_have_count(1)
    expect(p.locator('#bird-rows')).to_contain_text(note)


def delete_records(a,u,name):

    u.click('#screen-nav')
    u.click('#edit')
    u.fill('#note','Pemeriksaan kedua')
    u.fill('#screen-healthy','1')
    u.check('#attach-photo')
    with u.expect_response('**/api/reports') as sent:
        u.click('#submit')
    receipt = sent.value.json()
    assert receipt['photo_saved']
    photo = f"/api/reports/{receipt['id']}/photo"
    u.click('#view-month')
    expect(u.locator('#count-total')).to_have_text('3')
    expect(u.locator('#bird-rows')).to_contain_text('Pemeriksaan kedua')
    expect(u.locator('#bird-rows .edit-record')).to_have_count(0)
    original_page = u.evaluate('performance.timeOrigin')

    a.click('#library-nav')
    expect(a.locator('#library')).to_be_visible()
    a.click('#flock-nav')
    expect(a.locator('#count-healthy')).to_have_text('2')
    a.locator('#bird-rows tr').filter(has_text='Pemeriksaan kedua').locator('.edit-record').click()
    a.screenshot(path=str(ROOT/'.venv'/('v3-edit-'+name+'.png')))
    a.click('#entry-delete')
    expect(a.locator('#delete-confirm')).to_be_visible()
    a.screenshot(path=str(ROOT/'.venv'/('v3-delete-'+name+'.png')))
    a.click('#delete-cancel')
    expect(a.locator('#delete-confirm')).not_to_be_visible()
    expect(a.locator('#entry-dialog')).to_be_visible()
    assert a.evaluate('async url => (await fetch(url)).status',photo)==200
    expect(a.locator('#count-total')).to_have_text('3')
    a.click('#entry-delete')
    a.click('#delete-accept')
    expect(a.locator('#entry-dialog')).not_to_be_visible()
    expect(a.locator('#count-total')).to_have_text('2')
    expect(a.locator('#count-healthy')).to_have_text('1')
    expect(a.locator('#count-sick')).to_have_text('1')
    expect(a.locator('#bird-rows')).not_to_contain_text('Pemeriksaan kedua')
    assert a.evaluate('async url => (await fetch(url)).status',photo)==404
    assert receipt['id'] not in a.evaluate("async () => (await Mobile.api('/api/monthly')).history.map(r=>r.id)")

    expect(u.locator('#count-total')).to_have_text('2',timeout=25000)
    expect(u.locator('#bird-rows')).not_to_contain_text('Pemeriksaan kedua')
    expect(u.locator('#bird-rows .show-proof')).to_have_count(0)
    assert u.evaluate('performance.timeOrigin')==original_page
    print('PASS admin cancel, delete record with photo, automatic worker refresh',name)

    a.click('#mode-open')
    a.click('#switch-mode')
    expect(a.locator('#storage-note')).to_contain_text('Pribadi')
    expect(a.locator('#count-total')).to_have_text('0')
    a.click('#record-open')
    expect(a.locator('#entry-delete')).not_to_be_visible()
    a.fill('#entry-coop','01')
    a.fill('#entry-sick','2')
    a.fill('#entry-dead','1')
    a.click('#entry-save')
    expect(a.locator('#count-total')).to_have_text('3')
    expect(a.locator('#count-sick')).to_have_text('2')
    expect(a.locator('#count-dead')).to_have_text('1')
    a.locator('#bird-rows .edit-record').click()
    a.click('#entry-delete')
    a.click('#delete-accept')
    expect(a.locator('#entry-dialog')).not_to_be_visible()
    expect(a.locator('#count-total')).to_have_text('0')
    expect(a.locator('#bird-rows tr')).to_have_count(0)
    a.reload()
    expect(a.locator('#storage-note')).to_contain_text('Pribadi')
    expect(a.locator('#xls[href]')).to_be_visible()
    expect(a.locator('#count-total')).to_have_text('0')
    private_population(a)
    a.click('#mode-open')
    a.click('#switch-mode')
    expect(a.locator('#storage-note')).to_contain_text('Bersama')
    expect(a.locator('#count-total')).to_have_text('2')
    print('PASS private deletion, registered counts, recovery, mortality and shared isolation',name)


def private_population(page):

    page.click('#batch-open')
    page.fill('#batch-coop','07')
    page.fill('#batch-count','100')
    page.click('#batch-save')
    expect(page.locator('#count-healthy')).to_have_text('100')
    expect(page.locator('#bird-rows tr')).to_have_count(1)
    page.click('#record-open')
    page.fill('#entry-coop','07')
    page.fill('#entry-sick','2')
    page.fill('#entry-dead','1')
    page.click('#entry-save')
    expect(page.locator('#count-healthy')).to_have_text('97')
    expect(page.locator('#count-sick')).to_have_text('2')
    expect(page.locator('#count-dead')).to_have_text('1')
    page.click('#record-open')
    page.fill('#entry-coop','07')
    page.fill('#entry-recovered','1')
    page.fill('#entry-dead','1')
    page.fill('#entry-dead_sick','1')
    page.click('#entry-save')
    expect(page.locator('#count-healthy')).to_have_text('98')
    expect(page.locator('#count-sick')).to_have_text('0')
    expect(page.locator('#count-dead')).to_have_text('2')
    expect(page.locator('#count-total')).to_have_text('100')
    expect(page.locator('#bird-rows tr')).to_have_count(3)


def parity(p):
    results = p.evaluate("""async () => {
      const keys = Object.keys(mobileKnowledge.signs), rows = [];
      for(let n=1;n<2**keys.length;n++) {
        const answers = Object.fromEntries(keys.map((k,i)=>[k,n&(1<<i)?'yes':'?']));
        const report = await screenRequest('/api/skrining',{answers,token:null});
        rows.push(report.results.map(r=>[r.code,r.matches]));
      }
      return rows;
    }""")
    for n, row in enumerate(results,1):
        positive = {key for i,key in enumerate(SIGNS) if n & (1<<i)}
        assert row == [[r['code'],r['matches']] for r in lookup(positive)],n


def scenario(name,browser,url,release):
    errors=[]
    a = open_page(browser,url,1100,errors)
    u = open_page(browser,url+'app-v3#rekap',375,errors)
    expect(a.locator('#login-form')).to_be_visible()
    expect(u.locator('#app-shell')).not_to_be_visible()
    for p,key in [(u,'phone'),(a,'desktop')]:
        layout(p,'login')
        p.screenshot(path=str(ROOT/'.venv'/('v3-'+key+'-'+name+'.png')))
    phone = u.locator('#login-phone')
    phone.press_sequentially('081234567890')
    expect(phone).to_have_value('0812-3456-7890')
    u.screenshot(path=str(ROOT/'.venv'/('v3-formatted-phone-'+name+'.png')))
    phone.evaluate('el => el.setSelectionRange(5,5)')
    phone.press('Backspace')
    expect(phone).to_have_value('0813-4567-890')
    phone.press('2')
    expect(phone).to_have_value('0812-3456-7890')
    phone.evaluate('el => el.setSelectionRange(4,4)')
    phone.press('Delete')
    expect(phone).to_have_value('0812-4567-890')
    phone.fill('081234567890')
    phone.press('Backspace')
    expect(phone).to_have_value('0812-3456-789')
    phone.fill('0812 3456-0002')
    expect(phone).to_have_value('0812-3456-0002')
    u.click('#show-register')
    u.fill('#register-name','Sari Demo')
    u.fill('#register-username','Sari_Demo')
    registration = u.locator('#register-phone')
    expect(registration).to_have_value('0812-3456-0002')
    registration.fill('')
    registration.press_sequentially('081234560002')
    expect(registration).to_have_value('0812-3456-0002')
    u.fill('#register-password',PWD)
    u.fill('#register-confirm',PWD)
    with u.expect_request('**/api/auth/register') as sent:
        u.click('#register-submit')
    assert sent.value.post_data_json['phone']=='081234560002'
    expect(u.locator('#auth-message')).to_contain_text('Pendaftaran terkirim')
    expect(phone).to_have_value('0812-3456-0002')
    print('PASS phone typing, deletion, formatted paste and registration payload',name)
    login(u,'081234560002')
    expect(u.locator('#auth-message')).to_contain_text('menunggu')
    login(a,'081234560001',remember=True)
    expect(a.locator('#app-shell')).to_be_visible()
    admin_open(a)
    a.locator('[data-action=approve]').click()
    a.locator('[data-action=reset]').wait_for()
    a.screenshot(path=str(ROOT/'.venv'/('v3-admin-'+name+'.png')))
    a.click('#admin-close')
    a.click('#logs-nav')
    expect(a.locator('#logs-list')).to_contain_text('Setujui akun')
    a.click('[data-log=login]')
    expect(a.locator('#logs-list .failed')).to_have_count(1)
    a.fill('#logs-name','@SARI_')
    a.click('#logs-apply')
    expect(a.locator('#logs-list li')).to_have_count(1)
    expect(a.locator('#logs-list')).to_contain_text('Akun yang dicoba @sari_demo')
    a.click('[data-log=username]')
    expect(a.locator('#logs-list')).to_contain_text('Daftar akun')
    a.click('#logs-clear')
    expect(a.locator('#logs-list')).to_contain_text('Masuk manual')
    a.screenshot(path=str(ROOT/'.venv'/('v3-logs-'+name+'.png')))
    a.click('#screen-nav')
    login(u,'+6281234560002')
    expect(u.locator('#dashboard')).to_be_visible()
    print('PASS approval and login',name)
    layout(u,'monthly')
    u.click('#mode-open')
    assert not u.is_visible('#open-admin')
    assert not u.is_visible('#logs-nav')
    u.click('#mode-close')
    record(u,'Pengamatan pagi')
    book(u,'Sari Demo')
    assert u.locator('#bird-rows button').count()==0
    u.click('#library-nav')
    expect(u.locator('#library')).to_be_visible()
    assert u.locator('[data-edit-journal]').count()==0
    u.click('#research-shortcut')
    expect(u.locator('#research-list')).to_be_visible()
    links = u.locator('#research-list .reading-entry > a')
    expected = {item['pdf'] for item in RESEARCH_PAPERS}
    assert links.count() == len(expected) == len(RESEARCH_PAPERS)
    assert set(links.evaluate_all('els=>els.map(a=>a.href)')) == expected
    u.locator('#research-list summary').first.click()
    expect(u.locator('#research-list h3').first).to_be_visible()
    layout(u,f'{len(expected)} PDF references')
    u.screenshot(path=str(ROOT/'.venv'/f'v3-reading-{name}.png'))
    a.click('#flock-nav')
    expect(a.locator('#count-sick')).to_have_text('2')
    expect(a.locator('#count-dead')).to_have_text('1')
    expect(a.locator('#record-open')).to_be_visible()
    expect(a.locator('#batch-open')).to_be_visible()
    expect(a.locator('#bird-rows .edit-record')).to_have_text('Edit')
    a.locator('#bird-rows .edit-record').first.click()
    expect(a.locator('#entry-sick')).to_have_value('2')
    expect(a.locator('#entry-dead')).to_have_value('1')
    a.fill('#entry-sick','1')
    a.fill('#entry-dead','0')
    a.fill('#entry-note','Koreksi admin')
    a.click('#entry-save')
    expect(a.locator('#bird-rows')).to_contain_text('Koreksi admin')
    expect(a.locator('#count-total')).to_have_text('1')
    expect(a.locator('#count-sick')).to_have_text('1')
    expect(a.locator('#count-dead')).to_have_text('0')
    expect(a.locator('#bird-rows .edit-record')).to_have_text('Edit')
    book(a,'Sari Demo','Admin Demo',sick=1,dead=0)
    print('PASS grouped counts, submission and correction by separate users in XLS',name)
    a.click('#library-nav')
    a.click('[data-edit-journal="KOR"]')
    a.fill('#journal-location','Lokasi pengujian')
    a.click('#journal-submit')
    expect(a.locator('#journal-dialog')).not_to_be_visible()
    u.click('#flock-nav')
    u.click('#library-nav')
    expect(u.locator('#library .papers')).to_contain_text('Lokasi pengujian')
    a.click('[data-edit-journal="KOR"]')
    a.click('#journal-reset')
    expect(a.locator('#journal-dialog')).not_to_be_visible()
    expect(a.locator('#library .papers')).not_to_contain_text('Lokasi pengujian')
    parity(u)
    print('PASS journals and 1023 sign combinations',name)

    u.reload()
    expect(u.locator('#app-shell')).to_be_visible()
    ctx=u.context
    u.close()
    u=open_page(browser,url+'#rekap',375,errors,ctx)
    expect(u.locator('#login-form')).to_be_visible()
    ctx=a.context
    a.close()
    a=open_page(browser,url,1100,errors,ctx)
    expect(a.locator('#app-shell')).to_be_visible()
    login(u,'081234560002',remember=True)
    expect(u.locator('#dashboard')).to_be_visible()
    u.click('#mode-open')
    u.click('#switch-mode')
    expect(u.locator('#storage-note')).to_contain_text('Pribadi')
    expect(u.locator('#count-total')).to_have_text('0')
    u.context.set_offline(True)
    record(u,'Pengamatan pribadi')
    book(u,'Sari Demo')
    u.context.set_offline(False)
    u.click('#mode-open')
    u.click('#switch-mode')
    expect(u.locator('#storage-note')).to_contain_text('Bersama')
    expect(u.locator('#bird-rows')).to_contain_text('Koreksi admin')
    expect(u.locator('#bird-rows')).not_to_contain_text('Pengamatan pribadi')
    print('PASS remember, session close, private offline XLS',name)
    admin_open(a)
    a.click('#admin-logs')
    a.click('[data-log=activity]')
    expect(a.locator('#logs-list')).to_contain_text('Kirim laporan')
    expect(a.locator('#logs-list')).to_contain_text('Edit catatan')
    expect(a.locator('#logs-list')).to_contain_text('Minta ekspor Excel')
    a.set_viewport_size({'width':360,'height':820})
    layout(a,'logs')
    assert a.locator('#logs-page').evaluate('d=>d.scrollWidth<=d.clientWidth+1')
    a.screenshot(path=str(ROOT/'.venv'/('v3-log-phone-'+name+'.png')))
    a.click('#logs-back')
    print('PASS admin-only log page, login, username, filter, shared activity',name)
    a.click('[data-action=reset]')
    a.locator('#temporary-password').wait_for()
    temp=a.text_content('#temporary-password')
    a.click('#temporary-close')
    a.click('#admin-close')
    u.reload()
    expect(u.locator('#login-form')).to_be_visible()
    login(u,'081234560002',temp)
    expect(u.locator('#password-dialog')).to_be_visible()
    assert not u.is_visible('#app-shell')
    u.fill('#password-current',temp)
    u.fill('#password-new',PWD+'new')
    u.fill('#password-confirm',PWD+'new')
    u.click('#password-submit')
    expect(u.locator('#login-form')).to_be_visible()
    login(u,'081234560002',PWD+'new')
    expect(u.locator('#app-shell')).to_be_visible()
    print('PASS reset, revoked session, password change',name)
    u.click('#screen-nav')

    u.set_input_files('#file', ROOT/'contoh/ayam.jpg')
    u.locator('#proof-option:not([hidden]), #status.error').first.wait_for(timeout=70000)
    assert u.locator('#proof-option').is_visible(), u.locator('#status').inner_text()
    expect(u.locator('#attach-photo')).not_to_be_checked()
    u.check('#attach-photo')
    u.fill('#coop','01')
    u.fill('#screen-healthy','1')
    u.click('#submit')
    expect(u.locator('#saved-message')).to_contain_text('bukti foto')
    u.click('#view-month')
    expect(u.locator('#count-total')).to_have_text('2')
    assert u.locator('#bird-rows .edit-record').count()==0
    layout(u,'worker photo')
    assert u.evaluate("Array.from(document.querySelectorAll('#flock .scroll')).every(el=>el.scrollWidth<=el.clientWidth+1)")
    u.screenshot(path=str(ROOT/'.venv'/('v3-worker-'+name+'.png')),full_page=True)
    u.click('.show-proof')
    expect(u.locator('#proof-image')).to_be_visible()
    assert u.evaluate("Math.max(document.getElementById('proof-image').naturalWidth,document.getElementById('proof-image').naturalHeight)<=480")
    expect(u.locator('#proof-remove')).not_to_be_visible()
    u.click('#proof-close')
    a.click('#flock-nav')
    expect(a.locator('#count-total')).to_have_text('2')
    expect(a.locator('#proof-usage')).to_be_visible()
    a.screenshot(path=str(ROOT/'.venv'/('v3-monthly-'+name+'.png')),full_page=True)
    a.set_viewport_size({'width':375,'height':820})
    layout(a,'mobile admin')
    assert a.evaluate("Array.from(document.querySelectorAll('#flock .scroll')).every(el=>el.scrollWidth<=el.clientWidth+1)")
    a.screenshot(path=str(ROOT/'.venv'/('v3-monthly-phone-'+name+'.png')),full_page=True)
    a.click('.show-proof')
    expect(a.locator('#proof-image')).to_be_visible()
    a.screenshot(path=str(ROOT/'.venv'/('v3-proof-'+name+'.png')))
    a.click('#proof-remove')
    expect(a.locator('.show-proof')).not_to_be_visible()
    expect(a.locator('#count-total')).to_have_text('2')
    print('PASS opt-in compressed photo, owner and admin access, standalone removal',name)
    delete_records(a,u,name)
    u.click('#screen-nav')
    u.click('#edit')
    u.click('#clear')
    u.click('#example')
    u.locator('#preview:not([hidden]), #status.error').first.wait_for(timeout=70000)
    assert u.is_visible('#preview'),u.inner_text('#status')
    expect(u.locator('#attach-photo')).not_to_be_visible()
    u.click('#submit')
    expect(u.locator('#report')).to_be_visible()
    assert u.locator('#matches a').count()>0
    if name=='chromium':
        assert u.evaluate("() => !!navigator.serviceWorker.controller")
        release[0]+=1
        u.click('#mode-open')
        u.click('#check-update')
        expect(u.locator('#check-update')).to_have_text('Muat versi terbaru',timeout=30000)
        u.click('#mode-close')
        expect(u.locator('#update-notice')).to_be_visible(timeout=30000)
        assert u.is_visible('#report')
        u.click('#apply-update')
        expect(u.locator('#update-notice')).not_to_be_visible()
        expect(u.locator('#app-shell')).to_be_visible()
        print('PASS service worker update with an unsaved report and no model downloads')
    u.click('#mode-open')
    if name=='chromium':
        u.context.set_offline(True)
    u.click('#logout')
    expect(u.locator('#login-form')).to_be_visible()
    if name=='chromium':
        assert u.evaluate("localStorage.getItem('dathafa.pending-logout')")=='1'
        u.context.set_offline(False)
        eventually(u,"!localStorage.getItem('dathafa.pending-logout')")
    assert u.evaluate("async () => (await fetch('/api/me')).status")==401
    assert not errors, errors
    print('PASS photo, report and logout',name)
    a.context.close()
    u.context.close()


def test_migration(browser,url,release):
    errors=[]
    release[0] = -1
    p = open_page(browser,url,375,errors)
    try:
        eventually(p,'!!navigator.serviceWorker.controller')
        assert p.evaluate("async () => !!(await caches.match('/static/mobile.js'))")
        release[0] = 0
        p.goto(url+'app-v3',wait_until='domcontentloaded')
        expect(p.locator('#login-form')).to_be_visible()
        eventually(p,"caches.match('/static/account.js').then(Boolean)")
        expect(p.locator('#login-form')).to_be_visible()
        assert not errors, errors
        print('PASS migration from original PythonAnywhere service worker')
    finally:
        p.context.close()
        release[0] = 0


def main():
    with sync_playwright() as pw:
        for name in sys.argv[1:] or ['chromium','webkit']:
            with TemporaryDirectory() as work:
                folder=Path(work)
                with patch('accounts.getpass',return_value=PWD):
                    manage_admin(folder,'admin','Admin Demo','081234560001','admin.demo')
                app = create_app(folder)
                release=[0]

                legacy = ROOT/'dist/DathafaApps-Flask.zip'
                @app.before_request
                def old_site():
                    if release[0] > 0 and request.path.endswith(('.onnx','.wasm','xlsx.full.min.js')):
                        return 'Large assets should be reused', 503
                    if release[0] != -1: return
                    name = request.path.strip('/') or 'index.html'
                    with ZipFile(legacy) as old:
                        path = 'site/mobile/www/'+name
                        if path in old.namelist():
                            return Response(old.read(path),mimetype=guess_type(name)[0] or 'application/octet-stream')

                @app.after_request
                def version(res):
                    if request.path=='/sw.js' and release[0]>0:
                        res.direct_passthrough=False
                        res.set_data(res.get_data().replace(b"const BUILD = '",b"const BUILD = 'demo2"))
                        res.headers.pop('ETag',None)
                    return res

                server=make_server('127.0.0.1',0,app,threaded=True)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                browser=getattr(pw,name).launch(**({'channel':'chrome'} if name=='chromium' else {}))
                try:
                    url='http://127.0.0.1:'+str(server.server_port)+'/'
                    if name=='chromium' and legacy.exists():
                        test_migration(browser,url,release)
                    public_download(name,browser,url)
                    scenario(name,browser,url,release)
                except Exception:
                    for n,c in enumerate(browser.contexts):
                        for p in c.pages:
                            print('Last screen',n,p.url,p.locator('#auth-message').text_content(timeout=1000))
                    raise
                finally:
                    browser.close()
                    server.shutdown()
                    server.server_close()
                    thread.join()


if __name__=='__main__':
    main()
