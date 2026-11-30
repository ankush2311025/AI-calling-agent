# AI Phone Caller & Live Voice-to-Text Studio

A free-tier-friendly AI calling platform for **any service** (clinics, customer support, restaurants, lead qualification) with **100% free browser/mobile voice calling (`/call`)**, **real-time Voice-to-Text transcription**, **live Operator Text → Voice takeover**, and optional **Twilio PSTN** + **Supabase** support.

---

## Features
- **Free Mobile & Browser Calling (`/call`):** Works over Wi-Fi/4G with no telecom fees or KYC. Includes browser echo cancellation, noise suppression, a `120 Hz – 3800 Hz` human-voice bandpass filter, adaptive noise floor, and a Mute toggle.
- **Live Voice-to-Text Dashboard (`/`):** Streams caller speech-to-text and AI replies in real time over WebSockets, plus a **Speak on Call** box to type text and speak it live into an active call.
- **Customizable for Any Service:** Built-in presets (*General Assistant*, *Clinic Booking*, *Customer Support*, *Restaurant Reservation*) plus custom greeting, system prompt, and Edge TTS voice selection.
- **Local \$0 Simulator:** Test prompts, mic Voice → Text, and Edge TTS playback right in the dashboard.
- **Call History & AI Summaries:** Automatically summarizes completed calls and saves transcripts to `data/call_logs.json` (and optionally Supabase Postgres).

---

## Free Student Stack
| Layer | Free Service |
| :--- | :--- |
| **Voice → Text (STT)** | Groq Whisper (`whisper-large-v3-turbo`) or Google Gemini |
| **AI Brain (LLM)** | Groq (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`) or Google Gemini (`gemini-2.5-flash`) |
| **Text → Voice (TTS)** | Edge TTS (\$0, no API key required; browser `speechSynthesis` fallback) |
| **Database (Optional)** | Local JSON (`data/call_logs.json`) + Supabase Free Tier (`supabase_schema.sql`) |
| **Phone Numbers (Optional)** | Twilio Media Streams (`/twilio/voice` + `/ws/twilio`) |

---

## Quick Start (Windows PowerShell)

### 1. Create & activate `.venv`
```powershell
cd D:\ai-phone-caller
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.)*

### 2. Configure `.env`
```powershell
copy .env.example .env
```
Open `.env` and add at least one free AI key:
```env
GROQ_API_KEY=gsk_your_key_here
LLM_PROVIDER=groq
GROQ_LLM_MODEL=openai/gpt-oss-20b
EDGE_TTS_VOICE=en-US-AriaNeural
```
- Get a free Groq key: https://console.groq.com/keys
- Or a free Gemini key: https://aistudio.google.com/apikey (set `LLM_PROVIDER=gemini` and `GEMINI_LLM_MODEL=gemini-2.5-flash`)

### 3. Run the server
```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **http://localhost:8000** for the dashboard, and **http://localhost:8000/call** to start a voice call.

---

## Share `/call` on Your Mobile Phone (\$0)
In a second PowerShell window, expose port `8000` over HTTPS using Cloudflare Tunnel:
```powershell
& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://localhost:8000
```
Open the printed `https://....trycloudflare.com/call` link on your phone, tap **Call AI**, allow microphone access, and speak.

---

## Optional: Supabase & Twilio
- **Supabase:** Run `supabase_schema.sql` in your Supabase SQL Editor, then add `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (from *Project Settings → Data API / API Keys*) to `.env`.
- **Twilio (PSTN):** Add `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, and `PUBLIC_BASE_URL` (your Cloudflare Tunnel URL) to `.env`, and point your Twilio number's *A call comes in* webhook (`POST`) to `https://<your-tunnel>.trycloudflare.com/twilio/voice`.