"""Run without privileges, network access, systemd or a live Pocket ID account."""

import json
import os
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LOGIN = runpy.run_path(str(ROOT / "pocket-id-login"))
read_owner = LOGIN["read_owner"]


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def test_database_guard(self):
        def guard():
            return subprocess.run(
                [sys.executable, "-IB", str(ROOT / "check-state.py")],
                env={"DB_CONNECTION_STRING": str(self.work)},
                check=False, capture_output=True,
                timeout=10,
            )

        db = self.work / "pocket-id.db"
        self.assertIn(b"Missing initialized", guard().stderr)
        self.assertFalse(db.exists())
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE users (is_admin INTEGER)")
            conn.execute("INSERT INTO users VALUES (0)")
            conn.commit()
            self.assertIn(b"no administrator", guard().stderr)
            conn.execute("INSERT INTO users VALUES (1)")
            conn.commit()
            self.assertEqual(guard().returncode, 0)

    def test_owner_file(self):
        path = self.work / "owner"
        with self.assertRaises(SystemExit):
            read_owner(path)
        path.write_text("sample\n")
        path.chmod(0o600)
        # Simulate root ownership only. Exercise file opening and real mode bits.
        real_stat = os.fstat

        def as_root(fd):
            return SimpleNamespace(st_uid=0, st_mode=real_stat(fd).st_mode)

        with patch("os.fstat", side_effect=as_root):
            self.assertEqual(read_owner(path), "sample")
            link = self.work / "symlink"
            link.symlink_to(path)
            with self.assertRaises(SystemExit):
                read_owner(link)
            path.chmod(0o640)
            with self.assertRaises(SystemExit):
                read_owner(path)
            path.chmod(0o600)
            for value in ["", "first\nsecond", "--help", "a\x00b"]:
                path.write_text(value)
                with self.subTest(value=value), self.assertRaises(SystemExit):
                    read_owner(path)
        path.write_text("sample\n")
        with (patch("os.fstat", return_value=SimpleNamespace(st_uid=1000, st_mode=path.stat().st_mode)),
              self.assertRaises(SystemExit)):
            read_owner(path)

    def test_login_requires_operator_terminal(self):
        result = subprocess.run(
            [sys.executable, "-IB", str(ROOT / "pocket-id-login")],
            stdin=subprocess.DEVNULL,
            check=False, capture_output=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"interactively", result.stderr)
        self.assertEqual(result.stdout, b"")

    def test_login_issuer_is_literal(self):
        issuer = LOGIN["ISSUER"]
        extract = LOGIN["extract_code"]
        self.assertEqual(extract((issuer + "/lc/000000000000\n").encode()), "000000000000")
        for other in (issuer.replace(".", "x"), issuer + ".example.org", "https://other.invalid"):
            with self.assertRaises(SystemExit):
                extract((other + "/lc/000000000000").encode())

    def test_private_relay_and_issuer(self):
        env = dict(
            line.split("=", 1)
            for line in (ROOT / "pocket-id.env").read_text().splitlines()
            if line and not line.startswith("#")
        )
        self.assertNotIn("ENCRYPTION_KEY", env)
        self.assertNotIn("STATIC_API_KEY", env)
        self.assertEqual(env["ALLOW_USER_SIGNUPS"], "disabled")
        self.assertEqual(env["WEBAUTHN_USER_VERIFICATION"], "required")
        host = runpy.run_path(str(ROOT / "initialize.py"))["HOST"]
        self.assertEqual(env["APP_URL"], "https://" + host)
        self.assertEqual(LOGIN["ISSUER"], env["APP_URL"])
        self.assertTrue((ROOT / "auth.caddy").read_text().startswith(host + " {"))
        self.assertEqual(json.loads(env["CIMD_URL_ALLOWLIST"].strip("'")), [
            "https://chatgpt.com/oauth/client.json", "https://chatgpt.com/oauth/*/client.json"
        ])
        relay = env["OUTBOUND_ALLOWED_HOSTS_CLIENT_METADATA"]
        self.assertEqual(relay, "127.0.0.2")
        self.assertIn(relay + " chatgpt.com", (ROOT / "cimd.hosts").read_text().splitlines())
        self.assertIn("ListenStream=" + relay + ":443", (ROOT / "pocket-id-cimd.socket").read_text())
        self.assertIn("chatgpt.com:443", (ROOT / "pocket-id-cimd.service").read_text())
        self.assertIn("JoinsNamespaceOf=pocket-id-cimd.socket", (ROOT / "pocket-id.service").read_text())
