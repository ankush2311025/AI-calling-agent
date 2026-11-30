"""Call log persistence (local JSON file + optional Supabase REST sync)."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.config import settings

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
LOGS_FILE = DATA_DIR / "call_logs.json"


class CallStore:
    """Stores call transcripts locally and optionally mirrors them to Supabase."""

    def __init__(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._calls: dict[str, dict[str, Any]] = {}
        self._load_local()

    def _load_local(self) -> None:
        if not LOGS_FILE.exists():
            return
        try:
            items = json.loads(LOGS_FILE.read_text(encoding="utf-8"))
            for item in items:
                self._calls[item["call_sid"]] = item
        except (json.JSONDecodeError, KeyError):
            self._calls = {}

    def _save_local(self) -> None:
        ordered = sorted(
            self._calls.values(),
            key=lambda c: c.get("started_at", ""),
            reverse=True,
        )
        LOGS_FILE.write_text(json.dumps(ordered, indent=2), encoding="utf-8")

    def start_call(
        self,
        call_sid: str,
        direction: str,
        caller_number: str,
        callee_number: str,
        service_name: str,
    ) -> dict[str, Any]:
        record = {
            "call_sid": call_sid,
            "direction": direction,
            "caller_number": caller_number,
            "callee_number": callee_number,
            "service_name": service_name,
            "status": "in_progress",
            "transcript": [],
            "summary": None,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "ended_at": None,
        }
        self._calls[call_sid] = record
        self._save_local()
        return record

    def append_turn(self, call_sid: str, role: str, text: str) -> dict[str, Any] | None:
        record = self._calls.get(call_sid)
        if not record:
            return None
        entry = {
            "role": role,
            "text": text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        record["transcript"].append(entry)
        self._save_local()
        return entry

    async def finish_call(self, call_sid: str, summary: str) -> dict[str, Any] | None:
        record = self._calls.get(call_sid)
        if not record:
            return None
        record["status"] = "completed"
        record["summary"] = summary
        record["ended_at"] = datetime.now(timezone.utc).isoformat()
        self._save_local()
        await self._sync_supabase(record)
        return record

    def list_calls(self) -> list[dict[str, Any]]:
        return sorted(
            self._calls.values(),
            key=lambda c: c.get("started_at", ""),
            reverse=True,
        )

    def get_call(self, call_sid: str) -> dict[str, Any] | None:
        return self._calls.get(call_sid)

    async def _sync_supabase(self, record: dict[str, Any]) -> None:
        if not (settings.supabase_url and settings.supabase_key):
            return
        url = f"{settings.supabase_url}/rest/v1/call_logs?on_conflict=call_sid"
        headers = {
            "apikey": settings.supabase_key,
            "Authorization": f"Bearer {settings.supabase_key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(url, headers=headers, json=record)
        except httpx.HTTPError:
            pass


call_store = CallStore()
