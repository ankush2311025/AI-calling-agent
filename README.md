# AI Phone Caller & Live Voice-to-Text Studio

A free-tier-friendly AI phone calling system for **any service** (clinics, salons, restaurants, customer support, lead qualification) with **real-time Voice-to-Text transcription**, **live Text-to-Voice operator takeover**, and **local \$0 browser simulation**.

## Free Student Stack
- **Voice → Text (STT):** Groq Whisper (`whisper-large-v3-turbo`, free tier) or Google Gemini fallback
- **AI Brain (LLM):** Groq (`llama-3.3-70b-versatile`, free tier) or Google Gemini (`gemini-2.5-flash`, free tier)
- **Text → Voice (TTS):** Edge TTS (**\$0**, no API key required)
- **Real Phone Numbers (PSTN):** Twilio Free Trial (inbound & outbound calls via Media Streams)
- **Transcripts Storage:** Local JSON (`data/call_logs.json`) + optional **Supabase** free tier (`supabase_schema.sql`)

---

## Quick Start

### 1. Install dependencies
```powershell
cd D:\ai-phone-caller
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure `.env`
Copy `.env.example` to `.env`:
```powershell
copy .env.example .env
```
Add at least **one free AI key**:
- **Groq (Recommended — fastest STT + LLM):** https://console.groq.com/keys
- **Google Gemini (Free tier):** https://aistudio.google.com/apikey

### 3. Run the server
```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **http://localhost:8000** in your browser.
- You can immediately test your service prompt, **Voice → Text**, and **Edge TTS voice** using the **Local \$0 Simulator** at the bottom right.

---

## Connecting Real Phone Numbers (Twilio Free Trial)

1. Sign up for a free Twilio trial at https://www.twilio.com/try-twilio and claim a trial phone number.
2. Expose your local port `8000` to HTTPS using **Cloudflare Tunnel** (free, no account needed for quick tunnels):
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
3. Copy the `https://....trycloudflare.com` URL into `.env` as `PUBLIC_BASE_URL`, along with `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_PHONE_NUMBER`.
4. Restart `uvicorn`.
5. **For Inbound Calls:** In Twilio Console → Phone Numbers → your number → **A Call Comes In** → Webhook (`POST`) → set URL to:
   `https://<your-tunnel>.trycloudflare.com/twilio/voice`
6. **For Outbound Calls:** Enter any verified/target number in the dashboard (`+91...` or `+1...`) and click **Call Now**.

---

## Optional: Persist Transcripts to Supabase
1. Create a free Supabase project at https://supabase.com.
2. Run the SQL in `supabase_schema.sql` inside the Supabase SQL Editor.
3. Add `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` to `.env`.
