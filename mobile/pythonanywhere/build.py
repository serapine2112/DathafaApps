from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
from pack import DIST, WEB_FILES, SERVER_FILES, package_apk

RELEASE = DIST
OUT = RELEASE / 'DathafaApps-Akun.zip'
PACKAGES = ('flask','werkzeug','blinker','click','colorama','markupsafe','itsdangerous','jinja2','xlwt')


def dependencies(out):

    versions = []
    for package in PACKAGES:
        dist = distribution(package)
        versions.append(package + '==' + dist.version)
        license_found = False
        for f in dist.files:
            if '..' in f.parts or '__pycache__' in f.parts:
                continue
            is_license = 'license' in f.name.lower()
            is_module = f.parts[0] == package and (f.suffix in ('.py','.g','.css','.js','.png') or is_license)
            if not is_module and not (f.parts[0].endswith('.dist-info') and (f.name == 'METADATA' or is_license)):
                continue
            if is_license:
                license_found = True
            out.write(dist.locate_file(f),'site/lib/' + str(f).replace('\\','/'))
        if package == 'xlwt':
            out.write(HERE/'xlwt-LICENSE.rst','site/lib/xlwt/LICENSE.rst')
        elif not license_found:
            raise RuntimeError(f'Lisensi {package} belum disertakan')
    out.writestr('site/requirements.txt','\n'.join(versions)+'\n')


def package():
    RELEASE.mkdir(parents=True,exist_ok=True)
    with ZipFile(OUT,'w',ZIP_DEFLATED) as z:
        z.write(HERE/'installer.py','__main__.py')
        z.write(HERE/'README.md','README.md')
        z.write(HERE/'wsgientry.py','site/wsgi_entry.py')
        z.write(HERE/'installer.py','site/upgrade_support.py')
        z.writestr('site/auto-v1', '1\n')
        for name in SERVER_FILES:
            z.write(ROOT/name,'site/'+name)
        package_apk(z,'site/')
        for name in WEB_FILES:
            z.write(HERE.parent/'www'/name,'site/mobile/www/'+name)
        z.write(DIST / 'DathafaApps-Source.zip','site/mobile/www/source.zip')
        dependencies(z)
    shutil.copy2(HERE/'README.md',RELEASE/'Panduan-Flask-Gratis.md')
    with ZipFile(OUT) as z:
        size = sum(f.file_size for f in z.infolist())
        assert z.testzip() is None
        assert not any(name.endswith(('.env','.sqlite3','.p12','.dpapi','.pyc','.pyd','.so','.key','.pem')) for name in z.namelist())
        assert OUT.stat().st_size < 100*1024**2
        assert size + OUT.stat().st_size < 250*1024**2
    digest = sha256(OUT.read_bytes()).hexdigest()
    (RELEASE/'SHA256-Flask.txt').write_text(digest+'  '+OUT.name+'\n',encoding='ascii')
    print(f'{OUT.name}: {OUT.stat().st_size:,} bytes, extracted {size:,} bytes, sha256 {digest}')


if __name__=='__main__':
    package()
