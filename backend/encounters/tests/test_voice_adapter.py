"""Fictional provider responses passed through the same HTTP boundary as live issuance."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from avelius_contracts.examples import example
from avelius_contracts.models import Bundle

from app.voice import AmbiguousIssue, Binding, ElevenLabsAdapter, FixtureAdapter, VoiceUnavailable, get_adapter

NOW = datetime(2026, 11, 28, tzinfo=UTC)
CID = "conv_fictional_mara"
BRIDGE = "https://fictional.example/internal/v1/voice/chat/completions"
SOCKET_URL = f"wss://api.elevenlabs.io/v1/convai/conversation?conversation_signature=fixture&conversation_id={CID}"


@pytest.fixture
def bundle():
    return Bundle.model_validate(example("bundle"))


@pytest.fixture
def provider(bundle):
    binding = Binding(agent_id="agent_private", version_id="immutable_v1", voice_key="mara-en-v1",
                      voice_id="voice_en", turn_bridge_url=BRIDGE, verified_turn_bridge=True,
                      ios_transport="websocket")
    agent = {"agent_id": binding.agent_id, "version_id": binding.version_id,
             "platform_settings": {"auth": {"enable_auth": True}, "overrides": {"custom_llm_extra_body": False},
                                   "privacy": {"record_voice": False, "retention_days": 7,
                                               "delete_transcript_and_pii": True},
                                   "workspace_overrides": {"webhooks": {"events": ["transcript"]}}},
             "conversation_config": {"tts": {"voice_id": "voice_en"},
                                     "agent": {"language": "en", "first_message": bundle.selected_preset.opening,
                                               "prompt": {"llm": "custom-llm",
                                                          "backup_llm_config": {"preference": "disabled"},
                                                          "custom_llm": {"url": BRIDGE, "api_key": {"secret_id": "ref"}}}}}}
    # Fictional system metadata exercises binding. A native revision variable is unverified.
    agent["conversation_config"]["agent"]["prompt"]["custom_llm"]["request_headers"] = {
        "X-Conversation-ID": {"variable_name": "system__conversation_id"},
        "X-Source-Turn-Key": {"variable_name": "system__fixture_source_key"},
        "X-Source-Revision": {"variable_name": "system__fixture_source_revision"},
    }
    replies = {"agents/agent_private": agent, "conversation/token": {"token": "one-use", "conversation_id": CID},
               "conversation/get-signed-url": {"signed_url": SOCKET_URL},
               "conversations/" + CID: {"conversation_id": CID, "status": "done", "transcript": [
                   {"role": "user", "time_in_call_secs": 1, "message": "How are you?", "hidden": "discard"}],
                   "private_metadata": "discard"}}
    calls = []

    def handle(request):
        assert request.headers["xi-api-key"] == "test-only-key"
        assert request.url.host == "api.elevenlabs.io"
        calls.append(request)
        payload = replies[request.url.path.removeprefix("/v1/convai/")]
        if isinstance(payload, Exception):
            raise payload
        return httpx.Response(200, json=payload)

    adapter = ElevenLabsAdapter("test-only-key", {f"{bundle.case_id}/{bundle.draft_revision}": binding},
                                clock=lambda: NOW, transport=httpx.MockTransport(handle))
    return adapter, replies, calls


@pytest.mark.parametrize(("client", "mode", "value"), [("web", "webrtc", "conversation_token"),
                                                     ("ios", "websocket", "signed_url")])
def test_private_issue(provider, bundle, client, mode, value):
    adapter, _, calls = provider
    issued = adapter.issue(uuid4(), bundle, client)
    assert issued.conversation_id == CID
    assert set(issued.join.model_dump()) == {"transport", value, "expires_at"}
    assert issued.join.expires_at == NOW + timedelta(seconds=45)
    assert issued.join.transport == mode
    params = dict(calls[-1].url.params)
    assert params.pop("version_id") == "immutable_v1"
    assert params.pop("agent_id") == "agent_private"
    assert params == ({"include_conversation_id": "true"} if client == "ios" else {})
    assert not calls[-1].content


@pytest.mark.parametrize(("parts", "replacement"), [
    (("platform_settings", "auth", "enable_auth"), False),
    (("platform_settings", "privacy", "record_voice"), True),
    (("platform_settings", "privacy", "retention_days"), -1),
    (("platform_settings", "privacy", "delete_transcript_and_pii"), False),
    (("platform_settings", "workspace_overrides", "webhooks", "events"), ["transcript", "audio"]),
    (("platform_settings", "overrides"), {"conversation_config_override": {"tts": {"voice_id": True}}}),
    (("conversation_config", "tts", "voice_id"), "wrong_voice"),
    (("conversation_config", "agent", "first_message"), "Different opening"),
    (("conversation_config", "agent", "prompt", "custom_llm", "url"), "https://wrong.example"),
    (("conversation_config", "agent", "prompt", "backup_llm_config"), {"preference": "default"}),
    (("conversation_config", "agent", "prompt", "custom_llm", "request_headers"), {}),
    (("conversation_config", "agent", "prompt", "custom_llm", "request_headers", "X-Conversation-ID"),
     {"variable_name": "system__user_id"}),
    (("conversation_config", "agent", "prompt", "custom_llm", "request_headers", "X-Source-Revision"), "1"),
    (("conversation_config", "agent", "prompt", "custom_llm", "request_headers", "X-Source-Turn-Key"),
     {"variable_name": "system__user_id"}),
    (("version_id",), "new_version"),
])
def test_changed_settings_block_issuance(provider, bundle, parts, replacement):
    adapter, replies, calls = provider
    section = replies["agents/agent_private"]
    for part in parts[:-1]:
        section = section[part]
    section[parts[-1]] = replacement
    with pytest.raises(VoiceUnavailable):
        adapter.issue(uuid4(), bundle, "web")
    assert len(calls) == 1


@pytest.mark.parametrize("response", [{"token": "only"}, {"conversation_id": CID}, {"token": "", "conversation_id": CID},
                                      httpx.ReadTimeout("permanent credential sentinel")])
def test_unknown_outcome_never_returns_a_join(provider, bundle, response):
    adapter, replies, calls = provider
    replies["conversation/token"] = response
    with pytest.raises(AmbiguousIssue) as failure:
        adapter.issue(uuid4(), bundle, "web")
    assert "sentinel" not in str(failure.value)
    assert len(calls) == 2


def test_signed_url_requires_pre_response_binding(provider, bundle):
    adapter, replies, _ = provider
    replies["conversation/get-signed-url"] = {"signed_url": SOCKET_URL.split("&")[0]}
    with pytest.raises(AmbiguousIssue):
        adapter.issue(uuid4(), bundle, "ios")


def test_unverified_bridge_fails_before_provider_issue(provider, bundle):
    adapter, _, calls = provider
    key, binding = next(iter(adapter.bindings.items()))
    adapter.bindings[key] = binding.model_copy(update={"verified_turn_bridge": False})
    with pytest.raises(VoiceUnavailable):
        adapter.issue(uuid4(), bundle, "web")
    assert not calls


def test_closure_fetch_playback_and_no_resume(provider):
    adapter, replies, calls = provider
    assert adapter.fetch_transcript(CID) == {"conversation_id": CID, "status": "done", "transcript": [
        {"role": "user", "time_in_call_secs": 1, "message": "How are you?"}]}
    assert adapter.close(CID)
    replies["conversations/" + CID]["status"] = "in-progress"
    assert not adapter.close(CID)
    assert adapter.fetch_transcript(CID) is None
    assert adapter.resume(CID, "ios") is None
    assert adapter.playback_prefix(CID, "turn_123", 500) is None
    assert len(calls) == 4


def test_retention_independent_of_attempt_removal(provider):
    adapter, replies, _ = provider
    assert adapter.check_retention(7)
    assert not adapter.check_retention(30)
    replies["agents/agent_private"]["platform_settings"]["privacy"]["record_voice"] = True
    assert not adapter.check_retention(7)


def test_fixture_operations_without_cases_or_network(bundle):
    aid = uuid4()
    adapter = FixtureAdapter(clock=lambda: NOW)
    issued = adapter.issue(aid, bundle, "web")
    assert issued.conversation_id == f"fixture-{aid}"
    assert issued.join.expires_at == NOW + timedelta(seconds=60)
    assert issued.join.transport == "webrtc"
    resumed = adapter.resume(issued.conversation_id, "ios")
    assert resumed.conversation_id == issued.conversation_id
    assert resumed.join.transport == "websocket"
    assert FixtureAdapter().close(issued.conversation_id)
    assert not adapter.close("unrelated")
    assert FixtureAdapter(can_resume=False).resume(issued.conversation_id, "ios") is None
    assert adapter.playback_prefix(issued.conversation_id, "turn_123", 500) is None


def test_mode_is_explicit(monkeypatch):
    monkeypatch.delenv("ADAPTER_MODE", raising=False)
    with pytest.raises(VoiceUnavailable):
        get_adapter()
    monkeypatch.setenv("ADAPTER_MODE", "fixture")
    assert isinstance(get_adapter(), FixtureAdapter)
    monkeypatch.setenv("ADAPTER_MODE", "elevenlabs")
    monkeypatch.delenv("ELEVENLABS_BINDINGS", raising=False)
    assert not get_adapter().check_retention(7)
