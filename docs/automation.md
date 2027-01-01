# Local automation API

[OpenAPI 3.1](../contracts/openapi.yaml) · [Decision](adr/0008-scoped-api.md) · [Spec](../specs/003-room-api/spec.md)

The API is disabled unless the operator sets SOFAHELM_GRANTS before starting the controller. Use only temporary test data on a trusted workstation. The browser interface and this API share the same loopback port. Never forward it to the LAN. The file contains secrets, must be owner-only and should be outside version control. Removing the file does not revoke a running controller's in-memory grants. Stop the lab to revoke immediately.

Generate a one-hour control grant for Living room without printing the bearer token. The example refuses to overwrite existing grants.

```sh
mkdir -p private
export SOFAHELM_GRANTS="$PWD/private/grants.json"
python3 - <<'PY'
import datetime, json, os, secrets
expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
with os.fdopen(os.open(os.environ["SOFAHELM_GRANTS"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    json.dump([dict(token=secrets.token_urlsafe(32), rooms=["living"],
                    permission="control", expires=expires.isoformat())], f)
PY
go run ./cmd/controller
```

Use the printed login and pairing code in the browser. In another terminal at the repository root, run the example client with the origin printed by the controller. It lists only permitted devices unless an action and device are explicitly given.

```sh
python3 scripts/remote.py http://127.0.0.1:PORT
python3 scripts/remote.py http://127.0.0.1:PORT tv-a photos
```

A read grant allows observations only. A control grant adds Home, Photos, Search and launcher navigation. Commands carry the observed controller epoch, room, assignment, connection generation and revision. Obtain a new snapshot after any stale response. A repeated request must use the original ID and identical data. Receipts are scoped to the grant for five minutes with a limit of 4096 per grant. Never automatically repeat an uncertain effect. No text, audio, arbitrary keys, executable names or URLs are accepted.

## Optional MCP client access

Set SOFAHELM_MCP=1 **and** configure SOFAHELM_GRANTS before startup to enable the stateless Streamable HTTP route at /mcp on the same loopback origin. Leave it disabled for ordinary browser use. The lab accepts only authenticated machine requests without a browser Origin. The example is for a local development client that supports a bearer header. No cloud service, OAuth provider or household gateway is registered.

A read grant provides list_rooms and get_state. Control adds home, open_photos and open_search. For an action, use the exact room, epoch, generation and revision returned by get_state, plus a unique requestId. Reuse the ID only for the identical retry. The internal action has three seconds from receipt. The receipt store is shared with REST but uses a separate key namespace. A rejected action requires reviewing state. No tools activate a microphone or run arbitrary input.

The [official SDK](https://github.com/modelcontextprotocol/go-sdk) client test runs with `go test -race -run TestMCP ./internal/api`. The browser test also sends a machine tool call through the actual lab controller and observes the TV window.

## Health and metrics

GET /livez checks HTTP availability. GET /readyz verifies the controller is accepting operation during its lifecycle. It remains ready when a TV is unavailable. Neither endpoint reports inventory. With a machine grant, GET /metrics returns the Prometheus sofahelm_agent_online gauge for authorized paired rooms. Unpaired rooms are omitted. No exporter, external telemetry or monitoring target is configured.
