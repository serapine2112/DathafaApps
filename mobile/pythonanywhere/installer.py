from contextlib import closing
from datetime import datetime
from hashlib import file_digest, sha256
import ast
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, Request, HTTPRedirectHandler
from zipfile import ZipFile, BadZipFile

US = 'www.pythonanywhere.com'
EU = 'eu.pythonanywhere.com'
FOLDER = 'DathafaApps-Flask'
DATA = 'DathafaApps-data'
FILE = 'DathafaApps-Akun.zip'
WSGI = """from pathlib import Path
from runpy import run_path
base = Path.home() / 'DathafaApps-Flask'
release = (base / 'active').read_text().strip()
if not release.isalnum():
    raise RuntimeError('Versi tidak valid')
application = run_path(str(base / 'releases' / release / 'wsgi_entry.py'))['application']
"""


class SetupError(Exception):
    pass


class InvalidSettings(SetupError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Api:
    def __init__(self, user, site, token):
        if site not in (US, EU) or not re.fullmatch(r'[a-zA-Z0-9_-]+',user):
            raise SetupError('Identitas akun tidak dapat dipastikan. Jalankan di Bash PythonAnywhere.')
        if not token:
            raise SetupError('Buka Account > API token, buat token lalu buka konsol Bash BARU. '
                             'Tidak perlu menyalin token. Untuk cara manual tambahkan --manual.')
        self.base = 'https://' + site + '/api/v0/user/' + user + '/webapps/'
        self.domain = user.lower() + ('.eu.pythonanywhere.com' if site == EU else '.pythonanywhere.com')
        self.token = token

    def __call__(self, method, path='', **data):
        request = Request(self.base + path, method=method,
                          data=None if method == 'GET' else urlencode(data).encode(),
                          headers={'Authorization':'Token ' + self.token, 'Accept':'application/json'})
        try:
            with build_opener(NoRedirect()).open(request, timeout=55) as response:
                body = response.read()
                payload = json.loads(body) if body.lstrip().startswith((b'[',b'{')) else None
                if isinstance(payload,dict) and payload.get('status') == 'ERROR':
                    raise SetupError('Permintaan ditolak. Periksa tab Web akun PythonAnywhere.')
                if method == 'GET' and not isinstance(payload,(dict,list)):
                    raise SetupError('Jawaban API tidak lengkap. Periksa tab Web.')
                return payload
        except HTTPError as exc:
            if method == 'PATCH' and exc.code == 400:
                raise InvalidSettings('Pengaturan otomatis Force HTTPS ditolak (HTTP 400).') from None
            if exc.code == 409 and path.endswith('/reload/') and b'slow_startup_error' in exc.read(2048):
                print('Proses mulai masih berlangsung. Tunggu sebentar lalu periksa situs di tab Web.')
                return
            tip = {400:'Periksa domain dan versi Python di tab Web.',
                   401:'Periksa API token dan buka konsol Bash baru.',
                   403:'Periksa aktivasi akun. Cara manual juga tersedia.',
                   429:'Tunggu satu menit dan coba lagi.'}.get(exc.code,'Lihat tab Web dan error log.')
            raise SetupError(f'PythonAnywhere menolak {method} {path or "webapps"} (HTTP {exc.code}). {tip}') from None
        except (URLError, TimeoutError, ValueError):
            raise SetupError('Belum mendapat jawaban dari PythonAnywhere. Periksa tab Web sebelum mencoba lagi.') from None


def release_path(home):
    base = home / FOLDER
    if not (base / 'active').is_file():
        raise SetupError('Jalankan pemasangan terlebih dahulu.')
    tag = (base / 'active').read_text().strip()
    if not re.fullmatch('[a-f0-9]{16}',tag):
        raise SetupError('Penanda versi tidak valid.')
    folder = base / 'releases' / tag
    if not (folder / 'wsgi_entry.py').is_file() or folder.is_symlink():
        raise SetupError('Versi aktif DathafaApps tidak ditemukan. Periksa direktori releases.')
    return folder


def owned_wsgi(file):
    if not file.is_file():
        return False
    try:
        tree = ast.parse(file.read_text(encoding='utf-8-sig'))
    except (SyntaxError, UnicodeError):
        return False
    literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return ({FOLDER, 'active', 'releases', 'wsgi_entry.py', 'application'} <= literals and
            any(isinstance(n, ast.Name) and n.id == 'application' and isinstance(n.ctx, ast.Store)
                for n in ast.walk(tree)))


def backup_databases(home, automatic=False):
    data = home / DATA
    data.mkdir(mode=0o700, exist_ok=True)
    prefix = 'auto-backup-' if automatic else 'backup-'
    target = data / (prefix + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    with tempfile.TemporaryDirectory(dir=data) as tmp:
        snapshot = Path(tmp) / 'snapshot'
        snapshot.mkdir(mode=0o700)
        for path in sorted(data.glob('*.sqlite3')):
            if not path.is_file() or path.is_symlink():
                raise SetupError('Periksa berkas SQLite di direktori data sebelum melanjutkan.')
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)) as source, \
                 closing(sqlite3.connect(snapshot / path.name)) as dest:
                source.backup(dest)
                if dest.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise SetupError('Pemeriksaan cadangan gagal. Versi aktif tetap sama.')
        if automatic:
            (snapshot / '.auto-snapshot').write_text(target.name, encoding='ascii')
        snapshot.rename(target)
    print('Cadangan sebelum pembaruan tersimpan di', target)
    return target


