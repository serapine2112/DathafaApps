from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import sqlite3
import subprocess
import shutil
import sys
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import installer as ins
ZIP = HERE.parents[1] / 'dist' / 'Akun-v3' / ins.FILE
ADMIN = dict(username='adminsim',name='Admin Simulasi',phone='081200001234',password=secrets.token_urlsafe(18))
WORKER = dict(username='saridemo',name='Petugas Simulasi',phone='081200004321',password=secrets.token_urlsafe(18))
OLD_KEY = secrets.token_urlsafe(32)


class FakeService:
    def __init__(self, www):
        self.domain = 'simulasi.pythonanywhere.com'
        self.www = www
        self.file = www/'simulasi_pythonanywhere_com_wsgi.py'
        self.sites = []
        self.config = {}
        self.reloads = 0
        self.mutations = 0
        self.reject_https = False
        self.patches = 0

    def __call__(self, method, path='', **data):
        if method == 'GET':
            if not path:
                return self.sites
            if path.endswith('/static_files/'):
                return []
            return self.config
        self.mutations += 1
        if method == 'POST' and not path:
            assert not self.sites and data['domain_name']==self.domain
            assert data['python_version']=='python313'
            self.config['python_version'] = '3.13'
            self.sites.append(data)
            self.file.write_text('application = None')
        elif method == 'PATCH':
            self.patches += 1
            assert data == {'force_https':True}
            if self.reject_https:
                raise ins.InvalidSettings('HTTP 400')
            self.config.update(data)
        elif method == 'POST' and path.endswith('/reload/'):
            assert ins.owned_wsgi(self.file)
            self.reloads+=1
        else:
            raise AssertionError(method)


def test_api_interface():
    class Response(BytesIO):
        pass
    with patch.object(ins,'build_opener') as make:
        make.return_value.open.side_effect = [
            Response(b'<title>DathafaApps</title>'),
            HTTPError('https://demo.pythonanywhere.com/api/me',401,'Unauthorized',{},
                      Response(b'{"error":"Kode akses tidak berlaku."}'))]
        assert ins.check_url('demo.pythonanywhere.com')
    for site,domain in ((ins.US,'tes.pythonanywhere.com'),(ins.EU,'tes.eu.pythonanywhere.com')):
        api = ins.Api('Tes',site,'dummy')
        assert api.domain==domain
        with patch.object(ins,'build_opener') as make:
            http = make.return_value
            http.open.return_value = Response(b'[]')
            assert api('GET')==[]
            req = http.open.call_args.args[0]
            assert req.full_url == 'https://'+site+'/api/v0/user/Tes/webapps/'
            assert req.get_header('Authorization') == 'Token dummy'
            http.open.return_value = Response(b'{}')
            api('PATCH',domain+'/',force_https=True)
            req = http.open.call_args.args[0]
            assert req.get_method()=='PATCH' and req.data==b'force_https=True'
            http.open.side_effect = HTTPError(api.base+domain+'/',400,'Bad Request',{},Response(b'{}'))
            try:
                api('PATCH',domain+'/',force_https=True)
            except ins.InvalidSettings:
                pass
            else:
                raise AssertionError('PATCH HTTP 400 did not trigger manual fallback')
            http.open.side_effect = None
            http.open.return_value = Response(b'{"status":"ERROR"}')
            try:
                api('POST')
            except ins.SetupError:
                pass
            else:
                raise AssertionError('Application-level API failure was not detected')
    for host,token in [('example.org','dummy'),(ins.US,'')]:
        try:
            ins.Api('Tes',host,token)
        except ins.SetupError:
            continue
        raise AssertionError('Invalid configuration accepted')


def provision(home, api):
    with patch('builtins.input',side_effect=[ADMIN['name'],ADMIN['username'],ADMIN['phone']]), redirect_stdout(StringIO()) as log:
        ins.deploy(ZIP,home,api,api.www,'python313')
    assert ADMIN['password'] not in log.getvalue()
    assert ins.has_admin(home)
    return log.getvalue()


