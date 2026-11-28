"""Real client and TLS server using the same WebSocket implementation and limits as Compose."""
import json
import socket
import ssl
import threading
import time

import pytest
import trustme
import uvicorn
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from app.media_protocol import PROTOCOL
from test_stream_evidence import call


def test_wss_admission_origin_product_only_and_sanitized_failure(call, tmp_path, monkeypatch, caplog):
    client, headers, aid, _ = call
    url = f"/v2/attempts/{aid}"
    origin = "https://learn.example.invalid"
    monkeypatch.setenv("AVELIUS_MEDIA_ORIGINS", origin)
    ticket = client.post(url + "/join", headers=headers).json()["ticket"]
    ca = trustme.CA()
    leaf = ca.issue_cert("localhost")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    leaf.cert_chain_pems[0].write_to_path(cert)
    leaf.private_key_pem.write_to_path(key)
    trust = ssl.create_default_context()
    ca.configure_trust(trust)
    config = uvicorn.Config(client.app, ws="websockets", ws_max_size=8192, ws_max_queue=8,
                            ssl_certfile=str(cert), ssl_keyfile=str(key), log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server_thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        server_thread.start()
        try:
            deadline = time.monotonic() + 3
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.01)
            assert server.started
            address = f"wss://localhost:{sock.getsockname()[1]}" + url + "/media"
            def peer(suffix="", browser_origin=origin):
                return connect(address + suffix, ssl=trust, subprotocols=[PROTOCOL], origin=browser_origin,
                               open_timeout=3, close_timeout=1, proxy=None)
            with pytest.raises(InvalidStatus) as denied:
                with peer(browser_origin="https://other.invalid"):
                    pass
            assert denied.value.response.status_code == 403
            with pytest.raises(InvalidStatus):
                with peer(suffix="?key=PRIVATE_QUERY_TEST"):
                    pass
            with peer() as ws:
                ws.send(json.dumps({"type": "admit", "ticket": ticket}))
                assert json.loads(ws.recv(timeout=2)) == {"type": "ready", "epoch": 1}
                with peer() as duplicate:
                    duplicate.send(json.dumps({"type":"admit","ticket":ticket}))
                    with pytest.raises(ConnectionClosed):
                        duplicate.recv(timeout=2)
                ws.send(json.dumps({"type":"audio", "seq":0, "pcm":"AAA="}))
                assert json.loads(ws.recv(timeout=2))["speaker"] == "student"
                received = []
                for expected in ["audio", "audio_end"]:
                    frame = json.loads(ws.recv(timeout=2))
                    received.append(frame)
                    assert frame["type"] == expected
                ws.send(json.dumps({"type":"played", "turn_id":frame["turn_id"], "samples":frame["samples"]}))
                caption = json.loads(ws.recv(timeout=2))
                assert set(caption) == {"type", "speaker", "turn_id", "text"}
                ws.send(json.dumps({"type":"session.update","instructions":"PRIVATE_CONTROL_TEST"}))
                assert json.loads(ws.recv(timeout=2)) == {"type": "state", "state": "interrupted"}
                with pytest.raises(ConnectionClosed):
                    ws.recv(timeout=2)
                public = json.dumps(received + [caption])
                assert "ACTOR_PRIVATE" not in public and "instructions" not in public
            assert "PRIVATE_QUERY_TEST" not in caplog.text and "PRIVATE_CONTROL_TEST" not in caplog.text
        finally:
            server.should_exit = True
            server_thread.join(timeout=5)
            assert not server_thread.is_alive()