def smoke(folder, test_data):

    code = """import os, runpy, sys
from pathlib import Path
expected = Path(os.environ['DATHAFA_SMOKE_TEST_DIR'])
app = runpy.run_path(sys.argv[1])['application']
assert Path(app.config['FLOCK_DB']).parent == expected
assert '/api/auth/login' in {rule.rule for rule in app.url_map.iter_rules()}
c = app.test_client()
assert c.get('/').status_code == 200
assert c.get('/api/monthly').status_code == 401
assert c.get('/sw.js').status_code == 200
"""
    env = {k:v for k,v in os.environ.items() if k!='API_TOKEN'}
    env.update(DATHAFA_SMOKE_TEST_DIR=str(test_data), DATHAFA_DATA_DIR=str(test_data))
    subprocess.run([sys.executable,'-I','-S','-B','-c',code,str(folder/'wsgi_entry.py')],
                   check=True, env=env)


def unpack(archive, home, expected=None):
    with archive.open('rb') as stream:
        tag = sha256()
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            tag.update(chunk)
    if expected and tag.hexdigest() != expected:
        raise SetupError('ZIP belum lengkap atau tidak cocok dengan rilis yang dikirim.')
    folder = home / FOLDER / 'releases' / tag.hexdigest()[:16]
    if folder.is_symlink():
        raise SetupError('Folder rilis tidak valid.')
    if not folder.exists():
        folder.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            build = Path(tmp) / 'site'
            with ZipFile(archive) as z:
                for entry in z.infolist():
                    if not entry.filename.startswith('site/') or entry.is_dir():
                        continue
                    path = PurePosixPath(entry.filename)
                    if '..' in path.parts or '\\' in entry.filename or ':' in entry.filename:
                        raise SetupError('Nama berkas ZIP tidak valid.')
                    dest = Path(tmp).joinpath(*path.parts)
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(entry) as source, dest.open('xb') as target:
                        shutil.copyfileobj(source,target)
            if expected:


                if not (build/'auto-v1').is_file() or not (build/'wsgi_entry.py').is_file():
                    raise SetupError('Rilis ini harus dipasang melalui Bash.')
                with archive.open('rb') as stream:
                    if file_digest(stream, 'sha256').hexdigest() != expected:
                        raise SetupError('Berkas berubah saat diproses.')
                (build/'.auto-release').write_text(expected, encoding='ascii')
            else:
                smoke(build,Path(tmp)/'data')
            build.rename(folder)
    elif not expected:
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            smoke(folder,Path(tmp)/'data')
    elif not (folder/'.auto-release').is_file() or (folder/'.auto-release').read_text() != expected:
        raise SetupError('Folder rilis sudah dipakai. Buat ulang paket.')
    return folder


