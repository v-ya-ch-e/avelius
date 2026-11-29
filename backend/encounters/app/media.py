"""Authenticated Avelius WebSocket and its single process-owned private upstream."""
import asyncio
import logging
import os
import time
from contextlib import AsyncExitStack, suppress
from uuid import UUID

from avelius_contracts.access import SafeError
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.exc import SQLAlchemyError

from . import attempts_v2, realtime
from .media_protocol import ADMISSION_TIMEOUT, IDLE_TIMEOUT, PROTOCOL, SEND_TIMEOUT, MediaFault, parse_frame
from .media_stream import Stream
from .live import LivePeer
from .live_stream import LiveStream
from .practice_wrapup import PracticeWrapUp, QUIET_SECONDS

log = logging.getLogger(__name__)
router = APIRouter()
_calls = {}
RECONNECT_SECONDS = 10


def can_resume(attempt_id):
    call = _calls.get(attempt_id)
    return bool(call and call.detached_until and call.detached_until > time.monotonic() and not call.closed)


def resume_pending(attempt_id):
    call = _calls.get(attempt_id)
    return bool(call and not call.closed and call.detached_until is None and call.deadline > time.monotonic())


async def receive(socket, deadline, *, admitting=False):
    try:
        async with asyncio.timeout(deadline):
            message = await socket.receive()
    except (OSError, TimeoutError):
        if admitting:
            raise
        raise WebSocketDisconnect() from None
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect()
    return parse_frame(message.get("text"), admitting=admitting)


async def send(socket, frame):
    async with asyncio.timeout(SEND_TIMEOUT):
        await socket.send_json(frame)


