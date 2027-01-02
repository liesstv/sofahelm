"""Zitadel login for paired remotes. No provider tokens are persisted."""

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from urllib.parse import urlencode, urlsplit

import aiohttp
from aiohttp import web
import jwt

config = Path("/etc/sofahelm-oidc.json")
database = Path("/var/lib/sofahelm-approval/profiles.db")
cookie = "__Host-sofahelm-member"
flow_cookie = "__Host-sofahelm-flow"
flows = {}
headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def settings():
    cfg = json.loads(config.read_text())
    prefix = os.environ.get("SOFAHELM_BASE_PATH")
    if prefix:
        url = urlsplit(cfg["redirect"])
        cfg["redirect"] = url._replace(path=prefix + "/oidc/callback").geturl()
    return cfg


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def connect():
    db = sqlite3.connect(database)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS profiles (
          id TEXT PRIMARY KEY, issuer TEXT, subject TEXT, UNIQUE(issuer,subject));
        CREATE TABLE IF NOT EXISTS preferences (
          profile TEXT PRIMARY KEY, hidden TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS channel_history (
          profile TEXT PRIMARY KEY, played TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS identifiers (
          profile TEXT, source TEXT, email TEXT NOT NULL, PRIMARY KEY(profile,source));
        CREATE TABLE IF NOT EXISTS devices (
          token TEXT PRIMARY KEY, profile TEXT, expires INTEGER);
    """)
    return db


def profile(request):
    value = request.cookies.get(cookie)
    if not value or not config.exists():
        return None
    cfg = settings()
    db = connect()
    try:
        row = db.execute(
            """SELECT subject,id,hidden FROM profiles JOIN devices ON devices.profile=id LEFT JOIN preferences ON preferences.profile=id
            WHERE token=? AND expires>? AND issuer=?""",
            (digest(value), time.time(), cfg["issuer"]),
        ).fetchone()
        if not row:
            return None
        member = cfg["members"].get(row[0])
        if not member and cfg.get("household") is True:
            member = {"name": "Household member", "role": "member"}
        if not member:
            return None
        return {
            **member,
            "id": row[1],
            "hidden": json.loads(row[2]) if row[2] else member.get("hidden", []),
        }
    finally:
        db.close()


def enrolled(request):
    return (profile(request) or {}).get("role") == "owner"


def signout(request):
    db = connect()
    try:
        with db:
            db.execute(
                "DELETE FROM devices WHERE token=?",
                (digest(request.cookies.get(cookie, "")),),
            )
    finally:
        db.close()
    response = web.json_response({}, headers=headers)
    response.set_cookie(cookie, "", secure=True, httponly=True, max_age=0)
    return response


def start(room):
    if not config.exists():
        raise web.HTTPServiceUnavailable()
    cfg = settings()
    now = time.monotonic()
    for key in list(flows):
        if flows[key][0] <= now:
            flows.pop(key)
    if len(flows) >= 32:
        raise web.HTTPTooManyRequests()
    key, browser, nonce, verifier = [secrets.token_urlsafe(48) for _ in range(4)]
    flows[key] = (now + 300, digest(browser), room, nonce, verifier)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    query = urlencode(
        dict(
            client_id=cfg["client"],
            redirect_uri=cfg["redirect"],
            response_type="code",
            scope="openid",
            state=key,
            nonce=nonce,
            code_challenge=challenge,
            code_challenge_method="S256",
            prompt="select_account",
        )
    )
    response = web.json_response(
        {"url": cfg["issuer"] + "/oauth/v2/authorize?" + query}, headers=headers
    )
    response.set_cookie(
        flow_cookie, browser, secure=True, httponly=True, samesite="Lax", max_age=300
    )
    return response


async def exchange(cfg, code, verifier, nonce):
    issuer = cfg["issuer"]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as client:
        async with client.post(
            issuer + "/oauth/v2/token",
            allow_redirects=False,
            auth=aiohttp.BasicAuth(cfg["client"], cfg["secret"]),
            data=dict(
                code=code,
                grant_type="authorization_code",
                redirect_uri=cfg["redirect"],
                code_verifier=verifier,
            ),
        ) as r:
            r.raise_for_status()
            token = (await r.json())["id_token"]
        async with client.get(issuer + "/oauth/v2/keys", allow_redirects=False) as r:
            r.raise_for_status()
            keys = jwt.PyJWKSet.from_dict(await r.json(content_type=None))
    key = keys[jwt.get_unverified_header(token)["kid"]]
    claims = jwt.decode(
        token,
        key.key,
        algorithms=["RS256"],
        issuer=issuer,
        audience=cfg["client"],
        options={"require": ["exp", "iat", "sub", "nonce", "iss", "aud"]},
    )
    if claims["nonce"] != nonce or claims.get("azp", cfg["client"]) != cfg["client"]:
        raise ValueError()
    return claims["sub"]


async def callback(request, rooms):
    def redirect(result):
        return web.HTTPSeeOther(location=os.environ.get("SOFAHELM_BASE_PATH","") + "/?login=" + result, headers=headers)

    key = request.query.get("state", "")
    flow = flows.get(key)
    if not flow or digest(request.cookies.get(flow_cookie, "")) != flow[1]:
        raise redirect("failed")
    expires, _, room, nonce, verifier = flows.pop(key)
    if expires <= time.monotonic() or rooms.get(room, 0) <= time.monotonic():
        raise redirect("expired")
    cfg = settings()
    try:
        subject = await exchange(cfg, request.query["code"], verifier, nonce)
    except (
        aiohttp.ClientError,
        asyncio.TimeoutError,
        jwt.PyJWTError,
        ValueError,
        KeyError,
        TypeError,
    ):
        raise redirect("failed")
    if subject not in cfg["members"] and cfg.get("household") is not True:
        raise redirect("denied")
    token = secrets.token_urlsafe(36)
    lifetime = 90 * 86400
    db = connect()
    try:
        with db:
            pair = (cfg["issuer"], subject)
            db.execute(
                "INSERT OR IGNORE INTO profiles VALUES (?,?,?)",
                (secrets.token_hex(16), *pair),
            )
            pid = db.execute(
                "SELECT id FROM profiles WHERE issuer=? AND subject=?", pair
            ).fetchone()[0]
            db.execute(
                "DELETE FROM devices WHERE expires<=? OR token=?",
                (time.time(), digest(request.cookies.get(cookie, ""))),
            )
            db.execute(
                "INSERT INTO devices VALUES (?,?,?)",
                (digest(token), pid, time.time() + lifetime),
            )
    finally:
        db.close()
    response = redirect("ok")
    response.set_cookie(
        cookie, token, secure=True, httponly=True, samesite="Strict", max_age=lifetime
    )
    response.set_cookie(flow_cookie, "", secure=True, httponly=True, max_age=0)
    raise response


apps = ("Netflix", "Viki", "Jellyfin", "Photos", "Watch", "Games", "Lingopie", "Nebula", "Music", "Prime", "AmazonMusic")


def save_apps(request, text):
    member = profile(request)
    if not member:
        raise web.HTTPForbidden()
    try:
        hidden = json.loads(text)
    except ValueError:
        raise web.HTTPBadRequest()
    if (
        not isinstance(hidden, list)
        or len(hidden) >= len(apps)
        or not all(x in apps for x in hidden)
    ):
        raise web.HTTPBadRequest()
    db = connect()
    try:
        with db:
            db.execute(
                "INSERT OR REPLACE INTO preferences VALUES (?,?)",
                (member["id"], json.dumps(hidden)),
            )
    finally:
        db.close()
    return web.json_response({"hidden": hidden}, headers=headers)


# Only identifiers are stored. A blank override explicitly selects manual entry.
sources = {"Amazon": ("Prime","AmazonMusic"),
           "Zitadel": ("Music","Jellyfin","Photos","Games","Watch")}


def identifiers(member):
    values = {"Amazon": "", "Zitadel": member.get("login","")}
    db = connect()
    try:
        values.update(db.execute("SELECT source,email FROM identifiers WHERE profile=?", (member["id"],)))
    finally:
        db.close()
    return values


def sign_in_settings(request, source=None, email=""):
    import re
    member = profile(request)
    if not member:
        raise web.HTTPForbidden()
    if source is not None:
        email = email.strip()
        if source not in sources or (email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email)):
            raise web.HTTPBadRequest()
        db = connect()
        try:
            with db:
                db.execute("INSERT OR REPLACE INTO identifiers VALUES (?,?,?)",
                           (member["id"],source,email))
        finally:
            db.close()
    return web.json_response(identifiers(member),headers=headers)


def channel_history(profile_id, items=None):
    db = connect()
    try:
        with db:
            if items is not None:
                db.execute("INSERT OR REPLACE INTO channel_history VALUES (?,?)",
                           (profile_id,json.dumps(items)))
            row=db.execute("SELECT played FROM channel_history WHERE profile=?",(profile_id,)).fetchone()
            return json.loads(row[0]) if row else []
    finally:
        db.close()
