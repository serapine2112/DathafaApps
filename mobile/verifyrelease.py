from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import os
import sys
import json
import subprocess
import re
import socket
import time
import urllib.request
import urllib.error

import yaml
import secrets
from http.cookiejar import CookieJar

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist' / 'Akun-v3'


def smoke():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        app = root / 'server'
        with ZipFile(DIST / 'DathafaApps-Server.zip') as z:
            z.extractall(app)
        with ZipFile(DIST / 'DathafaApps-Source.zip') as z:
            assert not any(name.endswith('.apk') for name in z.namelist())
            z.extractall(root / 'source')
        assert (app/'mobile/www/source.zip').read_bytes() == (DIST/'DathafaApps-Source.zip').read_bytes()
        assert (root/'source/mobile/release.py').exists()
        assert (root / 'source/mobile/android/MainActivity.java').is_file()
        settings = yaml.safe_load((app / 'compose.yaml').read_text(encoding='utf-8'))
        assert settings['services']['app']['volumes'] == ['records:/data']
        assert 'ports' not in settings['services']['app']
        assert (app / '.dockerignore').is_file()
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port = s.getsockname()[1]
        url = 'http://127.0.0.1:' + str(port)
        env = dict(os.environ,DATHAFA_BIND='127.0.0.1', DATHAFA_DATA_DIR=str(root/'team'), PORT=str(port),
                   PYTHONUTF8='1')
        cmd = [sys.executable,'-I','mobile/teamserver.py']

        def cli(*args):
            return subprocess.check_output(cmd+list(args),cwd=app,env=env,text=True).strip()

        credentials = dict(username='adminuji',phone='081200000011',password=secrets.token_urlsafe(24))
        setup = """import os, sys
from unittest.mock import patch
sys.path.insert(0,os.path.abspath('mobile'))
from teamserver import manage_admin, DEFAULT
with patch('accounts.getpass', return_value=sys.stdin.read()):
    manage_admin(DEFAULT, 'admin', 'Admin Pengujian', '081200000011', 'adminuji')
"""
        subprocess.run([sys.executable,'-I','-c',setup], cwd=app,env=env,text=True,
                       input=credentials['password'],check=True)
        session = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()),
                                              urllib.request.ProxyHandler({}))
        p = subprocess.Popen(cmd+['serve'],cwd=app,env=env)
        try:
            def read(path, *, payload=None):
                req = urllib.request.Request(url+path,headers={'Content-Type':'application/json','Origin':url},
                          data=json.dumps(payload).encode() if payload is not None else None)
                with session.open(req,timeout=10) as response:
                    assert response.status in (200,201)
                    return response.read()

            for i in range(20):
                try:
                    assert b'DathafaApps' in read('/')
                    break
                except urllib.error.URLError:
                    assert p.poll() is None
                    time.sleep(.3)
            else:
                raise AssertionError('Waitress startup')
            sw = read('/sw.js').decode()
            paths = json.loads(re.search('FILES = (.*?);',sw)[1])
            for path in paths+['/source.zip']:
                assert read(path) == (app/'mobile/www'/path[1:]).read_bytes()
            assert b'auth-gate' in read('/app-v3')
            page = read('/unduh')
            assert b'Tambahkan ke Layar Utama' in page and b'href="/app-v3"' in page
            apk = DIST / 'DathafaApps-Android.apk'
            if apk.exists():
                assert b'id="download-apk"' in page and read('/unduh/'+apk.name) == apk.read_bytes()
            else:
                assert b'id="download-apk"' not in page
            assert json.loads(read('/api/auth/login',payload=credentials))['user']['role']=='admin'
            assert json.loads(read('/api/me'))['user']['name']=='Admin Pengujian'
            day = json.loads(read('/api/monthly'))['today']
            read('/api/population',payload=dict(prefix='T',coop='08',count=5,date=day))
            read('/api/records',payload=dict(bird='T-0001',coop='08',date=day,status='sick'))
            totals = json.loads(read('/api/monthly?coop=08'))['totals']
            assert totals == dict(total=5,healthy=4,sick=1,dead=0,ever_sick=1)
            assert read('/api/monthly.xls')[:4]==bytes.fromhex('D0CF11E0')
            folder = Path(cli('backup'))
            assert (folder/'access.sqlite3').is_file() and (folder/'kandang.sqlite3').is_file()
            read('/api/auth/logout',payload={})
            try:
                read('/api/monthly')
                raise AssertionError('logout failed')
            except urllib.error.HTTPError as e:
                assert e.code == 401
            print('PASS Waitress from ZIP,',len(paths),'web assets, source, login, write, read, XLS, backup and logout')
        finally:
            p.terminate()
            p.wait(10)


if __name__ == '__main__':
    smoke()
