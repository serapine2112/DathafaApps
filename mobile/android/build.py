import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEB = HERE.parent / 'www'
LOCAL = Path(os.environ['LOCALAPPDATA'])
SDK = Path(os.getenv('ANDROID_HOME') or LOCAL / 'Android/Sdk')
JDK = Path(os.getenv('DATHAFA_JDK') or r'C:\Program Files\Android\Android Studio\jbr')
TOOLS = SDK / 'build-tools/36.0.0'
PLATFORM = SDK / 'platforms/android-37.0/android.jar'
DIST = ROOT / 'dist' / 'Akun-v3'
ENV = dict(os.environ, JAVA_HOME=str(JDK))
ENV['PATH'] = str(JDK / 'bin') + os.pathsep + ENV['PATH']


def call(*args, capture=False):
    result = subprocess.run([str(v) for v in args], env=ENV, check=True,
                            stdout=subprocess.PIPE if capture else None)
    return result.stdout.decode('utf-8', errors='replace') if capture else ''


class Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('address', ctypes.c_void_p)]


def dpapi(value, protect):
    src = ctypes.create_string_buffer(value)
    data = Blob(len(value), ctypes.addressof(src))
    output = Blob()
    lib = ctypes.windll.crypt32
    func = lib.CryptProtectData if protect else lib.CryptUnprotectData
    if not func(ctypes.byref(data), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output.address, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(output.address))


def signing_key():
    folder = LOCAL / 'DathafaApps/signing'
    folder.mkdir(parents=True, exist_ok=True)
    ks, vault = folder / 'release.p12', folder / 'release.dpapi'
    if not vault.exists():
        if ks.exists():
            raise RuntimeError("Pulihkan release.dpapi untuk memakai kunci yang sudah ada")
        with vault.open('xb') as out:
            out.write(dpapi(secrets.token_hex(24).encode(), True))
    ENV['DATHAFA_KS'] = dpapi(vault.read_bytes(), False).decode('ascii')
    if not ks.exists():
        call(JDK / 'bin/keytool.exe', '-genkeypair', '-keystore', ks, '-storetype', 'PKCS12',
             '-storepass:env', 'DATHAFA_KS', '-alias', 'dathafa', '-keyalg', 'RSA',
             '-keysize', '3072', '-validity', '10000', '-dname', 'CN=DathafaApps, C=ID')
    return ks


def build(out):
    drawable = out / 'res/drawable-nodpi'
    drawable.mkdir(parents=True)
    shutil.copy2(WEB / 'static/icon-192.png', drawable / 'dathafa.png')
    resources = out / 'compiled.zip'
    base = out / 'base.apk'
    call(TOOLS / 'aapt2.exe', 'compile', '--dir', out / 'res', '-o', resources)
    call(TOOLS / 'aapt2.exe', 'link', '-I', PLATFORM, '--manifest', HERE / 'AndroidManifest.xml',
         '-o', base, resources)
    classes = out / 'classes'
    classes.mkdir()
    boot = str(PLATFORM) + os.pathsep + str(TOOLS / 'core-lambda-stubs.jar')
    call(JDK / 'bin/javac.exe', '-source', '8', '-target', '8', '-encoding', 'UTF-8',
         '-bootclasspath', boot, '-d', classes, *HERE.glob('*.java'))
    with zipfile.ZipFile(out / 'classes.jar', 'w') as jar:
        for p in classes.rglob('*.class'):
            jar.write(p, p.relative_to(classes).as_posix())
    call(TOOLS / 'd8.bat', '--release', '--lib', PLATFORM, '--min-api', 31,
         '--output', out, out / 'classes.jar')
    with zipfile.ZipFile(base, 'a', zipfile.ZIP_DEFLATED) as apk:
        apk.write(out / 'classes.dex', 'classes.dex')
    aligned = out / 'aligned.apk'
    call(TOOLS / 'zipalign.exe', '-f', '-p', 4, base, aligned)
    target = out / 'DathafaApps-Android.apk'
    call(TOOLS / 'apksigner.bat', 'sign', '--ks', signing_key(), '--ks-key-alias', 'dathafa',
         '--ks-pass', 'env:DATHAFA_KS', '--v4-signing-enabled', 'false', '--out', target, aligned)
    ENV.pop('DATHAFA_KS')
    certs = call(TOOLS / 'apksigner.bat', 'verify', '--print-certs', target, capture=True)
    fingerprint = '5e580c1c427e437d16297fb411bcd4d602709ae5702ec868e063516c593d95e7'
    if 'Signer #1 certificate SHA-256 digest: ' + fingerprint not in certs:
        raise RuntimeError('Sertifikat APK berbeda dari rilis DathafaApps. Unduhan tidak diubah.')
    call(TOOLS / 'zipalign.exe', '-c', 4, target)
    info = call(TOOLS / 'aapt.exe', 'dump', 'badging', target, capture=True)
    print('\n'.join(re.findall(r"^(?:package:|sdkVersion:|targetSdkVersion:|launchable-activity:).*", info, re.M)))
    if "sdkVersion:'31'" not in info or "targetSdkVersion:'36'" not in info:
        raise RuntimeError('SDK manifest salah')
    version = re.search(r"package: name='id\.dathafa\.apps'.*?versionName='([^']+)'", info)
    if not version:
        raise RuntimeError('Paket Android bukan id.dathafa.apps')
    DIST.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, DIST / target.name)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (HERE / 'download.json').write_text(json.dumps({'version': version[1], 'sha256': digest})+'\n', encoding='ascii')
    print(target.name, target.stat().st_size, digest)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT / '.venv', prefix='android-') as temp:
        build(Path(temp))