def test_fresh(home):
    www = home/'www'
    www.mkdir(parents=True)
    api = FakeService(www)
    api.reject_https = True
    output = provision(home,api)
    assert api.patches==1 and api.reloads==0 and 'Force HTTPS' in output and 'Reload' in output
    assert api.file.read_text()==ins.WSGI and ins.release_path(home).is_dir()
    assert (home/ins.FOLDER/'wsgi-bawaan.py.txt').read_text() == 'application = None'
    print('PASS fresh install and HTTP 400 manual HTTPS fallback')


def seed_previous_release(home):
    folder = home/ins.FOLDER/'releases'/('0'*16)
    folder.mkdir(parents=True)
    (folder/'wsgi_entry.py').write_text('application = None')
    ins.activate(home,folder)
    data = home/ins.DATA
    with closing(sqlite3.connect(data/'access.sqlite3')) as db, db:
        db.execute('CREATE TABLE users(name TEXT PRIMARY KEY COLLATE NOCASE, digest TEXT NOT NULL UNIQUE)')
        db.execute('INSERT INTO users VALUES(?,?)',('Petugas1',sha256(OLD_KEY.encode()).hexdigest()))
    day = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    with closing(sqlite3.connect(data/'kandang.sqlite3')) as db, db:
        db.execute("""CREATE TABLE records(id INTEGER PRIMARY KEY,date TEXT NOT NULL,bird TEXT NOT NULL,
                    coop TEXT NOT NULL,status TEXT NOT NULL,note TEXT NOT NULL,case_id TEXT NOT NULL)""")
        db.execute("INSERT INTO records VALUES(1,?,'LAMA','01','healthy','Data sebelum akun','')",(day,))
    return folder


