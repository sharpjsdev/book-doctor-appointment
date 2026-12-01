"""
Vapi Assistant Factory — builds tenant-specific assistant payloads and syncs with Vapi.
Handles automatic assistant recreation if remote Vapi assistant was deleted (404),
multi-provider voices (Azure Indian Neural + ElevenLabs), and dynamic gender/language matching.
"""
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.agent import Agent, AgentStatus, AgentVersion
from app.models.business import BusinessProfile
from app.models.staff import Service, Staff
from app.models.tenant import Tenant
from app.voice.prompts.clinic_hi import build_clinic_first_message, build_clinic_prompt
from app.voice.vapi.client import VapiAPIError, VapiClient
from app.voice.vapi.tool_registry import get_vapi_tool_definitions

logger = logging.getLogger(__name__)

# Known voice IDs (Azure Indian Neural + ElevenLabs) -> gender mapping
KNOWN_VOICE_GENDERS: dict[str, str] = {
    # Azure Indian Male voices
    "hi-IN-AaravNeural": "male",
    "hi-IN-ArjunNeural": "male",
    "hi-IN-MadhurNeural": "male",
    "hi-IN-KunalNeural": "male",
    "hi-IN-RehaanNeural": "male",
    "en-IN-PrabhatNeural": "male",
    # Azure Indian Female voices
    "hi-IN-AnanyaNeural": "female",
    "hi-IN-KavyaNeural": "female",
    "hi-IN-SwaraNeural": "female",
    "en-IN-NeerjaNeural": "female",
    # ElevenLabs Male voices
    "pNInz6obpgDQGcFmaJgB": "male",   # Adam
    "ErXwobaYiN019PkySvjV": "male",   # Antoni
    "TxGEqnHWrfWFTfGW9XjX": "male",   # Josh
    "yoZ06aMxZJJ28mfd3POQ": "male",   # Sam
    "VR6AewLTigWG4xSOukaG": "male",   # Arnold
    "IKne3meq5aSn9XLyUdCD": "male",   # Charlie
    "onwK4e9ZLuTAKqWW03F9": "male",   # Daniel
    "bIHbv24MWmeRgasZH58o": "male",   # Will
    "nPczCjzI2devNBz1zQrb": "male",   # Brian
    # ElevenLabs Female voices
    "21m00Tcm4TlvDq8ikWAM": "female", # Rachel
    "XrExE9yKIg1WjnnlVkGX": "female", # Matilda
    "EXAVITQu4vr4xnSDxMaL": "female", # Bella / Sarah
    "MF3mGyEYCl7XYWbV9V6O": "female", # Elli
    "AZnzlk1XvdvUeBnXmlld": "female", # Domi
    "ThT5KcBeYPX3keUQqHPh": "female", # Dorothy
    "XB0fDUnXU5powFXDhCwa": "female", # Charlotte
    "cgSgspJ2msm6clMCkdW9": "female", # Jessica
}


def resolve_voice_gender(voice_id: str, configured_gender: str | None = None) -> str:
    """Resolve effective voice gender ('male', 'female', or 'neutral') from explicit config or known voiceId."""
    if configured_gender and configured_gender.lower() in ("male", "female", "neutral"):
        return configured_gender.lower()
    if voice_id in KNOWN_VOICE_GENDERS:
        return KNOWN_VOICE_GENDERS[voice_id]
    return "neutral"


def build_voice_payload(voice_provider: str, voice_id: str) -> dict[str, Any]:
    """Build provider-appropriate Vapi voice block (Azure Neural vs ElevenLabs)."""
    prov = (voice_provider or "azure").strip().lower()
    if prov == "azure":
        return {
            "provider": "azure",
            "voiceId": voice_id,
        }
    if prov == "11labs":
        return {
            "provider": "11labs",
            "voiceId": voice_id,
            "model": settings.VAPI_VOICE_MODEL,
        }
    return {
        "provider": prov,
        "voiceId": voice_id,
    }


