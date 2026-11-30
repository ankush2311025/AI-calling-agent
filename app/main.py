"""FastAPI server for Real Phone Number AI Calling & Live Voice-to-Text Transcription."""

import asyncio
import base64
import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.ai_services import (
    generate_ai_reply,
    summarize_call,
    synthesize_speech_mp3,
    transcribe_audio_wav,
)
from app.audio_utils import (
    mp3_to_twilio_ulaw_chunks,
    pcm16_rms,
    pcm16_to_wav,
    ulaw_to_pcm16,
)
from app.config import SERVICE_PRESETS, active_service, settings
from app.db import call_store

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="AI Phone Caller & Voice-to-Text Studio")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# VAD tuning for 8kHz 20ms Twilio frames
SPEECH_RMS_THRESHOLD = 480
SILENCE_FRAMES_TO_END = 30  # ~600ms of silence ends an utterance
MIN_SPEECH_FRAMES = 10      # ~200ms minimum speech to avoid noise spikes


class DashboardHub:
    """Manages connected browser dashboard WebSockets for live transcripts."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, event: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        payload = json.dumps(event)
        for ws in self._clients:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)


hub = DashboardHub()


class ActiveTwilioSession:
    """Holds live Twilio WebSocket state so operators can inject text-to-speech."""

    def __init__(self, ws: WebSocket, stream_sid: str, call_sid: str) -> None:
        self.ws = ws
        self.stream_sid = stream_sid
        self.call_sid = call_sid
        self.history: list[dict[str, str]] = []
        self.tts_task: asyncio.Task[None] | None = None

    async def stop_speaking(self) -> None:
        if self.tts_task and not self.tts_task.done():
            self.tts_task.cancel()
            try:
                await self.tts_task
            except asyncio.CancelledError:
                pass
        await self.ws.send_text(json.dumps({"event": "clear", "streamSid": self.stream_sid}))

    async def speak_text(self, text: str, role: str = "ai") -> None:
        await self.stop_speaking()
        call_store.append_turn(self.call_sid, role, text)
        await hub.broadcast(
            {"type": "transcript", "call_sid": self.call_sid, "role": role, "text": text}
        )

        async def _stream() -> None:
            mp3_bytes = await synthesize_speech_mp3(text, active_service.voice)
            for chunk in mp3_to_twilio_ulaw_chunks(mp3_bytes):
                msg = {
                    "event": "media",
                    "streamSid": self.stream_sid,
                    "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                }
                await self.ws.send_text(json.dumps(msg))
                await asyncio.sleep(0.018)

        self.tts_task = asyncio.create_task(_stream())


class ActiveWebCallSession:
    """Holds live browser WebCall WebSocket state for hands-free mobile/web calls."""

    def __init__(self, ws: WebSocket, call_sid: str) -> None:
        self.ws = ws
        self.call_sid = call_sid
        self.history: list[dict[str, str]] = []

    async def speak_text(self, text: str, role: str = "ai") -> None:
        call_store.append_turn(self.call_sid, role, text)
        await hub.broadcast(
            {"type": "transcript", "call_sid": self.call_sid, "role": role, "text": text}
        )
        audio_b64: str | None = None
        try:
            mp3_bytes = await synthesize_speech_mp3(text, active_service.voice)
            audio_b64 = base64.b64encode(mp3_bytes).decode("ascii")
        except Exception:
            audio_b64 = None
        await self.ws.send_text(
            json.dumps({"type": "ai_reply", "role": role, "text": text, "audio_base64": audio_b64})
        )


active_sessions: dict[str, ActiveTwilioSession | ActiveWebCallSession] = {}


class OutboundCallRequest(BaseModel):
    to_number: str


class ServiceConfigUpdate(BaseModel):
    preset_id: str | None = None
    service_name: str
    greeting: str
    system_prompt: str
    voice: str
    llm_provider: str


class SpeakTextRequest(BaseModel):
    text: str


class SimulateTurnRequest(BaseModel):
    history: list[dict[str, str]] = []
    text: str


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/call", response_class=HTMLResponse)
async def mobile_call_page() -> HTMLResponse:
    html_path = STATIC_DIR / "call.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/status")
async def get_status() -> dict[str, Any]:
    return {
        "groq_configured": bool(settings.groq_api_key),
        "gemini_configured": bool(settings.gemini_api_key),
        "twilio_configured": bool(
            settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number
        ),
        "supabase_configured": bool(settings.supabase_url and settings.supabase_key),
        "public_base_url": settings.public_base_url,
        "twilio_phone_number": settings.twilio_phone_number,
        "active_calls": list(active_sessions.keys()),
    }


@app.get("/api/service-config")
async def get_service_config() -> dict[str, Any]:
    return {
        "active": {
            "preset_id": active_service.preset_id,
            "service_name": active_service.service_name,
            "greeting": active_service.greeting,
            "system_prompt": active_service.system_prompt,
            "voice": active_service.voice,
            "llm_provider": active_service.llm_provider,
        },
        "presets": SERVICE_PRESETS,
    }


@app.post("/api/service-config")
async def update_service_config(body: ServiceConfigUpdate) -> dict[str, Any]:
    active_service.preset_id = body.preset_id or "custom"
    active_service.service_name = body.service_name.strip()
    active_service.greeting = body.greeting.strip()
    active_service.system_prompt = body.system_prompt.strip()
    active_service.voice = body.voice.strip()
    active_service.llm_provider = body.llm_provider.strip().lower()
    return {"ok": True}


@app.post("/api/call/outbound")
async def start_outbound_call(body: OutboundCallRequest, request: Request) -> dict[str, Any]:
    if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number):
        raise HTTPException(
            status_code=400,
            detail="Twilio credentials are missing. Add TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_PHONE_NUMBER in .env.",
        )
    base_url = settings.public_base_url or str(request.base_url).rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(
            status_code=400,
            detail="PUBLIC_BASE_URL must be a public https:// URL (e.g., from cloudflared tunnel).",
        )
    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Calls.json"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            url,
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            data={
                "To": body.to_number.strip(),
                "From": settings.twilio_phone_number,
                "Url": f"{base_url}/twilio/voice?direction=outbound&to={body.to_number.strip()}",
            },
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        call_data = resp.json()
    return {"ok": True, "call_sid": call_data.get("sid"), "to": body.to_number.strip()}


@app.post("/api/calls/{call_sid}/speak")
async def operator_speak(call_sid: str, body: SpeakTextRequest) -> dict[str, Any]:
    session = active_sessions.get(call_sid)
    if not session:
        raise HTTPException(status_code=404, detail="Call is no longer active.")
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    session.history.append({"role": "assistant", "content": text})
    await session.speak_text(text, role="operator")
    return {"ok": True}


@app.get("/api/calls")
async def list_calls() -> dict[str, Any]:
    return {"calls": call_store.list_calls()}


@app.get("/api/calls/{call_sid}")
async def get_call(call_sid: str) -> dict[str, Any]:
    record = call_store.get_call(call_sid)
    if not record:
        raise HTTPException(status_code=404, detail="Call not found.")
    return record


@app.post("/api/simulate/turn")
async def simulate_turn(body: SimulateTurnRequest) -> dict[str, Any]:
    """Local $0 simulator endpoint to test the AI prompt and Edge TTS without Twilio."""
    history = [*body.history, {"role": "user", "content": body.text}]
    reply = await generate_ai_reply(history, active_service.system_prompt)
    mp3_bytes = await synthesize_speech_mp3(reply, active_service.voice)
    return {
        "reply": reply,
        "audio_base64": base64.b64encode(mp3_bytes).decode("ascii"),
    }


@app.post("/twilio/voice")
async def twilio_voice_webhook(request: Request) -> Response:
    """Twilio webhook returning TwiML to open a bidirectional Media Stream."""
    raw_body = (await request.body()).decode("utf-8", errors="ignore")
    form = parse_qs(raw_body)
    direction = request.query_params.get("direction", "inbound")
    caller = (form.get("From") or ["Unknown"])[0]
    callee = (form.get("To") or [settings.twilio_phone_number or "Unknown"])[0]

    base_url = settings.public_base_url or str(request.base_url).rstrip("/")
    ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://") + "/ws/twilio"

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}">
            <Parameter name="direction" value="{direction}" />
            <Parameter name="caller" value="{caller}" />
            <Parameter name="callee" value="{callee}" />
        </Stream>
    </Connect>
</Response>"""
    return Response(content=twiml, media_type="application/xml")