def check_app(home,api):
    with patch.object(Path,'home',return_value=home):
        app = runpy.run_path(str(api.file))['application']
    assert app.config['FLOCK_DB'] == home/ins.DATA/'kandang.sqlite3'
    assert Path(sys.modules['flask'].__file__).is_relative_to(ins.release_path(home)/'lib')
    app.config.update(SERVER_NAME=api.domain,PREFERRED_URL_SCHEME='https',TESTING=True)
    admin = app.test_client()
    for path in ['/api/monthly','/api/monthly.xls','/api/admin/users','/api/journals']:
        assert admin.get(path).status_code == 401,path
    assert admin.get('/api/me',headers={'Authorization':'Bearer '+OLD_KEY}).status_code == 401
    assert admin.get('/DathafaApps-data/access.sqlite3').status_code==404
    assert admin.get('/static/../teamserver.py').status_code==404
    for path in ['/unduh/active','/unduh/../teamserver.py','/unduh/DathafaApps-Akun.zip',
                 '/unduh/access.sqlite3','/unduh/download.json','/unduh/other.apk']:
        assert admin.get(path).status_code == 404, path
    apk = ZIP.parent/'DathafaApps-Android.apk'
    url = '/unduh/' + apk.name
    page = admin.get('/unduh')
    assert page.status_code == 200 and b'Tambahkan ke Layar Utama' in page.data
    assert b'href="/app-v3"' in page.data and page.data == admin.get('/unduh/').data
    if apk.exists():
        data = apk.read_bytes()
        assert url.encode() in page.data and sha256(data).hexdigest().encode() in page.data
        with admin.get(url) as res:
            assert res.status_code == 200 and res.data == data
            assert res.mimetype == 'application/vnd.android.package-archive'
            assert res.headers['Content-Disposition'] == 'attachment; filename=' + apk.name
            assert res.headers['Cache-Control'] == 'no-cache'
            assert res.headers['X-Content-Type-Options'] == 'nosniff'
            assert admin.get(url, headers={'If-None-Match': res.headers['ETag']}).status_code == 304
        with admin.get(url, headers={'Range':'bytes=0-15'}) as res:
            assert res.status_code == 206 and res.data == data[:16]
        print('PASS public Android APK, SHA-256, attachment, partial download and iPhone guide')
    else:
        assert url.encode() not in page.data and admin.get(url).status_code == 404
    for path in ['/','/app-v3']:
        with admin.get(path) as res:
            assert res.status_code==200 and b'id="auth-gate"' in res.data
    with admin.get('/app-v3') as index:
        assert b'id="download-link"' in index.data and b'href="/unduh"' in index.data
        web_links = re.findall(r'(?:src|href)="(/static/v3/[^"]+)"', index.get_data(as_text=True))
        assert '/static/v3/mobile.js' in web_links
        assert all('/static/v3/theme.'+ext in web_links for ext in ('css','js'))
        assert b'data-theme="dark"' in index.data and b'data-desktop' not in index.data
        assert index.data.count(b'data-theme-toggle') == 2
    for path in web_links:
        with admin.get(path) as res:
            assert res.status_code == 200 and len(res.data)>0, path
    with admin.get('/sw.js') as sw:
        paths = json.loads(re.search(r'FILES\s*=\s*(\[.*?\]);',sw.get_data(as_text=True))[1])
    assert '/static/account.js' in paths and not any(p.startswith('/api/') for p in paths)
    assert not any(p.startswith('/unduh') or p.endswith('.apk') for p in paths)
    for path in paths + ['/source.zip']:
        with admin.get(path) as res:
            assert res.status_code==200 and len(res.data)>0,path
            if path.endswith('.wasm'):
                assert res.mimetype=='application/wasm'
    login = admin.post('/api/auth/login',json={**ADMIN,'remember':True})
    assert login.status_code==200 and login.json['user']['role']=='admin' and 'token' not in login.json
    cookie = login.headers['Set-Cookie']
    assert all(s in cookie for s in ('Secure','HttpOnly','Max-Age=2592000'))
    summary = admin.get('/api/monthly').json
    old = summary['birds'][0]
    assert old['bird']=='LAMA' and old['note']=='Data sebelum akun' and not old['reporter']

    worker = app.test_client()
    assert worker.post('/api/auth/register',json={**WORKER,'role':'admin'}).status_code==201
    assert worker.post('/api/auth/login',json=WORKER).status_code==403
    pending = next(u for u in admin.get('/api/admin/users').json['users'] if u['status']=='pending')
    assert pending['role']=='user' and 'password_hash' not in pending
    assert admin.post(f"/api/admin/users/{pending['id']}/status",json={'status':'active'}).status_code==200
    login = worker.post('/api/auth/login',json=WORKER)
    assert login.status_code==200 and 'Max-Age' not in login.headers['Set-Cookie']
    assert worker.get('/api/admin/users').status_code==403
    assert worker.get('/api/admin/logs').status_code==403
    assert worker.get('/api/admin/devices').status_code==403
    assert worker.get('/api/admin/whatsapp').status_code==403
    assert admin.get('/api/admin/whatsapp').json['configured'] is False
    assert worker.get('/api/admin/drive').status_code==403
    assert admin.get('/api/admin/drive').json['configured'] is False
    assert admin.get('/drive/callback').headers['Referrer-Policy']=='no-referrer'
    assert '/static/v3/drive.js' in web_links
    assert worker.post('/api/me/device',json={'label':'Kandang 02'}).status_code==200
    connected = admin.get('/api/admin/devices').json['devices']
    session = next(row for row in connected if row['username']==WORKER['username'])
    assert session['device']=='Kandang 02' and session['online'] and not session['current']
    assert worker.put('/api/admin/journals/KOR',json={}).status_code==403
    record = dict(date=summary['today'],coop='02',bird='BARU',status='sick',reporter='Palsu')
    assert worker.post('/api/records',json=record).status_code==403
    assert worker.post('/api/population',json={}).status_code==403
    assert worker.post('/api/reports',json=record).status_code==400
    del record['reporter']
    record['case_id']='DA-FFEE0001'
    assert worker.post('/api/reports',json=record).status_code==201
    assert worker.post('/api/reports',json=record).status_code==409
    assert worker.get('/api/monthly').json['totals']['sick']==1
    saved = next(r for r in admin.get('/api/monthly').json['history'] if r['bird']=='BARU')
    assert saved['reporter']==WORKER['name'] and saved['reporter_id']==pending['id']
    history = admin.get('/api/admin/logs',query_string={'username':WORKER['username']})
    assert history.status_code==200 and 'no-store' in history.headers['Cache-Control']
    assert {row['category'] for row in history.json['items']} == {'login','activity','username'}
    assert any(row['action']=='Kirim laporan' and row['success'] for row in history.json['items'])
    assert WORKER['password'].encode() not in history.data and record['case_id'].encode() not in history.data
    with admin.get('/api/monthly.xls') as book:
        assert book.data.startswith(bytes.fromhex('D0CF11E0'))
        assert all(x in book.data for x in (b'Pelapor',b'Data lama',WORKER['name'].encode()))
    counts = dict(sick=2,dead=1)
    batch = dict(date=summary['today'],coop='GROUP',count=30)
    assert admin.post('/api/population',json=batch).status_code==201
    group = dict(date=batch['date'],coop=batch['coop'],case_id='DA-07001234',counts=counts)
    assert worker.post('/api/reports',json=group).status_code==201
    ledger = worker.get('/api/monthly?coop=GROUP').json
    group_summary = ledger['totals']
    assert [group_summary[k] for k in ('healthy','sick','dead','total')]==[27,2,1,30]
    for entry in ledger['history']:
        assert admin.delete('/api/records/'+str(entry['id']),json={'previous':entry}).status_code==200
    print('PASS grouped records, primary WhatsApp dashboard and disabled-by-default alerts')
    assert worker.post('/api/auth/logout',json={}).status_code==200
    assert worker.get('/api/me').status_code==401
    assert all(row['id'] != session['id'] for row in admin.get('/api/admin/devices').json['devices'])
    events = admin.get('/api/admin/logs',query_string={'device':session['id']}).json['items']
    assert any(event['action']=='Keluar' and event['device']=='Kandang 02' for event in events)

    origin = 'https://appassets.androidplatform.net'
    phone = app.test_client()
    assert phone.options('/api/records',headers={'Origin':origin}).status_code == 204
    login = phone.post('/api/auth/login',headers={'Origin':origin},json=WORKER)
    hdr = {'Origin':origin,'Authorization':'Bearer '+login.json['token']}
    res = phone.get('/api/me',headers=hdr)
    assert res.json['user']['name']==WORKER['name'] and res.headers['Access-Control-Allow-Origin']==origin
    assert phone.post('/api/auth/logout',headers=hdr,json={}).status_code==200
    assert phone.get('/api/me',headers=hdr).status_code==401
    assert admin.post('/api/auth/logout',json={}).status_code==200
    assert admin.get('/api/monthly').status_code==401
    print('PASS WSGI, /app-v3,',len(paths),'assets, login, roles, reporter, XLS, Android CORS, logout')