class AssistantFactory:
    """Builds and publishes Vapi assistant configurations per tenant."""

    def __init__(self, db: AsyncSession, vapi_client: VapiClient | None = None):
        self.db = db
        self.vapi = vapi_client or VapiClient()

    async def build_assistant_config(
        self,
        tenant: Tenant,
        agent: Agent,
        overrides: dict[str, Any] | None = None,
        voice_id: str | None = None,
        voice_gender: str | None = None,
        voice_provider: str | None = None,
    ) -> dict[str, Any]:
        prof_res = await self.db.execute(
            select(BusinessProfile).where(BusinessProfile.tenant_id == tenant.id)
        )
        profile = prof_res.scalar_one_or_none()
        business_name = profile.display_name if profile else tenant.name
        business_city = profile.city if profile and profile.city else ""
        business_address = profile.address if profile and profile.address else ""

        staff_res = await self.db.execute(
            select(Staff).where(Staff.tenant_id == tenant.id, Staff.is_active == True)
        )
        active_staff = list(staff_res.scalars().all())
        doctors_snapshot = [
            {"name": s.name, "specialization": s.specialization or ""}
            for s in active_staff
        ]

        svc_res = await self.db.execute(
            select(Service).where(Service.tenant_id == tenant.id, Service.is_active == True)
        )
        active_services = list(svc_res.scalars().all())
        services_snapshot = [
            {"name": sv.name, "price": float(sv.price) if sv.price is not None else None}
            for sv in active_services
        ]

        # Build dynamic Deepgram STT keyterm biasing per clinic (clinic + doctor tokens)
        keyterms: list[str] = ["Hindi", "English", "appointment", "doctor"]
        for tok in (business_name.split() + [w for d in active_staff for w in d.name.split()]):
            clean_tok = tok.strip(".,-()").strip()
            if len(clean_tok) >= 3 and clean_tok not in keyterms:
                keyterms.append(clean_tok)
            if len(keyterms) >= 25:
                break

        effective_voice_id = (voice_id or settings.VAPI_VOICE_ID).strip()
        if voice_provider:
            effective_provider = voice_provider.strip().lower()
        elif effective_voice_id.startswith(("hi-IN-", "en-IN-")):
            effective_provider = "azure"
        else:
            effective_provider = settings.VAPI_VOICE_PROVIDER

        effective_gender = resolve_voice_gender(
            effective_voice_id,
            voice_gender if voice_gender and voice_gender != "auto" else settings.VAPI_VOICE_GENDER,
        )

        system_prompt = build_clinic_prompt(
            business_name=business_name,
            business_city=business_city,
            business_address=business_address,
            timezone_str=tenant.timezone,
            voice_gender=effective_gender,
            language=agent.language,
            doctors=doctors_snapshot,
            services=services_snapshot,
        )
        first_message = build_clinic_first_message(
            business_name,
            language=agent.language,
            voice_gender=effective_gender,
        )
        webhook_url = f"{settings.BACKEND_URL.rstrip('/')}/api/v1/voice/vapi/webhook"

        config: dict[str, Any] = {
            "name": f"{business_name} - {agent.name}"[:40],
            "firstMessage": first_message,
            # Deepgram Nova-3 multilingual streaming (~200-450ms) with clinic keyterm biasing
            # 450ms endpointing avoids cutting callers off mid-sentence or between phone number chunks
            "transcriber": {
                "provider": "deepgram",
                "model": "nova-3",
                "language": "multi",
                "endpointing": 450,
                "keyterm": keyterms,
            },
            "startSpeakingPlan": {
                "waitSeconds": 0.5,
            },
            "stopSpeakingPlan": {
                "numWords": 2,
                "voiceSeconds": 0.2,
                "backoffSeconds": 0.4,
            },
            "model": {
                "provider": "openai",
                "model": "gpt-4o-mini",
                "temperature": 0.2,
                "messages": [{"role": "system", "content": system_prompt}],
                "tools": get_vapi_tool_definitions(
                    webhook_url,
                    server_secret=settings.VAPI_WEBHOOK_SECRET,
                ),
            },
            "voice": build_voice_payload(effective_provider, effective_voice_id),
            "server": {
                "url": webhook_url,
                **({"secret": settings.VAPI_WEBHOOK_SECRET} if settings.VAPI_WEBHOOK_SECRET else {}),
            },
            "serverUrl": webhook_url,
            "serverMessages": [
                "tool-calls",
                "status-update",
                "transcript",
                "end-of-call-report",
            ],
            "metadata": {
                "tenant_id": str(tenant.id),
                "agent_id": str(agent.id),
                "voice_gender": effective_gender,
                "voice_provider": effective_provider,
            },
        }
        if settings.VAPI_WEBHOOK_SECRET:
            config["serverUrlSecret"] = settings.VAPI_WEBHOOK_SECRET

        if overrides:
            config.update(overrides)

        return config

    async def publish_agent(
        self,
        tenant: Tenant,
        agent: Agent,
        sync_remote: bool = True,
        voice_id: str | None = None,
        voice_gender: str | None = None,
        voice_provider: str | None = None,
    ) -> AgentVersion:
        """
        Save a new AgentVersion in DB and sync to Vapi API.
        If the remote assistant no longer exists (404), automatically recreates it.
        """
        ver_res = await self.db.execute(
            select(AgentVersion)
            .where(AgentVersion.agent_id == agent.id)
            .order_by(AgentVersion.version.desc())
        )
        latest = ver_res.scalars().first()
        next_ver = (latest.version + 1) if latest else 1

        prev_cfg = (latest.configuration or {}) if latest else {}
        effective_voice_id = voice_id or (prev_cfg.get("voice") or {}).get("voiceId")
        effective_provider = voice_provider or (prev_cfg.get("voice") or {}).get("provider")
        effective_gender = voice_gender or (prev_cfg.get("metadata") or {}).get("voice_gender")

        config = await self.build_assistant_config(
            tenant,
            agent,
            voice_id=effective_voice_id,
            voice_gender=effective_gender,
            voice_provider=effective_provider,
        )

        if sync_remote and settings.VAPI_PRIVATE_API_KEY:
            if agent.provider_assistant_id:
                try:
                    await self.vapi.update_assistant(agent.provider_assistant_id, config)
                except VapiAPIError as e:
                    if e.status_code == 404:
                        logger.warning(
                            "Remote Vapi assistant %s returned 404; recreating assistant.",
                            agent.provider_assistant_id,
                        )
                        remote = await self.vapi.create_assistant(config)
                        agent.provider_assistant_id = remote.get("id")
                    else:
                        raise
            else:
                remote = await self.vapi.create_assistant(config)
                agent.provider_assistant_id = remote.get("id")

        version = AgentVersion(
            agent_id=agent.id,
            version=next_ver,
            configuration=config,
            published_at=datetime.now(tz=timezone.utc),
        )
        self.db.add(version)
        agent.status = AgentStatus.active
        await self.db.flush()
        await self.db.refresh(version)
        return version
