"""Free-tier AI services: STT (Groq Whisper / Gemini), LLM (Groq / Gemini), and TTS (Edge TTS)."""

import base64
import io
from typing import Any

import httpx

from app.config import active_service, settings

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL_TMPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


async def transcribe_audio_wav(wav_bytes: bytes) -> str:
    """Convert caller WAV audio into text using Groq Whisper (or Gemini fallback)."""
    if settings.groq_api_key:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                GROQ_STT_URL,
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                files={"file": ("caller.wav", wav_bytes, "audio/wav")},
                data={"model": "whisper-large-v3-turbo", "response_format": "json"},
            )
            resp.raise_for_status()
            return resp.json().get("text", "").strip()

    if settings.gemini_api_key:
        b64_audio = base64.b64encode(wav_bytes).decode("ascii")
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": "Transcribe the spoken words exactly. Output only the transcript text."},
                        {"inline_data": {"mime_type": "audio/wav", "data": b64_audio}},
                    ]
                }
            ]
        }
        url = GEMINI_URL_TMPL.format(model=settings.gemini_llm_model)
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, params={"key": settings.gemini_api_key}, json=payload)
            resp.raise_for_status()
            return _extract_gemini_text(resp.json())

    return ""


async def generate_ai_reply(history: list[dict[str, str]], system_prompt: str) -> str:
    """Generate a concise spoken-friendly AI reply using Groq or Gemini."""
    provider = active_service.llm_provider
    if provider == "gemini" and settings.gemini_api_key:
        return await _call_gemini_chat(history, system_prompt)
    if settings.groq_api_key:
        return await _call_groq_chat(history, system_prompt)
    if settings.gemini_api_key:
        return await _call_gemini_chat(history, system_prompt)
    return "Please configure a free Groq or Gemini API key in your .env file so I can respond."


async def summarize_call(transcript: list[dict[str, Any]]) -> str:
    """Summarize a completed call transcript into key details and next actions."""
    if not transcript:
        return "No speech recorded during this call."
    lines = [f"{item['role'].upper()}: {item['text']}" for item in transcript]
    prompt = (
        "Summarize this phone call in 3 concise bullet points: "
        "(1) Caller intent, (2) Key details collected (name, time, contact, issue), "
        "(3) Outcome / follow-up needed.\n\n" + "\n".join(lines)
    )
    return await generate_ai_reply(
        [{"role": "user", "content": prompt}],
        "You are a precise call summarization assistant.",
    )


async def synthesize_speech_mp3(text: str, voice: str | None = None) -> bytes:
    """Synthesize natural speech as MP3 bytes using 100% free Edge TTS."""
    import edge_tts

    chosen_voice = voice or active_service.voice or "en-US-AriaNeural"
    communicate = edge_tts.Communicate(text=text, voice=chosen_voice)
    buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return buf.getvalue()


async def _call_groq_chat(history: list[dict[str, str]], system_prompt: str) -> str:
    messages = [{"role": "system", "content": system_prompt}, *history]
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            GROQ_CHAT_URL,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json={
                "model": settings.groq_llm_model,
                "messages": messages,
                "temperature": 0.5,
                "max_tokens": 180,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()


async def _call_gemini_chat(history: list[dict[str, str]], system_prompt: str) -> str:
    contents = []
    for msg in history:
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 180},
    }
    url = GEMINI_URL_TMPL.format(model=settings.gemini_llm_model)
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(url, params={"key": settings.gemini_api_key}, json=payload)
        resp.raise_for_status()
        return _extract_gemini_text(resp.json())


def _extract_gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()