def test_upgrade(home):
    www = home/'www'
    www.mkdir(parents=True)
    api = FakeService(www)
    api.sites = [{'domain_name':api.domain}]
    api.config = {'python_version':'3.13','force_https':True}
    api.file.write_text('Situs lama')
    for previous in (None,True):
        if previous:
            old = seed_previous_release(home)
        try:
            ins.deploy(ZIP,home,api,www,'python313')
        except ins.SetupError:
            pass
        else:
            raise AssertionError('Existing site must be preserved')
        assert api.file.read_text()=='Situs lama' and not api.mutations
    assert ins.release_path(home)==old
    custom = ins.WSGI.replace('application = run_path(', '\napplication = run_path(\n    ').replace(
        "'wsgi_entry.py'))", "'wsgi_entry.py')\n)")
    api.file.write_text(custom)
    provision(home,api)
    assert api.file.read_text()==custom and api.reloads==1 and api.mutations==1
    assert ins.release_path(home)!=old and old.exists()
    data = home/ins.DATA
    snapshots = list(data.glob('backup-*'))
    assert len(snapshots)==1
    with closing(sqlite3.connect(snapshots[0]/'access.sqlite3')) as db:
        assert db.execute('SELECT name FROM users').fetchone()==('Petugas1',)
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='accounts'").fetchone()
    with closing(sqlite3.connect(snapshots[0]/'kandang.sqlite3')) as db:
        assert db.execute('SELECT bird FROM records').fetchall()==[('LAMA',)]
        assert len(db.execute('PRAGMA table_info(records)').fetchall())==7
    check_app(home,api)
    current = ins.release_path(home)
    with patch('builtins.input',side_effect=AssertionError('No new admin prompt expected')):
        ins.upgrade(ZIP,home,api.domain,www,api)
    assert api.reloads==2 and api.patches==0 and api.file.read_text()==custom
    assert len(list(data.glob('backup-*')))==2 and ins.release_path(home)==current
    with closing(sqlite3.connect(data/'access.sqlite3')) as db:
        assert db.execute('SELECT count(*) FROM accounts').fetchone()==(2,)
    with closing(sqlite3.connect(data/'kandang.sqlite3')) as db:
        assert db.execute('SELECT bird,reporter FROM records ORDER BY id').fetchall()==[
            ('LAMA',None),('BARU',WORKER['name'])]
    print('PASS unrelated site guard, custom WSGI, pre-upgrade backup, data continuity, idempotent upgrade')
    test_auto_release(home)


