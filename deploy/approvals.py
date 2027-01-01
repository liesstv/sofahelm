"""One enrolled browser. Pending requests are short-lived and never survive a restart."""

import hashlib
import hmac
import json
from pathlib import Path
import secrets
import time
from aiohttp import web

state = Path("/var/lib/sofahelm-approval")
protected = ("Watch", "Photos", "Games", "Lingopie")
cookie = "__Host-sofahelm-approval"
pending = None
attempts = []


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def enrolled(request):
    value = request.cookies.get(cookie, "")
    try:
        record = json.loads((state / "phone").read_text())
        return record["expires"] > time.time() and hmac.compare_digest(
            record["hash"], digest(value)
        )
    except (OSError, ValueError, KeyError):
        return False


def enroll(code):
    attempts[:] = [t for t in attempts if t > time.monotonic() - 300]
    if len(attempts) >= 8:
        raise web.HTTPTooManyRequests()
    attempts.append(time.monotonic())
    try:
        path = state / "setup"
        record = json.loads(path.read_text())
        if record["expires"] <= time.time() or not hmac.compare_digest(
            record["hash"], digest(code.strip().upper())
        ):
            raise web.HTTPForbidden()
        token = secrets.token_urlsafe(36)
        tmp = state / "phone.tmp"
        tmp.write_text(
            json.dumps(dict(hash=digest(token), expires=time.time() + 90 * 86400))
        )
        tmp.replace(state / "phone")
        path.unlink()
    except (OSError, ValueError, KeyError):
        raise web.HTTPForbidden()
    response = web.json_response(
        {"enrolled": True}, headers={"Cache-Control": "no-store"}
    )
    response.set_cookie(
        cookie,
        token,
        max_age=90 * 86400,
        secure=True,
        httponly=True,
        samesite="Strict",
        path="/",
    )
    return response


def ask(app):
    global pending
    if app not in protected:
        raise web.HTTPBadRequest()
    if pending and pending[2] > time.monotonic() and pending[1] == app:
        return
    pending = (secrets.token_hex(16), app, time.monotonic() + 45)


def status(request):
    owner = enrolled(request)
    result = {"enrolled": owner, "waiting": bool(pending and pending[2] > time.monotonic())}
    if owner and pending and pending[2] > time.monotonic():
        result.update(id=pending[0], app=pending[1])
    return web.json_response(result, headers={"Cache-Control": "no-store"})


def decide(request, code):
    global pending
    if not enrolled(request):
        raise web.HTTPForbidden()
    if not pending or pending[0] != code or pending[2] <= time.monotonic():
        raise web.HTTPConflict()
    app = pending[1]
    pending = None
    return app
