"""Only server-selected titles may be sent to the room."""

import json
import re
from pathlib import Path

library = Path("/etc/sofahelm-kids.json")
ratings = {"G", "TV-Y", "TV-G"}
patterns = {
    "Jellyfin": r"/web/#/details\?id=[a-f0-9]{32}&serverId=[a-f0-9]{32}",
    "Netflix": r"/title/[0-9]+",
    "Viki": r"/(?:tv|movies|videos)/[\w-]+",
}


def catalog():
    if not library.exists():
        return {}
    items = json.loads(library.read_text())
    return {
        k: v
        for k, v in items.items()
        if v["rating"] in ratings
        and v["app"] in patterns
        and re.fullmatch(patterns[v["app"]], v["route"])
    }
