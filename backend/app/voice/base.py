"""
Abstract Voice Provider interface.
Allows swapping Vapi for Retell/LiveKit later without touching business logic.
"""
from abc import ABC, abstractmethod
from typing import Any


class VoiceProviderClient(ABC):
    @abstractmethod
    async def create_assistant(self, config: dict[str, Any]) -> dict[str, Any]:
        """Create a voice assistant on the provider and return provider payload."""

    @abstractmethod
    async def update_assistant(self, assistant_id: str, config: dict[str, Any]) -> dict[str, Any]:
        """Update an existing assistant on the provider."""

    @abstractmethod
    async def get_assistant(self, assistant_id: str) -> dict[str, Any]:
        """Fetch assistant details from the provider."""
