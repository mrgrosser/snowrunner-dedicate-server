#!/bin/sh
# Initial acceptance on a dedicated, idle stack. Creates an identifiable test world.
set -eu
cd "$(dirname "$0")/.."
. ./deployment/compose.sh
probe="probe_$(date +%s)"
call() {
    compose exec -T server python - "$1" "$probe" <<'PY'
from pathlib import Path
import http.client, json, os, ssl, sys

operation, world = sys.argv[1:]
config = Path(os.environ["SR_CONFIG_DIR"])
token = Path(os.environ.get("SR_ADMIN_TOKEN_FILE", config / "admin.token")).read_text().strip()
tls = ssl.create_default_context(cafile=str(config / "host.pem"))
c = http.client.HTTPSConnection("127.0.0.1", int(os.environ["SR_ADMIN_PORT"]), context=tls, timeout=5)
headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
if operation == "create":
    c.request("POST", "/api/worlds/create", json.dumps({"world":world, "map":"level_us_01_01", "hour":7}), headers)
else:
    c.request("GET", "/api/status", headers=headers)
r = c.getresponse()
if not 200 <= r.status < 300:
    sys.exit("Admin service returned HTTP " + str(r.status))
body = json.load(r)
if operation == "verify":
    if not any(w["world"] == world and w["hour"] == 7 and w["revision"] > 0 for w in body["worlds"]):
        sys.exit("Expected world missing after restart")
    print("Verified persisted world", world)
PY
}
call create
call verify
compose restart server
compose up -d --wait --wait-timeout 120 --no-recreate server
call verify