class Call:
    def __init__(self, binding, peer, provider_id, stack):
        self.id = binding.attempt_id
        self.epoch = binding.epoch
        self.peer = peer
        self.provider_id = provider_id
        self.stack = stack
        self.socket = None
        self.socket_failed = False
        self.closed = False
        self.detached_until = None
        self.deadline = time.monotonic() + realtime.duration_budget()
        self.lock = asyncio.Lock()
        stream_type = LiveStream if isinstance(peer, LivePeer) else Stream
        self.stream = stream_type(self.id, peer, self.emit, self.observe)
        self.evidence = asyncio.Queue(maxsize=128)
        self.writing_evidence = False
        self.tasks = []
        self.supervisor = None
        self.close_task = None
        self.wrapup = None

    def observe(self, event_key, item_key, version, turn, evidence):
        try:
            self.evidence.put_nowait((self.epoch, event_key, item_key, version, turn, evidence))
        except asyncio.QueueFull:
            raise MediaFault("Call storage unavailable") from None

    async def emit(self, frame):
        if self.socket is None or self.socket_failed:
            return False
        try:
            await send(self.socket, frame)
        except (OSError, TimeoutError, WebSocketDisconnect):
            # The media handler detaches this device. Keep reading the private peer.
            self.socket_failed = True
            return False
        return True

    async def persist(self):
        from .stream_evidence import record
        while True:
            epoch, event, item, revision, turn, evidence = await self.evidence.get()
            self.writing_evidence = True
            try:
                await asyncio.to_thread(record, self.id, self.provider_id, epoch, event, item, revision, turn, evidence)
            finally:
                self.writing_evidence = False
                self.evidence.task_done()

    async def upstream(self):
        while True:
            event = await self.peer.receive()
            async with self.lock:
                await self.stream.provider(event)

    async def watch(self):
        while True:
            await asyncio.sleep(0.5)
            epoch = self.epoch
            async with self.lock:
                await self.stream.check_cutoffs()
            if time.monotonic() >= self.deadline:
                raise MediaFault("Call limit reached")
            if self.detached_until and time.monotonic() >= self.detached_until:
                raise MediaFault("Reconnect expired")
            if not await asyncio.to_thread(attempts_v2.is_open, self.id, self.provider_id):
                return "ended"
            if isinstance(self.stream, LiveStream) and self.stream.track_learner_speech:
                try:
                    if await self.finish_practice(epoch):
                        return "objectives_completed"
                except SQLAlchemyError:
                    # The optional progress feature must not drop an otherwise healthy call.
                    log.warning("Practice wrap-up storage unavailable")

    async def finish_practice(self, epoch):
        if self.wrapup is None and (self.socket is None or not self.can_offer_farewell()
                                    or self.peer.farewell_event
                                    or not await asyncio.to_thread(attempts_v2.objectives_ready, self.id, epoch)):
            return False
        async with self.lock:
            if self.socket is None or self.socket_failed or self.epoch != epoch or not self.stream.track_learner_speech:
                return False
            if not self.evidence_settled():
                return False
            now = time.monotonic()
            if self.wrapup is None:
                if self.can_offer_farewell() and self.peer.offer_farewell(f"farewell-{self.id}"):
                    self.wrapup = PracticeWrapUp(now, self.stream.output_end)
                return False
            candidate = self.wrapup.confirmed(self.stream, now)
            if candidate is None:
                return False
            return await asyncio.to_thread(attempts_v2.finish_objectives, self.id, epoch, *candidate)

    def can_offer_farewell(self):
        output = self.stream.output
        return (self.evidence_settled() and (output is None or output.played or output.stopped)
                and time.monotonic() - self.stream.last_learner_speech >= QUIET_SECONDS)

    def evidence_settled(self):
        return (not self.stream.learner_evidence_pending
                and self.evidence.empty() and not self.writing_evidence)

    def start(self):
        self.tasks = [asyncio.create_task(fn()) for fn in (self.upstream, self.watch, self.persist)]
        self.supervisor = asyncio.create_task(self.supervise())

    async def supervise(self):
        try:
            done, _ = await asyncio.wait(self.tasks, return_when=asyncio.FIRST_COMPLETED)
            ended = self.tasks[1] in done and not self.tasks[1].cancelled() and self.tasks[1].exception() is None
            if not ended:
                for task, stage in zip(self.tasks, ("upstream", "watchdog", "evidence")):
                    if task in done and not task.cancelled() and (error := task.exception()):
                        # MediaFault contains only our static descriptions. Other exceptions can contain payloads.
                        log.warning("Media stopped in %s: %s", stage,
                                    str(error) if isinstance(error, MediaFault) else type(error).__name__)
            await self.close(self.tasks[1].result() if ended else "interrupted")
        finally:
            # A failed writer or upstream reader can contain sensitive exception data.
            await asyncio.gather(*self.tasks, return_exceptions=True)

    async def close(self, reason):
        if self.close_task is None:
            self.closed = True
            self.close_task = asyncio.create_task(self._close(reason))
        await asyncio.shield(self.close_task)

    async def _close(self, reason):
        self.tasks[0].cancel()
        self.tasks[1].cancel()
        if reason == "interrupted":
            try:
                async with asyncio.timeout(SEND_TIMEOUT):
                    outcome = await asyncio.to_thread(attempts_v2.mark_interrupted, self.id, self.provider_id)
                if outcome == "ended_by_student":
                    reason = "ended"
                elif outcome == "objectives_completed":
                    reason = "objectives_completed"
            except (SQLAlchemyError, TimeoutError):
                log.warning("Could not persist call outcome before closing the media relay")
        # Hand off the sideband reader before finalization drains it for the terminal event.
        await asyncio.gather(*self.tasks[:2], return_exceptions=True)
        async with self.lock:
            # No final receipt after shutdown can establish delivery.
            with suppress(Exception):
                await self.emit({"type": "state", "state": reason})
                if self.socket:
                    await self.socket.close(code=1011 if reason == "interrupted" else 1000)
            self.socket = None
            if isinstance(self.stream, LiveStream):
                with suppress(Exception):
                    await self.stream.settle()
        try:
            async with asyncio.timeout(3):
                await self.evidence.join()
        except TimeoutError:
            pass
        finally:
            self.tasks[2].cancel()
        confirmed = False
        try:
            async with asyncio.timeout(4):
                await self.stack.aclose()
            confirmed = self.provider_id.startswith("fixture-") and os.getenv("AVELIUS_VOICE_MODE") == "fixture"
        except (MediaFault, OSError, TimeoutError):
            log.warning("Could not complete provider connection teardown")
        finally:
            # Local transport teardown may time out after a verified remote terminal event.
            if isinstance(self.peer, LivePeer):
                confirmed = self.peer.confirmed
            try:
                await asyncio.to_thread(attempts_v2.mark_closed, self.id, self.epoch, confirmed,
                                        provider_id=self.provider_id)
            except SQLAlchemyError:
                log.warning("Could not persist provider closure")
            finally:
                _calls.pop(self.id, None)

    async def attach(self, socket, binding):
        async with self.lock:
            if self.closed or self.socket is not None:
                raise MediaFault("Call unavailable")
            self.socket = socket
            self.socket_failed = False
            self.epoch = binding.epoch
            self.detached_until = None
            self.stream.sequence = 0
            self.stream.detached = False
            if isinstance(self.stream, LiveStream):
                self.stream.track_learner_speech = binding.live_progress
            await self.emit({"type": "ready", "epoch": self.epoch})

    async def detach(self, socket):
        needs_close = False
        try:
            async with self.lock:
                if self.closed or self.socket is not socket:
                    return
                needs_close = True
                self.socket = None
                self.stream.detached = True
                self.wrapup = None
                await self.stream.stop_pending(detach=True)
                # Drain the old epoch's observation queue before issuing another ticket.
                async with asyncio.timeout(3):
                    await self.evidence.join()
                await asyncio.to_thread(attempts_v2.mark_detached, self.id, self.epoch)
                if not self.closed:
                    self.detached_until = time.monotonic() + RECONNECT_SECONDS
                needs_close = False
        finally:
            if needs_close:
                await self.close("interrupted")


