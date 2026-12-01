"""Probe the private management endpoint using the service's own certificate."""
import http.client
import json
import os
from pathlib import Path
import ssl


def main():
    cert = Path(os.environ.get("SR_CONFIG_DIR", "/srv/config")) / "host.pem"
    tls = ssl.create_default_context(cafile=str(cert))
    conn = http.client.HTTPSConnection("127.0.0.1", int(os.environ.get("SR_ADMIN_PORT", 8080)),
                                       timeout=3, context=tls)
    try:
        conn.request("GET", "/healthz")
        reply = conn.getresponse()
        if reply.status != 200 or json.loads(reply.read(1024)).get("status") not in ("ok", "healthy"):
            raise SystemExit("Runtime is not ready")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
