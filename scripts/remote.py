"""Local example client. Uses the first grant, never a URL-supplied token."""
import argparse
import http.client
import json
import os
import secrets
import time
from urllib.parse import urlsplit

parser = argparse.ArgumentParser()
parser.add_argument("origin")
parser.add_argument("device", nargs="?")
parser.add_argument("action", nargs="?", choices=["home", "photos", "search", "left", "right", "select"])
args = parser.parse_args()
url = urlsplit(args.origin)
if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
        or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment):
    parser.error("Expected the loopback origin displayed by the controller")
with open(os.environ.get("SOFAHELM_GRANTS", "private/grants.json")) as f:
    token = json.load(f)[0]["token"]

def request(path, body=None):
    headers = {"Authorization": "Bearer " + token}
    if body:
        headers.update({"Content-Type": "application/json", "Idempotency-Key": secrets.token_hex(16)})
    conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=5)
    try:
        conn.request("POST" if body else "GET", "/api/v1/" + path,
                     json.dumps(body) if body else None, headers)
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f"Request returned HTTP {response.status}. Check current state before retrying.")
        return json.load(response)
    finally:
        conn.close()

devices = request("devices")
if not args.device:
    print(json.dumps(devices, indent=2))
else:
    device = next((d for d in devices if d["device"] == args.device), None)
    if not device or not device["online"] or not args.action:
        parser.error("Choose an available device and an action")
    command = {k: device[k] for k in ("epoch", "room", "assignment", "generation", "revision")}
    command.update(op=args.action, expires=int(time.time()*1000)+700)
    print(json.dumps(request("devices/" + args.device + "/commands", command)))
