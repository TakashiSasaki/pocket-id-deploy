"""Exercise first boot without root, installed units, keys or an identity provider."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("initialize", ROOT / "initialize.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        (self.root / "owner").write_text("sample\n")
        (self.root / "bootstrap-email").write_text("sample@example.org\n")
        (self.root / "placeholder").touch()
        self.env = {
            "CREDENTIALS_DIRECTORY": str(self.root),
            "DB_CONNECTION_STRING": str(self.data),
            "ENCRYPTION_KEY_FILE": str(self.root / "placeholder"),
            "APP_URL": "https://" + setup.HOST,
        }
        self.start = self.enterContext(patch.object(setup.subprocess, "Popen"))
        self.initialize = self.enterContext(patch.object(setup, "initialize"))
        self.proc = self.start.return_value
        self.proc.poll.return_value = None

    def test_first_boot_is_private_and_stops_even_on_failure(self):
        def inspect(proc, path):
            self.assertEqual(proc, self.proc)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            env = self.start.call_args.kwargs["env"]
            self.assertEqual(env["UNIX_SOCKET"], str(path))
            self.assertEqual(env["UNIX_SOCKET_MODE"], "0600")
            self.assertNotIn("SYSTEMD_SOCKET", env)
            self.assertEqual(env["ENCRYPTION_KEY_FILE"], self.env["ENCRYPTION_KEY_FILE"])

        self.initialize.side_effect = SystemExit("failed setup")
        with (patch.object(setup, "wait_ready", side_effect=inspect),
              self.assertRaisesRegex(SystemExit, "failed setup")):
            setup.bootstrap("pocket-id", self.env)
        self.start.assert_called_once()
        self.initialize.assert_called_once()
        path = self.initialize.call_args.args[0]
        self.assertFalse(path.parent.exists())
        self.proc.terminate.assert_called_once()
        self.proc.wait.assert_called_once()

    def test_reject_existing_or_partial_state(self):
        self.data.mkdir()
        for filename in ("pocket-id.db", "pocket-id.db-wal", "other"):
            with self.subTest(filename=filename):
                path = self.data / filename
                path.touch()
                with self.assertRaisesRegex(SystemExit, "nonempty"):
                    setup.bootstrap("pocket-id", self.env)
                self.assertTrue(path.exists())
                path.unlink()
        self.start.assert_not_called()

    def test_reject_mismatches_before_start(self):
        for override in ({"APP_URL": "https://other.invalid"}, {"SYSTEMD_SOCKET": "true"},
                         {"LISTEN_FDS": "1"}, {"STATIC_API_KEY": "configured"}):
            with self.subTest(override=override), self.assertRaises(SystemExit):
                setup.bootstrap("pocket-id", dict(self.env, **override))
        (self.root / "owner").write_text("first\nsecond\n")
        with self.assertRaisesRegex(SystemExit, "owner"):
            setup.bootstrap("pocket-id", self.env)
        self.start.assert_not_called()

    def test_wait_only_retries_temporary_failures(self):
        with patch.object(setup, "PrivateHTTP") as http, patch.object(setup.time, "sleep"):
            conn = http.return_value
            sock = Mock()
            conn.getresponse.side_effect = [ConnectionRefusedError(), SimpleNamespace(status=503),
                                            SimpleNamespace(status=204), SimpleNamespace(status=404)]
            setup.wait_ready(self.proc, sock)
            with self.assertRaisesRegex(SystemExit, "readiness response"):
                setup.wait_ready(self.proc, sock)
            with self.assertRaisesRegex(SystemExit, "timed out"):
                setup.wait_ready(self.proc, sock, timeout=0)
            self.proc.poll.return_value = 1
            with self.assertRaisesRegex(SystemExit, "exited"):
                setup.wait_ready(self.proc, sock)
            self.assertEqual(conn.close.call_count, 4)

    def test_unit_uses_same_settings_without_public_socket(self):
        first = (ROOT / "pocket-id-bootstrap.service").read_text()
        regular = (ROOT / "pocket-id.service").read_text()
        for line in regular.splitlines():
            if line.startswith(("User=", "Group=", "LoadCredentialEncrypted=", "EnvironmentFile=",
                                "Environment=ENCRYPTION_KEY_FILE=", "StateDirectory=", "PrivateNetwork=")):
                self.assertIn(line, first.splitlines())
        self.assertIn("initialize.py --bootstrap", first)
        self.assertIn("check-state.py", first)
        self.assertNotIn("SYSTEMD_SOCKET=", first)
        self.assertNotIn("[Install]", first)
