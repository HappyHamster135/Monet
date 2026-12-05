"""The required desktop job must fail on lost coverage and contain its processes."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("monet_test_runner", ROOT / "tools/test.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class Coverage(unittest.TestCase):
    def test_module_skip_is_reported_and_remains_required_on_desktop(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'result.json'
            with patch.object(unittest.defaultTestLoader, 'loadTestsFromName',
                              side_effect=unittest.SkipTest('requires native Qt')), \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(runner.worker('tests.qt_fixture', report), 0)
            result = json.loads(report.read_text())
            self.assertEqual(result['errors'], 0)
            self.assertEqual(len(result['skipped']), 1)
            self.assertEqual(result['skipped'][0]['reason'], 'requires native Qt')
            self.assertFalse(runner.expected_skip(result['skipped'][0]))

    def test_only_documented_skips_are_allowed(self):
        self.assertTrue(runner.expected_skip({"test": "tests.test_notification_policy.NativePolicy.test_one",
                                              "reason": "only run on the isolated test bus"}))
        for name, reason in (("tests.test_phone_window.PhoneWindow.test_one", "Qt runtime"),
                             ("tests.test_passwords_bus.PasswordsBus.test_one", "requires isolated dbus-run-session"),
                             ("tests.test_notification_policy.NativePolicy.test_one", "Qt runtime")):
            self.assertFalse(runner.expected_skip({"test": name, "reason": reason}))

    def test_skipped_required_checks_and_missing_worker_results_fail_the_job(self):
        @contextmanager
        def session(): yield {}
        for reported in (True, False):
            def execute(command, env, timeout):
                if "--worker" in command and reported:
                    Path(command[-1]).write_text(json.dumps({"module": "tests.fixture", "tests": 1,
                        "failures": 0, "errors": 0, "skipped": [{"test": "tests.fixture.test_one", "reason": "Qt runtime"}]}))
                return 0
            with patch.object(runner, "private_session", session), patch.object(runner, "run", side_effect=execute), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(runner.main(["--require-desktop", "tests.fixture"]), 1)


@unittest.skipUnless(sys.platform == "linux", "Linux process and bus isolation")
class Isolation(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt local sockets')
    def test_native_single_instance_socket_cannot_reach_another_session(self):
        code = '''import json,sys
from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalServer,QLocalSocket
app=QCoreApplication([]);socket=QLocalSocket();socket.connectToServer('monet-isolation-fixture')
assert not socket.waitForConnected(100), 'Another fixture session was reached'
server=QLocalServer();assert server.listen('monet-isolation-fixture'),server.errorString()
print(json.dumps(server.fullServerName()),flush=True)
if len(sys.argv)>1:sys.stdin.readline()
server.close()
'''
        with runner.private_session() as first, runner.private_session() as second:
            process = subprocess.Popen([sys.executable, '-c', code, 'hold'], env=first,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                import select
                self.assertTrue(select.select([process.stdout], [], [], 5)[0])
                original = Path(json.loads(process.stdout.readline()))
                self.assertTrue(original.is_relative_to(first['TMPDIR']))
                result = subprocess.run([sys.executable, '-c', code], env=second,
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                other = Path(json.loads(result.stdout))
                self.assertTrue(other.is_relative_to(second['TMPDIR']))
                self.assertNotEqual(original, other)
            finally:
                process.communicate('\n', timeout=5)

    def test_private_shell_keeps_binary_and_subprocess_execution(self):
        import shutil
        with runner.private_session() as env:
            source = shutil.which('bash')
            with patch.object(runner.shutil, 'which', return_value=source):
                binary = runner.private_plasmashell(env)
                self.assertEqual(Path(binary).read_bytes(), Path(source).read_bytes())
                subprocess.run([binary, '-c', '/usr/bin/true'], env=env, check=True, timeout=5)
            self.assertEqual(runner.private_plasmashell(env), binary)
            with self.assertRaisesRegex(RuntimeError, 'disposable test home'):
                runner.private_plasmashell(dict(env, HOME='/tmp'))
        self.assertFalse(Path(binary).exists())

    def test_private_bus_cannot_activate_the_desktop_vault_or_portal(self):
        with runner.private_session() as env:
            folder = Path(env["MONET_PHONE_WINDOW_ROOT"])
            self.assertTrue(Path(env["HOME"]).is_relative_to(folder))
            self.assertNotEqual(env["DBUS_SESSION_BUS_ADDRESS"], os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
            result = subprocess.run(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus",
                                     "/org/freedesktop/DBus", "org.freedesktop.DBus.ListActivatableNames"],
                                    env=env, text=True, capture_output=True, check=True, timeout=5)
            self.assertNotIn("kwallet", result.stdout)
            self.assertNotIn("portal", result.stdout)
            self.assertNotIn("secrets", result.stdout)
        self.assertFalse(folder.exists())

    def test_timeout_terminates_the_whole_child_process_group(self):
        with tempfile.TemporaryDirectory() as temp:
            pidfile = Path(temp) / "child"
            code = ("import subprocess,sys,time; from pathlib import Path; "
                    "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                    "Path(sys.argv[1]).write_text(str(child.pid)); time.sleep(60)")
            self.assertEqual(runner.run([sys.executable, "-c", code, str(pidfile)], dict(os.environ), 1), 124)
            child = int(pidfile.read_text())
            for _ in range(100):
                path = Path(f"/proc/{child}/stat")
                try:
                    if path.read_text().split()[2] == "Z": break
                except (FileNotFoundError, ProcessLookupError):
                    break  # Reaped between the timeout and this observation.
                time.sleep(.01)
            else: self.fail("Timed-out module left its child running")


if __name__ == "__main__": unittest.main()
