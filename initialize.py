#!/usr/bin/python3 -I
"""Create the single owner on a *private* UNIX socket. No password or credential output."""
import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from http.cookies import SimpleCookie
from pathlib import Path

HOST = "auth.moukaeritai.work"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


class PrivateHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__(HOST, timeout=15)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def request(sock, method, endpoint, body=None, cookie=None):
    headers = {"Origin": "https://" + HOST, "X-Forwarded-Proto": "https",
               "X-Real-IP": "127.0.0.1", "User-Agent": "Pocket-ID private initialization"}
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body)
    if cookie:
        headers["Cookie"] = cookie
    session = PrivateHTTP(sock)
    try:
        session.request(method, endpoint, body=body, headers=headers)
        resp = session.getresponse()
        data = resp.read()
        cookies = SimpleCookie()
        for raw in resp.headers.get_all("Set-Cookie", []):
            cookies.load(raw)
        return (resp.status, data, "; ".join(k + "=" + v.value for k, v in cookies.items()))
    finally:
        session.close()


def initialize(sock, username, email, first_name, last_name, locale):
    require(sock.is_socket() and sock.is_absolute() and sock.parent.stat().st_mode & 0o077 == 0,
            "Expected a UNIX socket under a private directory")
    require(sock.stat().st_mode & 0o077 == 0 and sock.stat().st_uid == os.getuid(),
            "Socket must be private to the current user")
    setup = "/api/signup/setup"
    require(request(sock, "GET", setup)[0] == 204, "Initial setup is unavailable")
    user = {"username": username, "email": email, "firstName": first_name, "lastName": last_name, "locale": locale}
    status, data, cookie = request(sock, "POST", setup, user)
    require(status == 200, "Initial setup returned HTTP " + str(status))
    require(cookie, "Missing owner session")
    try:
        account = json.loads(data)
        require(account["isAdmin"] and account["username"] == username and account["email"] == email,
                "Unexpected initial user")
        status, data, _ = request(sock, "GET", "/api/users/me", cookie=cookie)
        require(status == 200 and json.loads(data)["isAdmin"], "Cannot verify owner session")
        status, data, _ = request(sock, "GET", setup)
        require(status == 404 and json.loads(data)["code"] == "setup_not_available",
                "Initial setup was not closed")
    finally:
        status, _, _ = request(sock, "POST", "/api/webauthn/logout", cookie=cookie)
        require(status in (200, 204), "Sign-out returned HTTP " + str(status))
    status, _, _ = request(sock, "GET", "/api/users/me", cookie=cookie)
    require(status == 401, "Initial session still usable, HTTP " + str(status))
    print("Owner created, initial setup closed, initial session invalidated.")


def wait_ready(proc, sock, timeout=45):
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        require(proc.poll() is None, "Private Pocket ID exited during startup")
        if sock.is_socket():
            conn = PrivateHTTP(sock)
            conn.timeout = min(remaining, 3)
            try:
                conn.request("GET", "/healthz")
                status = conn.getresponse().status
                if status == 204:
                    return
                require(status == 503, "Unexpected Pocket ID readiness response")
            except OSError:
                pass
            finally:
                conn.close()
        time.sleep(min(0.2, remaining))
    raise SystemExit("Private Pocket ID readiness timed out")


def bootstrap(binary, env, locale="ja"):
    """Only for a new instance. Leave existing or partially created state alone."""
    require(env.get("APP_URL") == "https://" + HOST, "Unexpected issuer")
    require(not any(env.get(k) for k in ("SYSTEMD_SOCKET", "LISTEN_FDS", "STATIC_API_KEY",
                                         "STATIC_API_KEY_FILE", "ENCRYPTION_KEY")),
            "Unexpected inherited configuration")
    require(Path(env["ENCRYPTION_KEY_FILE"]).is_file(), "Missing encryption credential")
    data = Path(env["DB_CONNECTION_STRING"])
    require(data.is_absolute() and not data.is_symlink(), "Expected a local data directory")
    data.mkdir(mode=0o700, exist_ok=True)
    require(not any(data.iterdir()), "Refusing to initialize a nonempty data directory")
    credentials = Path(env["CREDENTIALS_DIRECTORY"])
    username = (credentials / "owner").read_text(encoding="utf-8").rstrip("\n")
    email = (credentials / "bootstrap-email").read_text(encoding="utf-8").rstrip("\n")
    require(username and not username.startswith("-") and email.count("@") == 1 and
            not email.startswith("@") and not email.endswith("@") and
            not any(c.isspace() or not c.isprintable() for c in username + email),
            "Invalid owner or email credential")
    with tempfile.TemporaryDirectory(prefix="setup-") as tmp:
        sock = Path(tmp) / "pid.sock"
        child = dict(env, UNIX_SOCKET=str(sock), UNIX_SOCKET_MODE="0600")
        proc = subprocess.Popen([binary], env=child, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_ready(proc, sock)
            initialize(sock, username, email, "", "", locale)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--bootstrap"]:
        from pwd import getpwnam
        require(os.getuid() == getpwnam("pocket-id").pw_uid and os.environ.get("INVOCATION_ID")
                and os.environ.get("DB_CONNECTION_STRING") == "/var/lib/pocket-id/data"
                and not Path("/run/pocket-id.sock").exists(),
                "Use pocket-id-bootstrap.service before starting the public socket")
        bootstrap("/usr/local/lib/pocket-id/current/pocket-id", os.environ)
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket", type=Path)
    parser.add_argument("username")
    parser.add_argument("email")
    parser.add_argument("--first-name", default="")
    parser.add_argument("--last-name", default="")
    parser.add_argument("--locale", default="ja")
    args = parser.parse_args()
    initialize(args.socket, args.username, args.email, args.first_name, args.last_name, args.locale)
