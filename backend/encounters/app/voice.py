"""Private provider operations. Never serialize an Issued object to the learner."""
import json
import os
import re
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
from avelius_contracts.models import Bundle, WebRTC, WebSocket
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from .interfaces import Issued

Clock = Callable[[], datetime]
PROVIDER_ID = re.compile(r"[A-Za-z0-9_-]{1,200}\Z")


def utcnow() -> datetime:
    return datetime.now(UTC)


class VoiceUnavailable(RuntimeError):
    """Safe, retryable configuration, transport or evidence error."""


class AmbiguousIssue(VoiceUnavailable):
    """A provider credential may already exist. Never issue again on this attempt."""


class FixtureAdapter:
    """A fictional, stateless provider. A worker can confirm closure after an API restart."""

    def __init__(self, clock: Clock = utcnow, *, can_resume=True, retention_days=7):
        self.clock = clock
        self.can_resume = can_resume
        self.retention_days = retention_days

    def _join(self, conversation_id, client):
        secret = secrets.token_urlsafe(24)
        expires = self.clock() + timedelta(seconds=60)
        if client == "web":
            join = WebRTC(transport="webrtc", conversation_token=secret, expires_at=expires)
        elif client == "ios":
            join = WebSocket(transport="websocket", signed_url=f"wss://fixture.invalid/join?key={secret}",
                             expires_at=expires)
        else:
            raise VoiceUnavailable("Unsupported voice client")
        return Issued(conversation_id, join)

    def issue(self, attempt_id: UUID, bundle: Bundle, client: str) -> Issued:
        if not bundle.selected_preset.voice_key or not bundle.selected_preset.opening:
            raise VoiceUnavailable("Voice configuration is incomplete")
        return self._join(f"fixture-{attempt_id}", client)

    def resume(self, conversation_id, client):
        if self.can_resume and self.close(conversation_id):
            return self._join(conversation_id, client)
        return None

    def close(self, conversation_id):
        # The simulated provider holds no remote socket or audio.
        return bool(re.fullmatch(r"fixture-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", conversation_id))

    def check_retention(self, days):
        return 0 < days == self.retention_days

    def fetch_transcript(self, conversation_id):
        # The integration fixture delivers signed finals through the native webhook.
        return None

    def playback_prefix(self, conversation_id, turn_key, played_ms):
        return None