async def new_call(binding):
    stack = AsyncExitStack()
    try:
        peer, model = await stack.enter_async_context(realtime.open_peer(binding))
        if isinstance(peer, LivePeer):
            provider_id = await peer.configure(binding.actor_card, binding.playback_history,
                                               getattr(binding, "attempt_mode", None) == "replay")
        else:
            provider_id = await realtime.configure(peer, binding.actor_card, model, binding.playback_history)
        await asyncio.to_thread(attempts_v2.mark_open, binding.attempt_id, binding.epoch, provider_id)
        call = Call(binding, peer, provider_id, stack)
        _calls[binding.attempt_id] = call
        return call
    except BaseException:
        await stack.aclose()
        raise


@router.websocket("/v2/attempts/{attempt_id}/media")
async def media(socket: WebSocket, attempt_id: UUID):
    origins = {s.strip() for s in os.getenv("AVELIUS_MEDIA_ORIGINS", "").split(",") if s.strip()}
    origin = socket.headers.get("origin")
    local_fixture = os.getenv("LOCAL_HTTP") == "1" and os.getenv("AVELIUS_VOICE_MODE") == "fixture"
    if ((socket.url.scheme != "wss" and not local_fixture) or socket.scope.get("query_string") or PROTOCOL not in socket.scope.get("subprotocols", [])
            or (origin is not None and origin not in origins)):
        await socket.close(code=1008)
        return
    await socket.accept(subprotocol=PROTOCOL)
    binding = call = None
    close_code = 1008
    try:
        admit = await receive(socket, ADMISSION_TIMEOUT, admitting=True)
        binding = await asyncio.to_thread(attempts_v2.redeem, attempt_id, admit.ticket, can_resume)
        if binding.reconnect:
            call = _calls.get(attempt_id)
            if not call or not can_resume(attempt_id):
                raise MediaFault("Reconnect unavailable")
        else:
            call = await new_call(binding)
        await call.attach(socket, binding)
        if not binding.reconnect:
            call.start()
        while not call.closed:
            if call.socket_failed:
                raise WebSocketDisconnect()
            frame = await receive(socket, IDLE_TIMEOUT)
            async with call.lock:
                if call.closed or call.epoch != binding.epoch:
                    break
                if call.socket_failed:
                    raise WebSocketDisconnect()
                await call.stream.client(frame)
    except WebSocketDisconnect:
        if call and call.supervisor:
            try:
                await asyncio.shield(call.detach(socket))
                close_code = 1001
                return
            except (TimeoutError, MediaFault, OSError, SQLAlchemyError):
                pass
    except (SafeError, MediaFault, TimeoutError, OSError, ValueError, RuntimeError) as error:
        if call and not call.closed:
            log.warning("Media client stopped: %s", str(error) if isinstance(error, MediaFault) else type(error).__name__)
    finally:
        if call and not call.closed and call.socket is socket:
            if call.supervisor:
                await call.close("interrupted")
            else:
                _calls.pop(attempt_id, None)
                await call.stack.aclose()
                await asyncio.to_thread(attempts_v2.mark_lost, attempt_id, binding.epoch)
        elif binding and not call:
            await asyncio.to_thread(attempts_v2.mark_lost, attempt_id, binding.epoch)
        with suppress(RuntimeError, WebSocketDisconnect, OSError, TimeoutError):
            async with asyncio.timeout(SEND_TIMEOUT):
                await socket.close(code=close_code)


async def drain():
    """Lifespan shutdown cancels imported sessions and leaves one persisted outcome each."""
    await asyncio.gather(*(call.close("interrupted") for call in list(_calls.values()) if call.supervisor))
