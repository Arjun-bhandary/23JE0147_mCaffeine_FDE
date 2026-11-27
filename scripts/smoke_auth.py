"""Login / logout checks over real HTTP, against a local server or the live URL:

    .venv/bin/python scripts/smoke_auth.py http://127.0.0.1:8000
    .venv/bin/python scripts/smoke_auth.py https://<service>.onrender.com

Logs in as the four demo users with SEED_PASSWORD (from the environment or .env; never printed).
Cookie values are never printed either. Exits 1 if any check fails. Standard library only.
Side effect: logs creator1 out everywhere (logout bumps session_version).
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

EXPECTED_ROLES = {
    "creator1": ["creator"],
    "creator2": ["creator"],
    "approver1": ["approver"],
    "lead1": ["creator", "approver"],
}


class Browser:
    """One browser: its own cookie jar, so each instance is a separate session."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method: str, path: str, body: dict | None = None, cookie: str | None = None):
        """Returns (status, parsed JSON body or None). `cookie` sends that session cookie instead."""
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        if data:
            request.add_header("Content-Type", "application/json")
        if cookie is not None:
            request.add_header("Cookie", f"session={cookie}")
        try:
            with self.opener.open(request, timeout=90) as response:  # Render's free tier can take ~60 s to wake
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        return status, (json.loads(raw) if raw else None)

    def login(self, username: str, password: str):
        return self.call("POST", "/api/login", {"username": username, "password": password})

    def session_cookie(self) -> str | None:
        return next((c.value for c in self.jar if c.name == "session"), None)


results: list[bool] = []


def report(ok: bool, what: str, detail: str) -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {what}\n        {detail}")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    base_url = sys.argv[1]
    password = os.environ.get("SEED_PASSWORD", "")
    if not password:
        print("SEED_PASSWORD is not set", file=sys.stderr)
        return 2

    # 1. Each user logs in, and /me shows their roles.
    for username, roles in EXPECTED_ROLES.items():
        b = Browser(base_url)
        login_status, _ = b.login(username, password)
        me_status, me = b.call("GET", "/api/me")
        report(login_status == 200 and me_status == 200 and me["roles"] == roles,
               f"{username}: login 200, /me roles {roles}",
               f"login {login_status}; /me {me_status} {me}")

    # 2. Wrong password and unknown user are indistinguishable.
    wrong = Browser(base_url).login("creator1", password + "-wrong")
    unknown = Browser(base_url).login("no-such-user", password)
    report(wrong[0] == unknown[0] == 401 and wrong[1] == unknown[1],
           "wrong password vs unknown user: same 401, same body",
           f"wrong password {wrong[0]} {wrong[1]}; unknown user {unknown[0]} {unknown[1]}")

    # 3. No cookie, and tampered cookies.
    status, body = Browser(base_url).call("GET", "/api/me")
    report(status == 401, "/me without a cookie -> 401", f"{status} {body}")

    b = Browser(base_url)
    b.login("creator1", password)
    payload, timestamp, signature = b.session_cookie().split(".")
    lead1_id = Browser(base_url).login("lead1", password)[1]["id"]
    forged = base64.b64encode(json.dumps({"user_id": lead1_id, "session_version": 0}).encode()).decode()
    # Change the FIRST character: the last one's 2 lowest bits are base64 padding (27 chars carry a
    # 20-byte HMAC), so some last-character edits decode to the very same signature.
    flipped = ("B" if signature[0] == "A" else "A") + signature[1:]
    for label, value in [("payload swapped to lead1's id, original signature", f"{forged}.{timestamp}.{signature}"),
                         ("one signature character changed", f"{payload}.{timestamp}.{flipped}")]:
        status, body = Browser(base_url).call("GET", "/api/me", cookie=value)
        report(status == 401, f"/me with a tampered cookie ({label}) -> 401", f"{status} {body}")

    # 4. Logout: the session ends, and so does a copy of the cookie and every other session of the user.
    laptop, phone = Browser(base_url), Browser(base_url)
    laptop.login("creator1", password)
    phone.login("creator1", password)
    copied = laptop.session_cookie()
    before = laptop.call("GET", "/api/me")[0]
    logout = laptop.call("POST", "/api/logout")[0]
    after = laptop.call("GET", "/api/me")
    replay = Browser(base_url).call("GET", "/api/me", cookie=copied)
    other_device = phone.call("GET", "/api/me")
    report(before == 200 and logout == 204 and after[0] == 401,
           "logout -> 204, then /me -> 401", f"/me before {before}; logout {logout}; /me after {after[0]} {after[1]}")
    report(replay[0] == 401, "cookie copied before logout, replayed after -> 401", f"{replay[0]} {replay[1]}")
    report(other_device[0] == 401, "the same user's other session (second browser) -> 401 after logout",
           f"{other_device[0]} {other_device[1]}")

    # 5. A stale cookie can't log the user out of a newer session.
    fresh = Browser(base_url)
    fresh.login("creator1", password)
    stale_logout = Browser(base_url).call("POST", "/api/logout", cookie=copied)[0]
    still_in = fresh.call("GET", "/api/me")[0]
    report(stale_logout == 204 and still_in == 200, "logout with a stale cookie leaves newer sessions alone",
           f"stale logout {stale_logout}; newer session /me {still_in}")

    print(f"\n{results.count(True)} passed, {results.count(False)} failed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