class Binding(BaseModel):
    """Team-configured immutable provider agent version for one saved patient profile."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    agent_id: str = Field(pattern=r"^agent_[A-Za-z0-9_-]+$")
    version_id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    voice_key: str
    voice_id: str
    turn_bridge_url: str = Field(pattern=r"^https://")
    verified_turn_bridge: bool = False
    ios_transport: str | None = Field(default=None, pattern=r"^(webrtc|websocket)$")


def _disabled(value):
    if isinstance(value, dict):
        return all(_disabled(child) for child in value.values())
    return value is False or value is None


def _trusted_turn_headers(llm):
    mappings = {k.lower(): value for k, value in llm.get("request_headers", {}).items()}
    if mappings.get("x-conversation-id") != {"variable_name": "system__conversation_id"}:
        return False
    # A fixed header or client-init variable cannot distinguish retries from new utterances.
    # The operator still has to establish actual key/revision semantics in the bounded probe.
    for header in ("x-source-turn-key", "x-source-revision"):
        setting = mappings.get(header)
        variable = setting.get("variable_name") if isinstance(setting, dict) else None
        if not isinstance(variable, str) or not variable.startswith("system__"):
            return False
        if variable in {"system__user_id", "system__conversation_id", "system__conversation_history",
                        "system__initiator_id", "system__call_duration_secs"} or variable.startswith("system__time"):
            return False
    if mappings["x-source-turn-key"] == mappings["x-source-revision"]:
        return False
    return True


def _retention(platform, days):
    privacy = platform.get("privacy", {})
    hooks = platform.get("workspace_overrides", {}).get("webhooks", {})
    return (
        privacy.get("record_voice") is False
        and privacy.get("retention_days") == days
        and privacy.get("delete_transcript_and_pii") is True
        and hooks.get("events") == ["transcript"]
        and not hooks.get("send_audio")
    )


class ElevenLabsAdapter:
    """Use a pinned private agent version with an authenticated, verified server turn bridge."""

    def __init__(self, api_key: str, bindings: dict[str, Binding], *, days=7, clock: Clock = utcnow,
                 transport: httpx.BaseTransport | None = None):
        self.api_key = api_key
        self.bindings = bindings
        self.days = days
        self.clock = clock
        self.transport = transport

    def _get(self, path, **params):
        if not self.api_key:
            raise VoiceUnavailable("Voice service requires configuration")
        try:
            with httpx.Client(base_url="https://api.elevenlabs.io/v1/convai", timeout=4,
                              transport=self.transport, follow_redirects=False) as client:
                response = client.get(path, headers={"xi-api-key": self.api_key}, params=params)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError
                return data
        except (httpx.HTTPError, ValueError):
            raise VoiceUnavailable("Voice service is unavailable") from None

    def _configuration(self, binding):
        config = self._get(f"agents/{binding.agent_id}", version_id=binding.version_id)
        if config.get("agent_id") != binding.agent_id or config.get("version_id") != binding.version_id:
            raise VoiceUnavailable("Voice version is unavailable")
        return config

    def _checked_agent(self, bundle):
        binding = self.bindings.get(f"{bundle.case_id}/{bundle.draft_revision}")
        if not binding or not binding.verified_turn_bridge:
            raise VoiceUnavailable("Private voice routing has not been verified")
        config = self._configuration(binding)
        try:
            platform = config["platform_settings"]
            conv = config["conversation_config"]
            agent = conv["agent"]
            prompt = agent["prompt"]
            llm = prompt["custom_llm"]
            ready = (
                binding.voice_key == bundle.selected_preset.voice_key
                and conv["tts"]["voice_id"] == binding.voice_id
                and agent["language"] == bundle.language
                and agent["first_message"] == bundle.selected_preset.opening
                and prompt["llm"] == "custom-llm"
                and prompt.get("backup_llm_config", {}).get("preference") == "disabled"
                and llm["url"] == binding.turn_bridge_url
                and _trusted_turn_headers(llm)
                and (llm.get("api_key") or llm.get("auth_connection"))
                and platform["auth"]["enable_auth"] is True
                and _disabled(platform["overrides"])
                and _retention(platform, self.days)
            )
        except (KeyError, TypeError, AttributeError):
            ready = False
        if not ready:
            raise VoiceUnavailable("Private voice configuration does not match this patient")
        return binding

    def issue(self, attempt_id: UUID, bundle: Bundle, client: str) -> Issued:
        binding = self._checked_agent(bundle)
        mode = "webrtc" if client == "web" else binding.ios_transport if client == "ios" else None
        if mode not in {"webrtc", "websocket"}:
            raise VoiceUnavailable("Client transport has not been verified")
        params = {"agent_id": binding.agent_id, "version_id": binding.version_id}
        # Use a short local replay window. Provider tokens have their own expiry.
        expires = self.clock() + timedelta(seconds=45)
        try:
            if mode == "webrtc":
                body = self._get("conversation/token", **params)
                token = body["token"]
                if not isinstance(token, str) or not token:
                    raise ValueError
                cid = body["conversation_id"]
                join = WebRTC(transport="webrtc", conversation_token=token, expires_at=expires)
            else:
                body = self._get("conversation/get-signed-url", include_conversation_id="true", **params)
                url = urlsplit(body["signed_url"])
                if url.scheme != "wss" or url.netloc != "api.elevenlabs.io" or url.path != "/v1/convai/conversation":
                    raise ValueError
                query = parse_qs(url.query)
                if not query.get("conversation_signature"):
                    raise ValueError
                cid = body.get("conversation_id") or query.get("conversation_id", [None])[0]
                join = WebSocket(transport="websocket", signed_url=body["signed_url"], expires_at=expires)
            if not isinstance(cid, str) or not PROVIDER_ID.fullmatch(cid):
                raise ValueError
            return Issued(cid, join)
        except (VoiceUnavailable, ValueError, KeyError, TypeError):
            raise AmbiguousIssue("Could not confirm voice session identity") from None

    def resume(self, conversation_id, client):
        # The credential endpoints create a session. They cannot serve as resume endpoints.
        return None

    def _conversation(self, conversation_id):
        if not isinstance(conversation_id, str) or not PROVIDER_ID.fullmatch(conversation_id):
            raise VoiceUnavailable("Unknown voice session")
        body = self._get(f"conversations/{conversation_id}")
        if body.get("conversation_id") != conversation_id:
            raise VoiceUnavailable("Unknown voice session")
        return body

    def close(self, conversation_id):
        # Client endSession requests closure. Poll for independent terminal provider evidence.
        return self._conversation(conversation_id).get("status") in {"done", "failed", "processing"}

    def fetch_transcript(self, conversation_id):
        body = self._conversation(conversation_id)
        if body.get("status") != "done":
            return None
        turns = body.get("transcript")
        if not isinstance(turns, list) or not all(isinstance(t, dict) for t in turns):
            raise VoiceUnavailable("Voice transcript unavailable")
        return {"conversation_id": conversation_id, "status": "done", "transcript": [
            {k: turn[k] for k in ("role", "message", "time_in_call_secs", "interrupted") if k in turn}
            for turn in turns
        ]}

    def playback_prefix(self, conversation_id, turn_key, played_ms):
        # Provider synthesis or final text alone cannot attest to device playback.
        return None

    def check_retention(self, days):
        try:
            return bool(self.bindings) and days > 0 and all(
                _retention(self._configuration(b)["platform_settings"], days)
                for b in self.bindings.values()
            )
        except (VoiceUnavailable, KeyError, TypeError, AttributeError):
            return False


def get_adapter():
    try:
        days = int(os.getenv("AVELIUS_RETENTION_DAYS", "7"))
        if days <= 0:
            raise ValueError
        mode = os.getenv("ADAPTER_MODE")
        if mode == "fixture":
            return FixtureAdapter(retention_days=days)
        if mode == "elevenlabs":
            bindings = TypeAdapter(dict[str, Binding]).validate_python(
                json.loads(os.getenv("ELEVENLABS_BINDINGS", "{}")))
            return ElevenLabsAdapter(os.getenv("ELEVENLABS_API_KEY", ""), bindings, days=days)
    except (ValueError, ValidationError):
        pass
    raise VoiceUnavailable("Voice service requires configuration")
