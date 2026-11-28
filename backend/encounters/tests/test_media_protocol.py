import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from app.media_protocol import Audio, MediaFault, parse_frame
from app.realtime import SocketPeer, configure


def test_admission_and_audio_are_separate_allowlists():
    initial = '{"type":"admit","ticket":"local-fictional-ticket"}'
    assert parse_frame(initial, admitting=True).ticket == "local-fictional-ticket"
    audio = '{"type":"audio","seq":0,"pcm":"AAA="}'
    assert isinstance(parse_frame(audio), Audio)
    for payload, admitting in [(initial, False), (audio, True), ('{"type":"session.update"}', False),
                              (audio.replace("AAA=", "AA=="), False), (audio.replace("0", "false"), False),
                              (audio.replace("AAA=", "A"*6404), False),
                              ('{"type":"ping","instructions":"private"}', False)]:
        with pytest.raises(MediaFault):
            parse_frame(payload, admitting=admitting)


def test_server_owned_websocket_sends_one_card_and_reports_upstream_loss():
    async def probe():
        captured = []
        async def fake(socket):
            session = {"id": "s_fixture", "model": "fixture"}
            await socket.send(json.dumps({"type": "session.created", "session": session}))
            update = json.loads(await socket.recv())
            captured.append(update)
            await socket.send(json.dumps({"type": "session.updated",
                                         "session": session | update["session"]}))
            captured.append(json.loads(await socket.recv()))
            captured.append(json.loads(await socket.recv()))
            await socket.close(code=1011)

        async with serve(fake, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}", proxy=None) as socket:
                peer = SocketPeer(socket)
                sid = await configure(peer, {"voice": "coral", "facts": ["private-marker"]}, "fixture")
                assert sid == "s_fixture"
                await peer.send({"type": "input_audio_buffer.append", "audio": "AAA="})
                with pytest.raises(MediaFault, match="interrupted"):
                    await peer.receive()
        assert [e["type"] for e in captured] == ["session.update", "response.create", "input_audio_buffer.append"]
        assert sum("private-marker" in json.dumps(e) for e in captured) == 1
        assert captured[0]["session"]["tools"] == []

    asyncio.run(probe())


def test_mismatched_model_pin_stops_before_card_or_upstream_admission(monkeypatch):
    from types import SimpleNamespace
    from app import realtime
    class Peer:
        async def receive(self):
            return {"type":"session.created", "session":{"id":"voice","model":"different-model"}}
        async def send(self, _):
            pytest.fail("The card reached the wrong model")
    async def run():
        with pytest.raises(MediaFault):
            await configure(Peer(), {"voice":"coral"}, "approved-model")
        monkeypatch.setenv("AVELIUS_VOICE_MODE", "openai")
        monkeypatch.setenv("OPENAI_REALTIME_MODEL", "gpt-realtime-approved-2026-01-01")
        monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "fictional")
        monkeypatch.setenv("AVELIUS_OPENAI_RETENTION_VERIFIED", "1")
        monkeypatch.setenv("AVELIUS_VOICE_MAX_SECONDS", "10")
        monkeypatch.setenv("AVELIUS_PROVIDER_CONFIG_VERSION", "realtime-en-v1/gpt-realtime-approved-2026-01-01")
        monkeypatch.setattr(realtime, "open_realtime", lambda *args: pytest.fail("An upstream was opened"))
        with pytest.raises(MediaFault):
            async with realtime.open_peer(SimpleNamespace(provider_config_version="realtime-en-v1/old")):
                pass
    asyncio.run(run())
