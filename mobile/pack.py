from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / 'dist' / 'Akun-v3'
SOURCE = DIST / 'DathafaApps-Source.zip'
SERVER = DIST / 'DathafaApps-Server.zip'
APK = DIST / 'DathafaApps-Android.apk'
APK_META = 'mobile/android/download.json'
APK_PATH = 'mobile/downloads/' + APK.name
WEB_FILES = [
    'static/theme.js','static/theme.css',
    'static/logs.js','static/logs.css','static/device.js',
    'static/qr.js','static/qr/qrcode.min.js','static/qr/jsqr.min.js','static/qr/LICENSE.txt',
    'static/reports.js','static/drive.js','static/account.css','static/account.js','static/journal.css','static/journal.js',
    'index.html','manifest.webmanifest','sw.js','contoh/ayam.jpg',
    *('static/' + name for name in [
        'icon-180.png','icon-192.png','icon-512.png','LICENSE.txt','app.js','chicken.svg',
        'flock.js','flock.css','icons.svg','knowledge.js','mobile.css','mobile.js','model.onnx',
        'records.js','screening.js','style.css','vision.js','ort/LICENSE.txt','ort/ort-wasm-simd.wasm',
        'ort/ort-wasm.wasm','ort/ort.wasm.min.js','sheetjs/xlsx.full.min.js','sheetjs/LICENSE.txt'])
]
SERVER_FILES = ['flock.py','proofs.py','excelreport.py','evidence.py','LICENSE','mobile/teamserver.py','mobile/accounts.py','mobile/journal.py',
                'mobile/web/download.html','mobile/activitylog.py','mobile/devices.py','mobile/whatsappalerts.py',
                'mobile/driveclient.py','mobile/driveauth.py']
DEPLOY_FILES = ['Caddyfile','Dockerfile','.dockerignore','compose.yaml','requirements.txt']


def source_files():
    files = [APK_META,'mobile/web/download.html','LICENSE','Buat Pembaruan.bat','Update Otomatis.bat','app.py','evidence.py','language.py','flock.py','proofs.py','excelreport.py','model.pt',
             'contoh/ayam.jpg','templates/index.html','templates/flock.html','requirements.txt']
    files += ['static/' + n for n in ('app.js','flock.js','flock.css','style.css','theme.js','theme.css','icons.svg','chicken.svg')]
    files += ['mobile/' + n for n in (
        'android/AndroidManifest.xml','android/MainActivity.java','android/PhotoProvider.java','android/build.py',
        'assets/detector.json','assets/model.onnx','web/mobile.js','web/mode.html','web/mobile.css','web/records.js',
        'web/screening.js','web/sw.js','web/vision.js','teamserver.py','exportmodel.py','buildweb.py','pack.py',
        'accounts.py','journal.py','web/reports.js','web/reports.html','testproofs.py','web/account.html','web/account.js','web/account.css',
        'web/journal.html','web/journal.css','web/journal.js','testaccounts.py','testattribution.py',
        'web/qr.js','web/logs.js','web/logs.html','web/logs.css','web/device.js','devices.py',
        'activitylog.py','testactivitylog.py','testlogsbrowser.py','testvision.py',
        'whatsappalerts.py','testwhatsapp.py','testgroups.py','testwhatsappbrowser.py',
        'driveauth.py','driveclient.py','web/drive.js','testdriveauth.py','testdriveclient.py',
        'testdriveproofs.py','testdrivebrowser.py','testios.py',
        'testqrbrowser.py','testmobile.py','testtheme.py','verifyrelease.py','release.py','README.md')]
    files += ['mobile/pythonanywhere/' + n for n in (
        'installer.py','wsgientry.py','build.py','testpackage.py','README.md','xlwt-LICENSE.rst',
        'watch.py','publishclient.py','testpublishclient.py','testwatch.py')]
    files += ['mobile/deploy/' + n for n in DEPLOY_FILES]
    files += ['mobile/vendor/' + n[7:] for n in WEB_FILES if n.startswith(('static/ort/','static/sheetjs/','static/qr/'))]
    return files


def source():
    with ZipFile(SOURCE, 'w', ZIP_DEFLATED) as out:
        for n in source_files():
            out.write(ROOT / n,n)


def web(out,prefix=''):
    for n in WEB_FILES:
        out.write(HERE / 'www' / n,prefix + n)
    out.write(SOURCE,prefix + 'source.zip')


def package_apk(out, prefix=''):


    metadata = (ROOT / APK_META).read_bytes()
    out.writestr(prefix + APK_META, metadata)
    if not APK.is_file():
        print('APK tidak tersedia. Halaman unduh hanya menawarkan versi web.')
        return
    data = APK.read_bytes()
    if sha256(data).hexdigest() != json.loads(metadata)['sha256']:
        raise ValueError('APK tidak sesuai dengan rilis Android terverifikasi. Periksa hasil build Android.')
    out.writestr(prefix + APK_PATH, data)


def package():
    DIST.mkdir(parents=True,exist_ok=True)
    source()
    with ZipFile(SERVER, 'w', ZIP_DEFLATED) as out:
        for n in DEPLOY_FILES:
            out.write(HERE / 'deploy' / n,n)
        for n in SERVER_FILES:
            out.write(ROOT / n,n)
        package_apk(out)
        out.write(HERE / 'README.md','README.md')
        web(out,'mobile/www/')
    (DIST / 'Panduan-DathafaApps-HP.md').write_bytes((HERE / 'README.md').read_bytes())
    (DIST / 'DathafaApps.url').write_text('[InternetShortcut]\nURL=https://dathafaapps.pythonanywhere.com/\n', encoding='ascii')
    (DIST / 'Unduh DathafaApps.url').write_text('[InternetShortcut]\nURL=https://dathafaapps.pythonanywhere.com/unduh\n', encoding='ascii')
    checksums = []
    for f in [APK,SOURCE,SERVER]:
        if f == APK and not f.exists():
            continue
        with ZipFile(f) as z:
            assert z.testzip() is None
            assert not any(n.endswith(('.p12','.dpapi','.sqlite3','.env','.jks')) for n in z.namelist())
            if f == APK:
                assert b'dathafaapps.pythonanywhere.com' in z.read('classes.dex')
                assert not any(n.startswith('assets/static/') for n in z.namelist())
        checksums.append(sha256(f.read_bytes()).hexdigest() + '  ' + f.name)
        print(f.name, f.stat().st_size)
    (DIST / 'SHA256-mobile.txt').write_text('\n'.join(checksums)+'\n', encoding='ascii')


if __name__ == '__main__':
    package()
