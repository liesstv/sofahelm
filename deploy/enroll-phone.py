"""Run as sofahelm on the hub. Deliver stdout privately to the owner."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import time

os.umask(0o077)
state = Path("/var/lib/sofahelm-approval")
code = secrets.token_hex(10).upper()
tmp = state / "setup.tmp"
tmp.write_text(json.dumps({
    "hash": hashlib.sha256(code.encode()).hexdigest(),
    "expires": time.time() + 48 * 3600,
}))
tmp.replace(state / "setup")
print(code)
