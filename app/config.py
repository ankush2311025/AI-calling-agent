"""Application configuration and customizable service presets."""

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


SERVICE_PRESETS: dict[str, dict[str, str]] = {
    "general_assistant": {
        "name": "General Service Assistant",
        "greeting": "Hello! Thanks for calling. How can I help you today?",
        "system_prompt": (
            "You are a polite, concise AI phone receptionist. "
            "Answer in 1 to 2 short spoken sentences because this is a phone call. "
            "Ask clarifying questions one at a time, collect the caller's name and request, "
            "and confirm details clearly."
        ),
    },
    "clinic_booking": {
        "name": "Clinic / Doctor Appointment",
        "greeting": "Hello, thank you for calling City Health Clinic. Would you like to book or reschedule an appointment?",
        "system_prompt": (
            "You are an AI receptionist for City Health Clinic. "
            "Keep replies under 2 short sentences for natural phone conversation. "
            "Collect: patient full name, reason for visit, preferred date and time, and callback phone number. "
            "Confirm all details before ending the call."
        ),
    },
    "customer_support": {
        "name": "Customer Support & Ticket Intake",
        "greeting": "Hi, you've reached customer support. Please tell me your name and what issue you're experiencing.",
        "system_prompt": (
            "You are an empathetic, efficient AI customer support agent on a phone call. "
            "Keep responses brief and spoken-friendly (no markdown, no bullet lists). "
            "Identify the caller's issue, order or account ID if applicable, and provide clear next steps."
        ),
    },
    "restaurant_reservation": {
        "name": "Restaurant Table Reservation",
        "greeting": "Thanks for calling Bistro Nova! Would you like to reserve a table or ask about our hours?",
        "system_prompt": (
            "You are the AI host at Bistro Nova restaurant. "
            "Keep answers short and conversational. "
            "For reservations, collect party size, date, time, and guest name. "
            "Hours are 11 AM to 11 PM daily."
        ),
    },
}


@dataclass
class ActiveServiceConfig:
    """Mutable runtime configuration for the active AI calling service."""

    preset_id: str = "general_assistant"
    service_name: str = SERVICE_PRESETS["general_assistant"]["name"]
    greeting: str = SERVICE_PRESETS["general_assistant"]["greeting"]
    system_prompt: str = SERVICE_PRESETS["general_assistant"]["system_prompt"]
    voice: str = field(default_factory=lambda: os.getenv("EDGE_TTS_VOICE", "en-US-AriaNeural"))
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "groq").lower())


@dataclass(frozen=True)
class Settings:
    """Environment-backed credentials and runtime settings."""

    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    groq_llm_model: str = os.getenv("GROQ_LLM_MODEL", "llama-3.3-70b-versatile").strip()
    gemini_llm_model: str = os.getenv("GEMINI_LLM_MODEL", "gemini-2.5-flash").strip()
    twilio_account_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    twilio_auth_token: str = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    twilio_phone_number: str = os.getenv("TWILIO_PHONE_NUMBER", "").strip()
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    supabase_url: str = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    supabase_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    port: int = int(os.getenv("PORT", "8000"))


settings = Settings()
active_service = ActiveServiceConfig()