def test_auto_release(home):
    original = ins.release_path(home)
    assert (original / 'auto-v1').read_text().strip() == '1'
    base, data = home/ins.FOLDER, home/ins.DATA
    uploaded = home/ins.FILE
    def restart(expected, checksum=None):
        current = ins.release_path(home)
        if checksum:
            (base / 'publish.json').write_text(json.dumps(
                dict(previous=current.name,sha256=checksum)),encoding='utf-8')
        script = """import runpy, sys
app=runpy.run_path(sys.argv[1])['application']
with app.test_client() as c:
    assert c.get('/api/monthly').status_code==401
    with c.get('/') as page:
        assert page.status_code==200 and page.headers['X-Dathafa-Release']==sys.argv[2]
"""
        result = subprocess.run([sys.executable,'-I','-S','-B','-c',script,str(current/'wsgi_entry.py'),expected],
                                capture_output=True)
        assert result.returncode == 0, result.stderr.decode('utf-8',errors='replace')
        assert ins.release_path(home).name == expected
    uploaded.write_bytes(b'incomplete')
    restart(original.name,'f'*64)
    assert len(list(data.glob('auto-backup-*')))==0
    with ZipFile(uploaded,'w') as z:
        z.writestr('site/wsgi_entry.py',"raise RuntimeError('test: broken candidate')")
        z.writestr('site/auto-v1','1')
    broken = sha256(uploaded.read_bytes()).hexdigest()
    restart(original.name,broken)
    assert original.exists()
    for number in range(2):
        shutil.copyfile(ZIP, uploaded)
        with ZipFile(uploaded,'a') as z:
            z.comment = f'Simulated fresh build {number}'.encode('ascii')
        tag = sha256(uploaded.read_bytes()).hexdigest()
        restart(tag[:16],tag)
        assert not (base/'publish.json').exists()
    restart(tag[:16])
    assert original.exists() and len(list(data.glob('backup-*')))==2
    assert len(list(data.glob('auto-backup-*')))==2
    assert len(list((base/'releases').glob('*/.auto-release')))==2
    with closing(sqlite3.connect(data/'access.sqlite3')) as db:
        assert db.execute('SELECT count(*) FROM accounts').fetchone()==(2,)
    with closing(sqlite3.connect(data/'kandang.sqlite3')) as db:
        assert db.execute('SELECT bird FROM records ORDER BY id').fetchall()==[('LAMA',),('BARU',)]
    print('PASS automatic publication, partial ZIP rejection, bad startup fallback, data and rotation')


if __name__=='__main__':
    print('Simulasi lokal tanpa koneksi ke hosting. Python',sys.version.split()[0], 'SQLite', sqlite3.sqlite_version)
    with ZipFile(ZIP) as z:
        assert z.read('__main__.py') == (HERE/'installer.py').read_bytes()
        assert z.testzip() is None
    test_api_interface()
    with tempfile.TemporaryDirectory() as tmp, patch.object(ins,'check_url',return_value=True), \
            patch('getpass.getpass',return_value=ADMIN['password']):
        test_upgrade(Path(tmp)/'existing')
        test_fresh(Path(tmp)/'fresh')