def activate(home, folder):
    base = home / FOLDER
    (home / DATA).mkdir(mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=base,delete=False) as f:
        f.write(folder.name + '\n')
    Path(f.name).replace(base/'active')


def rotate_automatic(home, current, previous):
    data = home / DATA
    snapshots = []
    for path in data.glob('auto-backup-*'):
        if path.is_symlink() or not re.fullmatch('auto-backup-[0-9]{8}-[0-9]{6}-[0-9]{6}', path.name):
            continue
        marker = path / '.auto-snapshot'
        if marker.is_file() and marker.read_text(encoding='ascii') == path.name:
            snapshots.append(path)
    for path in sorted(snapshots, reverse=True)[2:]:
        if all(p.is_file() and (p.name == '.auto-snapshot' or p.suffix == '.sqlite3') for p in path.iterdir()):
            shutil.rmtree(path)
    releases = []
    for path in current.parent.iterdir():
        if path == current or path.is_symlink() or not re.fullmatch('[a-f0-9]{16}',path.name):
            continue
        marker = path / '.auto-release'
        if marker.is_file() and re.fullmatch(path.name + '[a-f0-9]{48}', marker.read_text(encoding='ascii')):
            releases.append(path)
    for path in sorted(releases, key=lambda p:(p == previous, (p/'.auto-release').stat().st_mtime_ns), reverse=True)[1:]:
        if path != release_path(home):
            shutil.rmtree(path)


def pending_release(root):
    base, home = root.parents[1], root.parents[2]
    request = base/'publish.json'
    if not request.is_file() or request.is_symlink() or request.stat().st_size > 512:
        return None
    spec = json.loads(request.read_text(encoding='utf-8'))
    if not isinstance(spec,dict) or spec.get('previous') != root.name or release_path(home) != root:
        return None
    digest = spec.get('sha256')
    if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}', digest) or digest[:16] == root.name:
        return None
    archive = home / FILE
    if archive.is_symlink() or archive.stat().st_size > 100*1024**2 or not has_admin(home):
        raise SetupError('Periksa paket dan instalasi awal.')

    with tempfile.TemporaryDirectory(dir=base) as tmp:
        claimed = Path(tmp)/'request'
        request.rename(claimed)
        if json.loads(claimed.read_text(encoding='utf-8')) != spec:
            raise SetupError('Permintaan berubah. Coba terbitkan ulang.')
        folder = unpack(archive, home, expected=digest)
        backup_databases(home, automatic=True)
        paths, modules = sys.path.copy(), set(sys.modules)
        try:
            app = runpy.run_path(str(folder/'wsgi_entry.py'),
                                 init_globals={'_starting_candidate':True})['application']
            with app.test_client() as client:
                with client.get('/') as page:
                    if page.status_code != 200 or b'auth-gate' not in page.data:
                        raise SetupError('Halaman masuk tidak dapat dimuat.')
                if client.get('/api/monthly').status_code != 401:
                    raise SetupError('Pemeriksaan izin gagal.')
            if release_path(home) != root:
                raise SetupError('Versi aktif sudah berubah.')
            activate(home,folder)
        except BaseException:
            sys.path[:] = paths
            for name in set(sys.modules) - modules:
                location = getattr(sys.modules.get(name), '__file__', None)
                if location and Path(location).is_relative_to(folder):
                    sys.modules.pop(name,None)
            raise
        try:
            rotate_automatic(home,folder,root)
        except (OSError, ValueError, SetupError):
            print('Periksa ruang untuk rilis dan cadangan sebelumnya.',file=sys.stderr)
        return app


def account(home, args, folder=None):
    root = folder or release_path(home)
    if args not in (['admin'], ['reset-admin'], ['backup']):
        raise SetupError('Gunakan admin, reset-admin atau backup.')
    if args != ['backup'] and not (root/'mobile/accounts.py').is_file():
        raise SetupError(f'Jalankan python3.13 ~/{FILE} upgrade dahulu.')
    paths, argv = sys.path.copy(), sys.argv
    previous = os.environ.get('DATHAFA_DATA_DIR')
    try:
        sys.path[:0] = [str(root / 'lib'), str(root / 'mobile'), str(root)]
        os.environ['DATHAFA_DATA_DIR'] = str(home / DATA)
        sys.argv = ['teamserver.py', *args]
        runpy.run_path(str(root / 'mobile/teamserver.py'), run_name='__main__')
    finally:
        sys.path[:] = paths
        sys.argv = argv
        if previous is None:
            os.environ.pop('DATHAFA_DATA_DIR', None)
        else:
            os.environ['DATHAFA_DATA_DIR'] = previous


