from pathlib import Path
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    env = dict(os.environ, PYTHONUTF8='1')
    def run(script, *args, isolated=False):
        print('Menjalankan', script, flush=True)
        runtime = ROOT / '.venv/pa-runtime313/python.exe'
        command = [sys.executable]
        if isolated:
            if runtime.is_file():
                command = [str(runtime)]
            command += ['-I', '-S', '-B']
        subprocess.run([*command, 'mobile/'+script, *args], cwd=ROOT, check=True, env=env)

    run('buildweb.py')
    node = shutil.which('node')
    if node:
        from pack import WEB_FILES
        for item in WEB_FILES:
            if item.endswith('.js') and not item.endswith('.min.js'):
                subprocess.run([node, '--check', str(ROOT/'mobile/www'/item)], check=True, env=env)
    run('testaccounts.py')
    run('testactivitylog.py')
    run('testgroups.py')
    run('testwhatsapp.py')
    run('testattribution.py')
    run('testproofs.py')
    run('testdriveclient.py')
    run('testdriveauth.py')
    run('testdriveproofs.py')
    run('pythonanywhere/testpublishclient.py')
    run('pythonanywhere/testwatch.py')
    run('pack.py')
    run('pythonanywhere/build.py')
    run('verifyrelease.py')
    run('pythonanywhere/testpackage.py', isolated=True)
    print('Paket teruji dan siap diunggah ke PythonAnywhere.')
    print(ROOT / 'dist/Akun-v3/DathafaApps-Akun.zip')


if __name__ == '__main__':
    main()
