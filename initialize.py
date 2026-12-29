#!/usr/bin/python3 -I
"""Create the single owner on a *private* UNIX socket. No password or credential output."""
import argparse
import http.client
import json
import os
import socket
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
    user = dict(username=username, email=email, firstName=first_name, lastName=last_name, locale=locale)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("socket", type=Path)
    parser.add_argument("username")
    parser.add_argument("email")
    parser.add_argument("--first-name", default="")
    parser.add_argument("--last-name", default="")
    parser.add_argument("--locale", default="ja")
    args = parser.parse_args()
    initialize(args.socket, args.username, args.email, args.first_name, args.last_name, args.locale)