def has_admin(home):
    db = home / DATA / 'access.sqlite3'
    if not db.is_file():
        return False
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=10)) as conn:
        table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounts'").fetchone()
        return bool(table and conn.execute(
            "SELECT 1 FROM accounts WHERE role='admin' AND status='active' LIMIT 1"
        ).fetchone())


def ensure_admin(home, folder):
    if not has_admin(home):
        print('Buat akun admin pertama di konsol ini. Saat mengetik kata sandi, karakter disembunyikan.')
        account(home,['admin'],folder)
        if not has_admin(home):
            raise SetupError('Admin belum tersedia. Aktivasi ditunda.')


def check_url(domain):
    for attempt in range(3):
        if attempt:
            time.sleep(2)
        try:
            with build_opener(NoRedirect()).open('https://' + domain + '/',timeout=6) as res:
                if b'DathafaApps' not in res.read(4096):
                    continue
            try:
                with build_opener(NoRedirect()).open('https://'+domain+'/api/me',timeout=6):
                    return False
            except HTTPError as exc:
                if exc.code == 401 and b'"error"' in exc.read(1024):
                    return True
        except (URLError, TimeoutError, OSError):
            continue
    return False


def reload_steps(domain):
    print(f'Buka Web > {domain}, aktifkan Force HTTPS lalu klik Reload.')
    print(f'Setelah Reload, buka https://{domain}/ dan masuk dengan akun admin.')


def reload_site(domain, api):
    try:
        api('POST',domain+'/reload/')
    except SetupError as exc:
        print('Kode aplikasi sudah siap.', exc)
        reload_steps(domain)
        return
    if check_url(domain):
        print(f'Situs merespons melalui HTTPS. Buka https://{domain}/ dan masuk dengan akun admin.')
    else:
        print('URL belum dapat diverifikasi dari konsol.')
        reload_steps(domain)


def upgrade(archive, home, domain, www, api=None):
    old = release_path(home)
    file = www / (domain.replace('.', '_') + '_wsgi.py')
    if not owned_wsgi(file):
        raise SetupError('WSGI DathafaApps tidak dikenali. Periksa tautan WSGI configuration file di tab Web. '
                         'Versi aktif dan WSGI tidak diubah.')
    print('Menyiapkan pembaruan dari versi', old.name)
    backup_databases(home)
    folder = unpack(archive,home)
    ensure_admin(home,folder)
    activate(home,folder)
    print('Versi siap dimuat. Berkas WSGI lama tetap dipakai.')
    if api and api.domain == domain:
        try:
            sites = api('GET')
            if isinstance(sites,list) and any(isinstance(site,dict) and
                    str(site.get('domain_name','')).lower() == domain for site in sites):
                config = api('GET',domain+'/')
                if isinstance(config,dict) and config.get('force_https') is True:
                    return reload_site(domain, api)
        except SetupError as exc:
            print(exc)
    reload_steps(domain)


def manual(archive, home, domain, www):
    if (home/FOLDER/'active').exists():
        return upgrade(archive,home,domain,www)
    file = www / (domain.replace('.', '_') + '_wsgi.py')
    if (home/DATA).exists():
        backup_databases(home)
    folder = unpack(archive,home)
    ensure_admin(home,folder)
    activate(home,folder)
    if owned_wsgi(file):
        print('WSGI DathafaApps sudah terpasang.')
    else:
        print('Mode manual. Salin blok ini ke konfigurasi WSGI aplikasi baru di tab Web.\n')
        print(WSGI)
    reload_steps(domain)


