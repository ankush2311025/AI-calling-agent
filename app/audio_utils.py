"""Audio conversion utilities for Twilio Media Streams (8kHz mu-law) and Edge TTS."""

import audioop
import io
import wave
from typing import Iterator

TWILIO_SAMPLE_RATE = 8000
TWILIO_CHUNK_BYTES = 160  # 20ms of 8kHz 8-bit mu-law audio


def ulaw_to_pcm16(ulaw_bytes: bytes) -> bytes:
    """Convert 8-bit mu-law audio to 16-bit signed linear PCM."""
    return audioop.ulaw2lin(ulaw_bytes, 2)


def pcm16_rms(pcm_bytes: bytes) -> int:
    """Compute RMS energy of 16-bit signed linear PCM audio."""
    if not pcm_bytes:
        return 0
    return audioop.rms(pcm_bytes, 2)


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = TWILIO_SAMPLE_RATE) -> bytes:
    """Wrap raw 16-bit mono PCM bytes in a standard WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def mp3_to_twilio_ulaw_chunks(mp3_bytes: bytes) -> Iterator[bytes]:
    """Decode MP3 bytes to 8kHz mono mu-law and yield 20ms (160-byte) Twilio chunks."""
    import miniaudio

    decoded = miniaudio.decode(
        mp3_bytes,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=TWILIO_SAMPLE_RATE,
    )
    pcm_bytes = bytes(decoded.samples)
    ulaw_bytes = audioop.lin2ulaw(pcm_bytes, 2)
    for idx in range(0, len(ulaw_bytes), TWILIO_CHUNK_BYTES):
        yield ulaw_bytes[idx : idx + TWILIO_CHUNK_BYTES]