@app.websocket("/ws/dashboard")
async def dashboard_ws(ws: WebSocket) -> None:
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)


@app.websocket("/ws/webcall")
async def webcall_ws(ws: WebSocket) -> None:
    """Real-time browser/mobile microphone call endpoint ($0, no Twilio needed)."""
    await ws.accept()
    call_sid = f"WEBCALL-{uuid.uuid4().hex[:10].upper()}"
    record = call_store.start_call(
        call_sid=call_sid,
        direction="webcall",
        caller_number="Browser/Mobile Mic",
        callee_number=active_service.service_name,
        service_name=active_service.service_name,
    )
    session = ActiveWebCallSession(ws, call_sid)
    active_sessions[call_sid] = session
    await hub.broadcast({"type": "call_started", "call": record})

    session.history.append({"role": "assistant", "content": active_service.greeting})
    await session.speak_text(active_service.greeting, role="ai")

    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            wav_bytes = message.get("bytes")
            if not wav_bytes:
                continue
            transcript = await transcribe_audio_wav(wav_bytes)
            if not transcript:
                await ws.send_text(json.dumps({"type": "no_speech"}))
                continue
            call_store.append_turn(call_sid, "caller", transcript)
            await hub.broadcast(
                {"type": "transcript", "call_sid": call_sid, "role": "caller", "text": transcript}
            )
            await ws.send_text(json.dumps({"type": "caller_transcript", "text": transcript}))
            session.history.append({"role": "user", "content": transcript})
            reply = await generate_ai_reply(session.history, active_service.system_prompt)
            session.history.append({"role": "assistant", "content": reply})
            await session.speak_text(reply, role="ai")
    except WebSocketDisconnect:
        pass
    finally:
        active_sessions.pop(call_sid, None)
        rec = call_store.get_call(call_sid)
        summary = await summarize_call(rec["transcript"] if rec else [])
        finished = await call_store.finish_call(call_sid, summary)
        await hub.broadcast(
            {"type": "call_ended", "call_sid": call_sid, "summary": summary, "call": finished}
        )


