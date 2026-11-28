"""Verify media admission on the public TLS ingress without creating an attempt."""
import json
import os
import secrets
import ssl
from urllib.parse import urlsplit
from uuid import uuid4

import certifi
from websockets.exceptions import ConnectionClosedError
from websockets.sync.client import connect


def main():
    host = urlsplit(os.environ["CASES_URL"]).hostname
    assert host
    uri = f"wss://{host}/v2/attempts/{uuid4()}/media"
    context = ssl.create_default_context(cafile=certifi.where())
    invalid = json.dumps({"type": "admit", "ticket": secrets.token_urlsafe(32)})
    for frame in (None, invalid, invalid):
        with connect(uri, subprotocols=["avelius.media.v2"], ssl=context, open_timeout=6, close_timeout=2) as connection:
            if frame is not None:
                connection.send(frame)
            try:
                connection.recv(timeout=8)
            except ConnectionClosedError as error:
                assert error.rcvd is not None and error.rcvd.code == 1008, "Missing admission denial"
            else:
                raise AssertionError("Unexpected media admission")
    print("Public TLS media admission denial passed.")


if __name__ == "__main__":
    main()
