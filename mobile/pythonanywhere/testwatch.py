from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch

FAKE_TOKEN = 'unit-test-token-never-upload'


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.app = self.root / 'app.py'
        self.app.write_bytes(b'first version')
        self.dist = self.root / 'dist' / 'Akun-v3'
        self.dist.mkdir(parents=True)
        self.package = self.dist / watch.PACKAGE
        self.manifest = self.dist / 'SHA256-Flask.txt'
        self.enterContext(patch.object(watch, 'source_files', return_value=['app.py']))
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.publisher = Mock()
        self.build = self.enterContext(patch.object(watch, 'build', side_effect=self.pack))

    def pack(self, root):
        source = self.dist / 'DathafaApps-Source.zip'
        with ZipFile(source, 'w') as archive:
            archive.write(root / 'app.py', 'app.py')
        with ZipFile(self.package, 'w') as archive:
            archive.write(source, 'site/mobile/www/source.zip')
        digest = sha256(self.package.read_bytes()).hexdigest()
        self.manifest.write_text(digest + '  ' + watch.PACKAGE + '\n', encoding='ascii')
        return digest[:16]

    def start(self, active='0'*16):
        monitor = watch.Watcher(self.root, self.publisher, active, FAKE_TOKEN)
        monitor.tick(0)
        return monitor

    def test_same_version_ignores_outputs_and_debounces_multiple_edits(self):
        monitor = self.start(self.pack(self.root))
        monitor.tick(20)
        (self.root / '.env').write_bytes(b'ignored')
        monitor.tick(30)
        monitor.tick(55)
        self.build.assert_not_called()
        self.app.write_bytes(b'second')
        monitor.tick(56)
        self.app.write_bytes(b'final edit')
        monitor.tick(73)
        monitor.tick(92)
        self.build.assert_not_called()
        monitor.tick(93)
        monitor.tick(120)
        self.build.assert_called_once_with(self.root)
        self.publisher.publish.assert_called_once()

    def test_first_run_detects_unpublished_edits_and_snapshot_cannot_be_replaced(self):
        active = self.pack(self.root)
        self.app.write_bytes(b'updated before starting')
        monitor = self.start(active)
        def upload(path):
            expected = self.package.read_bytes()
            self.package.write_bytes(b'another build')
            self.assertEqual(path.name, watch.PACKAGE)
            self.assertEqual(path.read_bytes(), expected)
        self.publisher.publish.side_effect = upload
        monitor.tick(20)
        self.publisher.publish.assert_called_once()
        self.assertFalse(self.publisher.publish.call_args.args[0].exists())

    def test_remote_differs_even_if_local_source_matches(self):
        self.pack(self.root)
        self.start().tick(20)
        self.build.assert_called_once()
        self.publisher.publish.assert_called_once()

    def test_build_failure_no_retry_without_edits(self):
        self.build.side_effect = subprocess.CalledProcessError(1, 'release.py')
        monitor = self.start()
        for now in (20, 60, 300):
            monitor.tick(now)
        self.build.assert_called_once()
        self.publisher.publish.assert_not_called()

    def test_unbundled_or_changed_apk_blocks_publication(self):
        apk = self.dist / watch.APK.name
        apk.write_bytes(b'local APK')
        def stale(root):
            self.pack(root)
            with ZipFile(self.package,'a') as archive:
                archive.writestr('site/' + watch.APK_PATH, b'other APK')
            digest = sha256(self.package.read_bytes()).hexdigest()
            self.manifest.write_text(digest + '  ' + watch.PACKAGE + '\n', encoding='ascii')
        for build in (self.pack, stale):
            self.build.side_effect = build
            self.start().tick(20)
            self.publisher.publish.assert_not_called()

    def test_new_edit_during_build_restarts_debounce(self):
        def edit(root):
            self.pack(root)
            self.app.write_bytes(b'another change while testing')
        self.build.side_effect = edit
        monitor = self.start()
        monitor.tick(20)
        self.publisher.publish.assert_not_called()
        self.build.side_effect = self.pack
        monitor.tick(21)
        monitor.tick(41)
        self.publisher.publish.assert_called_once()

    def test_corrupted_archive_and_different_source_are_rejected(self):
        def corrupt(root):
            self.pack(root)
            self.package.write_bytes(b'corrupt')
        def stale(root):
            self.pack(root)
            with ZipFile(self.dist / 'DathafaApps-Source.zip','a') as archive:
                archive.writestr('.env', 'do not upload')
        for tamper in (corrupt, stale):
            self.build.side_effect = tamper
            self.start().tick(20)
            self.publisher.publish.assert_not_called()

    def test_secrets_are_never_sent_to_build_or_logged(self):
        self.app.write_bytes(FAKE_TOKEN.encode())
        self.start().tick(20)
        self.build.assert_not_called()
        self.publisher.publish.assert_not_called()
        with patch('builtins.input',side_effect=['DathafaApps','MULAI']), \
                patch.object(watch,'getpass',return_value=FAKE_TOKEN), \
                patch.object(watch,'Publisher') as factory:
            factory.return_value.preflight.side_effect = watch.PublishError(FAKE_TOKEN)
            self.assertEqual(watch.main(),1)
            factory.assert_called_once_with('DathafaApps', FAKE_TOKEN)
            factory.return_value.publish.assert_not_called()
        self.assertNotIn(FAKE_TOKEN, self.output.getvalue())

    def test_requires_explicit_activation_and_the_correct_site(self):
        for answers in (['BATAL'],['other','BATAL'],['AKUN','BATAL'],['admin','BATAL']):
            with patch('builtins.input', side_effect=answers), patch.object(watch,'getpass') as prompt, \
                    patch.object(watch,'Publisher') as factory:
                watch.main()
                prompt.assert_not_called()
                factory.assert_not_called()

    def test_account_hint_and_default_do_not_request_application_credentials(self):
        with patch('builtins.input',side_effect=['admin','BATAL']), patch.object(watch,'getpass') as prompt, \
                patch.object(watch,'Publisher') as factory:
            self.assertEqual(watch.main(),0)
            prompt.assert_not_called()
            factory.assert_not_called()
        hints = self.output.getvalue()
        for item in ('akun pemilik situs', 'admin aplikasi', 'whoami', 'dathafaapps'):
            self.assertIn(item,hints)
        with patch('builtins.input',side_effect=['MULAI']), \
                patch.object(watch,'getpass',return_value=FAKE_TOKEN), \
                patch.object(watch,'Publisher') as factory:
            factory.return_value.preflight.side_effect = watch.PublishError('uji lokal')
            self.assertEqual(watch.main(),1)
            factory.assert_called_once_with('dathafaapps',FAKE_TOKEN)
            factory.return_value.publish.assert_not_called()

    def test_manual_name_and_choice_require_explicit_command(self):
        with patch('builtins.input',side_effect=['AKUN','/home/DathafaApps','mulai']), \
                patch.object(watch,'getpass',return_value=FAKE_TOKEN), \
                patch.object(watch,'Publisher') as factory, patch.object(watch,'Watcher') as monitor:
            monitor.return_value.tick.side_effect = KeyboardInterrupt
            self.assertEqual(watch.main(),0)
            factory.assert_called_once_with('DathafaApps',FAKE_TOKEN)
            monitor.assert_called_once()

    def test_accepts_own_name_home_and_site_only(self):
        for value in ('', '  ', 'https://dathafaapps.pythonanywhere.com/app-v3', watch.SITE,
                      'DATHAFAAPPS.PYTHONANYWHERE.COM/', 'https://'+watch.SITE+'/unduh'):
            self.assertEqual(watch.account_name(value), 'dathafaapps')
        for value in ('@DathafaApps', '/home/DathafaApps/', '/home/DathafaApps/DathafaApps-Flask',
                      '\u200e  DathafaApps\ufeff ', 'https://www.pythonanywhere.com/user/DathafaApps/files/'):
            self.assertEqual(watch.account_name(value), 'DathafaApps')
        for value in ('dathafa', 'DathafaAppſ', 'dathafaapps@bad.site', 'dathafaapps/other',
                      '/home/other/dathafaapps', 'dathafaapps.pythonanywhere.com.evil.com',
                      'https://dathafaapps.pythonanywhere.com@evil.example', 'https://other.pythonanywhere.com'):
            self.assertIsNone(watch.account_name(value))

    def test_check_only_reprompts_before_token_and_never_starts_or_uploads(self):
        with patch('builtins.input', side_effect=['admin','other','cek']), \
                patch.object(watch,'getpass',return_value=FAKE_TOKEN) as prompt, \
                patch.object(watch,'Publisher') as factory, patch.object(watch,'Watcher') as monitor:
            factory.return_value.verify_site.return_value = 'DathafaApps'
            factory.return_value.preflight.return_value = 'a'*16
            self.assertEqual(watch.main(), 0)
            prompt.assert_called_once()
            factory.assert_called_once_with('dathafaapps',FAKE_TOKEN)
            factory.return_value.verify_site.assert_called_once()
            factory.return_value.preflight.assert_called_once()
            factory.return_value.publish.assert_not_called()
            monitor.assert_not_called()
            self.build.assert_not_called()
        messages = self.output.getvalue()
        self.assertIn('login admin aplikasi',messages)
        self.assertIn('/home/DathafaApps',messages)
        self.assertIn('Pemeriksaan berhasil',messages)
        self.assertNotIn(FAKE_TOKEN,messages)

    def test_enter_prompts_for_hidden_api_token_without_a_username(self):
        with patch('builtins.input', side_effect=['']) as choice, \
                patch.object(watch,'getpass',return_value=FAKE_TOKEN) as prompt, \
                patch.object(watch,'Publisher') as factory, patch.object(watch,'Watcher') as monitor:
            self.assertEqual(watch.main(),0)
            choice.assert_called_once()
            self.assertIn('Enter untuk CEK',choice.call_args.args[0])
            prompt.assert_called_once()
            self.assertIn('Tempel API Token',prompt.call_args.args[0])
            factory.assert_called_once_with('dathafaapps',FAKE_TOKEN)
            factory.return_value.verify_site.assert_called_once()
            factory.return_value.preflight.assert_called_once()
            factory.return_value.publish.assert_not_called()
            monitor.assert_not_called()
        self.assertNotIn(FAKE_TOKEN,self.output.getvalue())

    def test_unavailable_input_directs_user_to_file_explorer(self):
        with patch('builtins.input',side_effect=EOFError), patch.object(watch,'getpass') as prompt:
            self.assertEqual(watch.main(),1)
            prompt.assert_not_called()
        self.assertIn('File Explorer Windows',self.output.getvalue())


class BuildTests(unittest.TestCase):
    def test_child_command_and_environment_exclude_credentials(self):
        with patch.dict(watch.os.environ, API_TOKEN=FAKE_TOKEN, PYTHONANYWHERE_API_TOKEN=FAKE_TOKEN), \
                patch.object(watch.subprocess,'run') as run:
            watch.build(watch.ROOT)
        self.assertEqual(run.call_args.args[0], [sys.executable, 'mobile/release.py'])
        self.assertEqual(run.call_args.kwargs['stdin'],subprocess.DEVNULL)
        self.assertNotIn(FAKE_TOKEN, run.call_args.kwargs['env'].values())


if __name__ == '__main__':
    unittest.main()