@app.websocket("/ws/twilio")
async def twilio_media_ws(ws: WebSocket) -> None:
    await ws.accept()
    session: ActiveTwilioSession | None = None
    pcm_buffer = bytearray()
    in_speech = False
    speech_frames = 0
    silence_frames = 0
    processing_lock = asyncio.Lock()

    async def process_utterance(raw_pcm: bytes) -> None:
        if not session or not raw_pcm:
            return
        async with processing_lock:
            wav_bytes = pcm16_to_wav(raw_pcm)
            transcript = await transcribe_audio_wav(wav_bytes)
            if not transcript:
                return
            call_store.append_turn(session.call_sid, "caller", transcript)
            await hub.broadcast(
                {
                    "type": "transcript",
                    "call_sid": session.call_sid,
                    "role": "caller",
                    "text": transcript,
                }
            )
            session.history.append({"role": "user", "content": transcript})
            reply = await generate_ai_reply(session.history, active_service.system_prompt)
            session.history.append({"role": "assistant", "content": reply})
            await session.speak_text(reply, role="ai")

    try:
        while True:
            raw = await ws.receive_text()
            event = json.loads(raw)
            kind = event.get("event")

            if kind == "start":
                start_info = event.get("start", {})
                stream_sid = start_info.get("streamSid", str(uuid.uuid4()))
                call_sid = start_info.get("callSid", stream_sid)
                params = start_info.get("customParameters", {})
                record = call_store.start_call(
                    call_sid=call_sid,
                    direction=params.get("direction", "inbound"),
                    caller_number=params.get("caller", "Unknown"),
                    callee_number=params.get("callee", settings.twilio_phone_number or "Unknown"),
                    service_name=active_service.service_name,
                )
                session = ActiveTwilioSession(ws, stream_sid, call_sid)
                active_sessions[call_sid] = session
                await hub.broadcast({"type": "call_started", "call": record})
                session.history.append({"role": "assistant", "content": active_service.greeting})
                await session.speak_text(active_service.greeting, role="ai")

            elif kind == "media" and session:
                ulaw_chunk = base64.b64decode(event["media"]["payload"])
                pcm_chunk = ulaw_to_pcm16(ulaw_chunk)
                rms = pcm16_rms(pcm_chunk)

                if rms >= SPEECH_RMS_THRESHOLD:
                    if not in_speech:
                        in_speech = True
                        speech_frames = 0
                        silence_frames = 0
                        pcm_buffer.clear()
                        await session.stop_speaking()
                    speech_frames += 1
                    silence_frames = 0
                    pcm_buffer.extend(pcm_chunk)
                elif in_speech:
                    pcm_buffer.extend(pcm_chunk)
                    silence_frames += 1
                    if silence_frames >= SILENCE_FRAMES_TO_END:
                        in_speech = False
                        if speech_frames >= MIN_SPEECH_FRAMES:
                            captured = bytes(pcm_buffer)
                            asyncio.create_task(process_utterance(captured))
                        pcm_buffer.clear()
                        speech_frames = 0
                        silence_frames = 0

            elif kind == "stop":
                break

    except WebSocketDisconnect:
        pass
    finally:
        if session:
            active_sessions.pop(session.call_sid, None)
            await session.stop_speaking()
            record = call_store.get_call(session.call_sid)
            summary = await summarize_call(record["transcript"] if record else [])
            finished = await call_store.finish_call(session.call_sid, summary)
            await hub.broadcast(
                {
                    "type": "call_ended",
                    "call_sid": session.call_sid,
                    "summary": summary,
                    "call": finished,
                }
            )
