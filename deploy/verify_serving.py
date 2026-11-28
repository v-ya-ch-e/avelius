"""Read-only release probes through the serving HTTPS origin. Receive the bearer on stdin."""
import json
import ssl
import sys
from urllib.parse import urlsplit
from uuid import uuid4

import httpx


def verify(origin, bearer, *, media=True, context=None):
    if urlsplit(origin).scheme != "https" or not bearer:
        raise ValueError("Secure origin and release credential required")
    context = context or ssl.create_default_context()
    with httpx.Client(base_url=origin, verify=context, timeout=8, trust_env=False) as client:
        for path, field in (("/v1/practice", "brief"), ("/v1/attempts/latest", "attempt")):
            if client.get(path).status_code != 401:
                raise RuntimeError("Missing bearer rejection")
            reply = client.get(path, headers={"Authorization": "Bearer " + bearer})
            if reply.status_code != 200 or field not in reply.json():
                raise RuntimeError("Authenticated read failed")
        if client.get("/internal/v1/voice/turn").status_code != 404:
            raise RuntimeError("Private route reachable")
    if media:
        # Old images can verify HTTP during rollback without the v2 WebSocket dependency.
        from websockets.exceptions import ConnectionClosed
        from websockets.sync.client import connect

        address = "wss://" + urlsplit(origin).netloc + f"/v2/attempts/{uuid4()}/media"
        with connect(address, ssl=context, subprotocols=["avelius.media.v2"], proxy=None,
                     open_timeout=5, close_timeout=2) as ws:
            ws.send(json.dumps({"type": "admit", "ticket": "invalid-release-probe-ticket"}))
            try:
                ws.recv(timeout=5)
            except ConnectionClosed as error:
                if error.rcvd and error.rcvd.code == 1008:
                    return
            raise RuntimeError("Invalid media admission was not rejected")


if __name__ == "__main__":
    try:
        verify(sys.argv[1], sys.stdin.read().strip(), media=sys.argv[2] == "v2")
    except Exception:
        raise SystemExit("Serving HTTPS or media verification failed.") from None
