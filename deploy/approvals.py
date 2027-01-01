"""Pending approvals expire and never survive a restart."""

import secrets, time
from aiohttp import web
import identity

protected = ("Watch", "Photos", "Games", "Lingopie", "Nebula", "Jellyfin", "Music", "Prime", "AmazonMusic")
pending = None


def ask(app):
    global pending
    if app not in protected:
        raise web.HTTPBadRequest()
    if pending and pending[2] > time.monotonic() and pending[1] == app:
        return
    pending = (secrets.token_hex(16), app, time.monotonic() + 45)


def status(request):
    member = identity.profile(request) or {}
    owner = member.get("role") == "owner"
    result = {
        "member": member.get("name"),
        "hidden": member.get("hidden", []),
        "enrolled": owner,
        "waiting": bool(pending and pending[2] > time.monotonic()),
    }
    if owner and pending and pending[2] > time.monotonic():
        result.update(id=pending[0], app=pending[1])
    return web.json_response(result, headers={"Cache-Control": "no-store"})


def decide(request, code):
    global pending
    if not identity.enrolled(request):
        raise web.HTTPForbidden()
    if not pending or pending[0] != code or pending[2] <= time.monotonic():
        raise web.HTTPConflict()
    app = pending[1]
    pending = None
    return app
