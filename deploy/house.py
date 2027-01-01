"""Read a fixed set of house sensors and publish a minimal, credential-free snapshot."""

import json
import math
from datetime import datetime
from pathlib import Path
import re
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def number(value):
    x = float(value)
    if not math.isfinite(x):
        raise ValueError()
    return round(x, 2)


def collect(conf, read):
    weather = conf["weather"]
    if not re.fullmatch(r"weather\.\w+", weather):
        raise ValueError()
    now = time.time()
    data = {"at": int(now)}
    current = read("states/" + weather)
    attrs = current["attributes"]
    data.update(
        temp=round(number(attrs["temperature"])),
        unit=attrs["temperature_unit"],
        condition=current["state"][:28],
    )
    hourly = read(
        "services/weather/get_forecasts?return_response",
        {"entity_id": weather, "type": "hourly"},
    )["service_response"][weather]["forecast"]
    hours = []
    for row in hourly:
        ts = int(datetime.fromisoformat(row["datetime"]).timestamp())
        if ts < now - 3600 or ts > now + 48 * 3600:
            continue
        if ts < now + 24 * 3600:
            hours.append(number(row["temperature"]))
        if (
            row.get("condition")
            in ("rainy", "pouring", "lightning-rainy", "snowy-rainy")
            and "rain" not in data
        ):
            data["rain"] = ts
    if hours:
        data.update(high=round(max(hours)), low=round(min(hours)))
    if len(hourly) >= 47 and "rain" not in data:
        data["dry"] = True
    for field, units in (
        ("daily", {"MWh": 1000, "kWh": 1, "Wh": 0.001}),
        ("power", {"kW": 1, "W": 0.001}),
    ):
        sensor = conf.get(field, "")
        if not re.fullmatch(r"sensor\.\w+", sensor):
            continue
        try:
            row = read("states/" + sensor)
            data[field] = number(
                float(row["state"]) * units[row["attributes"]["unit_of_measurement"]]
            )
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return data


def main():
    conf = json.loads(Path("/etc/sofahelm-house.json").read_text())
    if not conf["url"].startswith("https://"):
        raise ValueError()
    opener = build_opener(Direct)

    def read(path, body=None):
        req = Request(
            conf["url"].rstrip("/") + "/api/" + path,
            headers={
                "Authorization": "Bearer " + conf["token"],
                "Content-Type": "application/json",
            },
            data=json.dumps(body).encode() if body else None,
        )
        with opener.open(req, timeout=8) as response:
            return json.load(response)

    data = collect(conf, read)
    tmp = Path("/var/lib/sofahelm-house/summary.tmp")
    tmp.write_text(json.dumps(data))
    tmp.chmod(0o640)
    tmp.replace(tmp.with_suffix(".json"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("House summary unavailable")
