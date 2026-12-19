import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from threading import Lock
from flask import Flask, g, request, jsonify, render_template, send_from_directory, abort

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from flock import flock, DATA
from accounts import install_auth, manage_admin, AccountError
from journal import install_journal
from proofs import install_proofs
from whatsappalerts import install_whatsapp
from driveauth import install_drive

ANDROID = 'https://appassets.androidplatform.net'
APK_NAME = 'DathafaApps-Android.apk'
DEFAULT = Path(os.environ.get('DATHAFA_DATA_DIR') or DATA / 'team')


def create_app(folder=DEFAULT):
    folder = Path(folder)
    app = Flask(__name__, static_folder=None, template_folder='web')
    app.config.update(FLOCK_DB=folder / 'kandang.sqlite3', FLOCK_REQUIRE_PREVIOUS=True, MAX_CONTENT_LENGTH=65536)
    app.register_blueprint(flock)
    install_auth(app, folder)
    install_drive(app, folder)
    install_proofs(app)
    install_journal(app, folder)
    install_whatsapp(app, folder)
    writer = Lock()
    www = HERE / 'www'
    apk_dir = HERE / 'downloads'
    if not apk_dir.is_dir() and (HERE / 'pack.py').is_file():
        apk_dir = HERE.parent / 'dist' / 'Akun-v3'
    apk = apk_dir / APK_NAME
    apk_info = json.loads((HERE / 'android/download.json').read_text(encoding='ascii'))
    available = apk.is_file() and sha256(apk.read_bytes()).hexdigest() == apk_info['sha256']

    @app.before_request
    def record_lock():
        if request.blueprint != 'flock' or request.method not in ('POST', 'PUT', 'DELETE'):
            return
        if request.endpoint != 'flock.submit_report' and g.user['role'] != 'admin':
            return jsonify(error='Hanya admin yang bisa mengedit rekap. Kirim laporan lewat Skrining.'), 403
        writer.acquire()
        g.writing = True

    @app.teardown_request
    def release(_):
        if g.pop('writing', False):
            writer.release()

    @app.after_request
    def headers(res):

        release(None)
        res.headers['X-Content-Type-Options'] = 'nosniff'
        res.headers['X-Frame-Options'] = 'DENY'
        res.headers['Referrer-Policy'] = 'same-origin'
        if request.path == '/drive/callback':
            res.headers['Referrer-Policy'] = 'no-referrer'
            res.headers['Cache-Control'] = 'no-store'
        elif request.path.startswith('/api/'):
            res.headers['Cache-Control'] = 'private, no-store'
            res.vary.add('Origin')
            if request.headers.get('Origin') == ANDROID:
                res.headers.update({'Access-Control-Allow-Origin':ANDROID,
                    'Access-Control-Allow-Methods':'GET, POST, PUT, DELETE, OPTIONS',
                    'Access-Control-Allow-Headers':'Authorization, Content-Type',
                    'Access-Control-Max-Age':'600'})
        else:
            res.headers['Cache-Control'] = 'no-cache'
        return res

    @app.get('/unduh', strict_slashes=False)
    def download_page():
        return render_template('download.html', release=apk_info if available else None,
                               size_kb=round(apk.stat().st_size / 1000) if available else 0)

    @app.get('/unduh/' + APK_NAME)
    def download_android():
        if not available:
            abort(404)
        return send_from_directory(apk_dir, APK_NAME, as_attachment=True, download_name=APK_NAME,
                                   mimetype='application/vnd.android.package-archive',
                                   etag=apk_info['sha256'], conditional=True)

    @app.get('/app-v3')
    @app.get('/')
    @app.get('/<path:path>')
    def web(path='index.html'):
        if path.startswith('static/v3/'):
            path = 'static/' + path[len('static/v3/'):]
        if path == 'source.zip' and not (www / path).is_file():
            return send_from_directory(HERE.parent / 'dist' / 'Akun-v3','DathafaApps-Source.zip',as_attachment=True)
        if path not in {'index.html','manifest.webmanifest','sw.js','contoh/ayam.jpg','source.zip'} and not path.startswith('static/'):
            abort(404)
        mime = 'application/wasm' if path.endswith('.wasm') else 'text/javascript' if path.endswith('.js') else None


        return send_from_directory(www, path, mimetype=mime, conditional=path!='sw.js')
    return app


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['serve','admin','reset-admin','backup'])
    args = p.parse_args()
    if args.action in ('admin','reset-admin'):
        try:
            manage_admin(DEFAULT, args.action)
        except AccountError as exc:
            p.error(str(exc))
    elif args.action == 'backup':
        from datetime import datetime
        target = DEFAULT / ('backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        target.mkdir(mode=0o700, parents=True)
        for path in DEFAULT.glob('*.sqlite3'):
            with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(target / path.name)) as dest:
                source.backup(dest)
        print(target)
    else:
        from waitress import serve
        serve(create_app(), host=os.getenv('DATHAFA_BIND','127.0.0.1'), port=int(os.getenv('PORT', '8080')),
              threads=6, max_request_body_size=65536, expose_tracebacks=False)


if __name__ == '__main__':
    main()
