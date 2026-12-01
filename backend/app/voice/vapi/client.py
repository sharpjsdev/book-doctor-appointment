"""
Async Vapi REST API client.
Platform VAPI_PRIVATE_API_KEY is read strictly from server environment settings.
"""
from typing import Any

import httpx

from app.core.config import settings
from app.voice.base import VoiceProviderClient


class VapiAPIError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Vapi API error {status_code}: {detail}")


class VapiClient(VoiceProviderClient):
    BASE_URL = "https://api.vapi.ai"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or settings.VAPI_PRIVATE_API_KEY

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise VapiAPIError(500, "VAPI_PRIVATE_API_KEY is not configured")
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def create_assistant(self, config: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(f"{self.BASE_URL}/assistant", json=config, headers=self._headers())
            if res.status_code >= 400:
                raise VapiAPIError(res.status_code, res.text)
            return res.json()

    async def update_assistant(self, assistant_id: str, config: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.patch(
                f"{self.BASE_URL}/assistant/{assistant_id}",
                json=config,
                headers=self._headers(),
            )
            if res.status_code >= 400:
                raise VapiAPIError(res.status_code, res.text)
            return res.json()

    async def get_assistant(self, assistant_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(
                f"{self.BASE_URL}/assistant/{assistant_id}",
                headers=self._headers(),
            )
            if res.status_code >= 400:
                raise VapiAPIError(res.status_code, res.text)
            return res.json()