def deploy(archive, home, api, www, version):
    domain = api.domain
    if (home/FOLDER/'active').exists():
        return upgrade(archive,home,domain,www,api)
    file = www / (domain.replace('.', '_') + '_wsgi.py')
    sites = api('GET')
    if not isinstance(sites,list):
        raise SetupError('Daftar web app tidak tersedia.')
    exists = any(site.get('domain_name','').lower() == domain for site in sites)
    owned = owned_wsgi(file)
    if sites and not (exists and owned):
        raise SetupError('Sudah ada web app lain. Situs itu tidak diubah. Periksa tab Web dan panduan manual.')
    if not exists and file.exists() and not owned:
        raise SetupError('Konfigurasi WSGI lama ditemukan. Tidak ada berkas yang ditimpa.')
    config = {}
    if exists:
        config = api('GET',domain+'/')
        current = str(config.get('python_version') or '').lower().removeprefix('python').replace('.','')
        if current and 'python' + current != version:
            raise SetupError('Versi Python berbeda dari tab Web. Gunakan versi yang sama di Bash.')
        if config.get('virtualenv_path') or api('GET',domain+'/static_files/'):
            raise SetupError('Periksa virtualenv dan pemetaan berkas statis di tab Web sebelum memperbarui situs.')
    print('Memeriksa paket Flask dan berkas aplikasi…')
    if (home/DATA).exists():
        backup_databases(home)
    folder = unpack(archive,home)
    ensure_admin(home,folder)
    if not exists:
        api('POST',domain_name=domain,python_version=version)
        owned = owned_wsgi(file)
        if file.exists() and not owned:
            backup = home / FOLDER / 'wsgi-bawaan.py.txt'
            if not backup.exists():
                backup.write_bytes(file.read_bytes())


    manual_https = False
    if config.get('force_https') is not True:
        try:
            api('PATCH',domain+'/',force_https=True)
        except InvalidSettings as error:
            print(error)
            manual_https = True
    activate(home,folder)
    if not owned:
        file.write_text(WSGI,encoding='utf-8')
    if manual_https:
        reload_steps(domain)
        return
    reload_site(domain,api)


def main():
    os.umask(0o077)
    home = Path.home()
    if os.name != 'posix' or home.parent != Path('/home'):
        raise SetupError('Unggah ZIP ke folder utama Files PythonAnywhere. Jalankan dari konsol Bash di sana.')
    token = os.environ.pop('API_TOKEN','')
    args = sys.argv[1:]
    if args and args[0] in ('admin','reset-admin','backup'):
        return account(home,args)
    modes = [arg for arg in args if arg!='--eu']
    if modes not in ([], ['--manual'], ['upgrade']):
        raise SetupError(f'Gunakan python3.13 ~/{FILE} [upgrade | --manual | --eu | admin | reset-admin | backup]')
    archive = Path(sys.argv[0]).resolve()
    site = EU if '--eu' in args else (os.getenv('PYTHONANYWHERE_SITE') or US)
    if site == 'pythonanywhere.com':
        site = US
    if site not in (US,EU):
        raise SetupError('Identitas situs PythonAnywhere tidak dapat dipastikan.')
    domain = home.name.lower() + ('.eu.pythonanywhere.com' if site == EU else '.pythonanywhere.com')
    www = Path('/var/www')
    if modes == ['--manual']:
        return manual(archive,home,domain,www)
    if modes == ['upgrade']:
        api = Api(home.name,site,token) if token else None
        return upgrade(archive,home,domain,www,api)
    api = Api(home.name,site,token)
    version = f'python{sys.version_info.major}{sys.version_info.minor}'
    deploy(archive,home,api,www,version)


if __name__ == '__main__':
    try:
        main()
    except SetupError as exc:
        sys.exit(str(exc))
    except (EOFError, KeyboardInterrupt):
        sys.exit('Perintah terhenti. Periksa status di tab Web sebelum melanjutkan.')
    except (OSError,sqlite3.Error,subprocess.CalledProcessError,BadZipFile) as exc:
        sys.exit('Pemasangan atau perintah gagal. Cek ruang penyimpanan, versi Python dan tab Web. '
                 + type(exc).__name__)
