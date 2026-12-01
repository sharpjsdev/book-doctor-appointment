"""
Phase 4 — Vapi Integration unit tests.
Tests clinic Hindi prompt, tool schemas, and webhook secret/payload handling.
"""
import pytest
from app.voice.prompts.clinic_hi import build_clinic_first_message, build_clinic_prompt
from app.voice.vapi.tool_registry import get_vapi_tool_definitions


def test_clinic_prompt_contains_medical_guardrails():
    prompt = build_clinic_prompt("City Clinic", "Mumbai", "123 Main St")
    assert "City Clinic" in prompt
    assert "NEVER give any medical advice" in prompt
    assert "EMERGENCY ESCALATION" in prompt
    assert "check_availability" in prompt
    assert "create_appointment" in prompt


def test_clinic_first_message_hindi_and_english():
    hi = build_clinic_first_message("City Clinic", "hi")
    en = build_clinic_first_message("City Clinic", "en")
    assert "नमस्ते" in hi
    assert "City Clinic" in hi
    assert "हिंदी" in hi and "English" in hi
    assert "Hello" in en


def test_vapi_tool_definitions_complete():
    tools = get_vapi_tool_definitions("https://example.com/api/v1/voice/vapi/webhook", server_secret="sec123")
    names = {t["function"]["name"] for t in tools}
    expected = {
        "get_business_info",
        "get_services",
        "get_staff_or_doctors",
        "check_availability",
        "create_appointment",
        "get_customer_appointments",
        "reschedule_appointment",
        "cancel_appointment",
        "verify_phone_number",
        "request_human_handoff",
    }
    assert names == expected
    for t in tools:
        assert t["server"]["url"] == "https://example.com/api/v1/voice/vapi/webhook"
        assert t["server"]["secret"] == "sec123"
        # Ensure tenant_id is NEVER an LLM parameter
        props = t["function"]["parameters"].get("properties", {})
        assert "tenant_id" not in props


def test_clinic_prompt_mentions_today_and_no_past_month():
    prompt = build_clinic_prompt("Dr. Satyendra Sharma Clinic", "Ujjain", "Tower Chowk")
    assert "Dr. Satyendra Sharma Clinic" in prompt
    assert "current_date_ist" in prompt
    assert "NEVER guess a past month" in prompt
    assert "AUTOMATIC LANGUAGE MATCHING" in prompt


def test_dynamic_voice_gender_prompts_and_first_message():
    male_prompt = build_clinic_prompt("Dr. Satyendra Sharma Clinic", voice_gender="male")
    female_prompt = build_clinic_prompt("Dr. Satyendra Sharma Clinic", voice_gender="female")
    assert "MALE voice" in male_prompt
    assert "कर सकता हूँ" in male_prompt
    assert "FEMALE voice" in female_prompt
    assert "कर सकती हूँ" in female_prompt

    male_msg = build_clinic_first_message("Dr. Satyendra Sharma Clinic", "hi", voice_gender="male")
    en_msg = build_clinic_first_message("Dr. Satyendra Sharma Clinic", "en")
    assert "हिंदी" in male_msg and "English" in male_msg
    assert "English or Hindi" in en_msg


@pytest.mark.asyncio
async def test_azure_indian_voice_payload_no_elevenlabs_model():
    from app.voice.vapi.assistant_factory import build_voice_payload, resolve_voice_gender
    v_az = build_voice_payload("azure", "hi-IN-AaravNeural")
    assert v_az == {"provider": "azure", "voiceId": "hi-IN-AaravNeural"}
    assert resolve_voice_gender("hi-IN-AaravNeural") == "male"
    assert resolve_voice_gender("hi-IN-AnanyaNeural") == "female"


@pytest.mark.asyncio
async def test_publish_agent_recreates_on_vapi_404():
    import uuid
    from unittest.mock import AsyncMock, MagicMock
    from app.models.agent import Agent, AgentStatus
    from app.models.tenant import BusinessType, Tenant
    from app.voice.vapi.assistant_factory import AssistantFactory
    from app.voice.vapi.client import VapiAPIError

    tenant = Tenant(id=uuid.uuid4(), name="Clinic", slug="clinic", business_type=BusinessType.clinic, timezone="Asia/Kolkata")
    agent = Agent(id=uuid.uuid4(), tenant_id=tenant.id, name="Test", language="hi", provider_assistant_id="old-deleted-id", status=AgentStatus.active)

    def make_res(scalar=None, scalars_list=None):
        r = MagicMock()
        r.scalar_one_or_none.return_value = scalar
        sc = MagicMock()
        sc.first.return_value = None
        sc.all.return_value = scalars_list or []
        r.scalars.return_value = sc
        return r

    db = AsyncMock()
    db.execute.side_effect = [
        make_res(),               # latest AgentVersion
        make_res(scalar=None),    # BusinessProfile
        make_res(scalars_list=[]),# Staff
        make_res(scalars_list=[]),# Service
    ]

    vapi = AsyncMock()
    vapi.update_assistant.side_effect = VapiAPIError(404, '{"message":"Assistant not found."}')
    vapi.create_assistant.return_value = {"id": "new-vapi-id"}

    factory = AssistantFactory(db, vapi_client=vapi)
    ver = await factory.publish_agent(tenant, agent, sync_remote=True)
    assert agent.provider_assistant_id == "new-vapi-id"
    assert ver.version == 1
    vapi.create_assistant.assert_awaited_once()


def test_single_doctor_prompt_skips_doctor_choice():
    prompt = build_clinic_prompt(
        "Dr. Paliwal Clinic",
        doctors=[{"name": "Dr. OM Prakash Paliwal", "specialization": "General Physician"}],
        services=[{"name": "General Physician", "price": 500}],
    )
    assert "SINGLE-DOCTOR CLINIC RULE" in prompt
    assert "Dr. OM Prakash Paliwal" in prompt
    assert "NEVER ask the caller 'which doctor do you want?'" in prompt
    assert "HINDI MODE LOCK (100% PURE HINDI ONLY)" in prompt
    assert "ENGLISH MODE LOCK (100% PURE ENGLISH ONLY" in prompt


def test_normalize_spoken_phone_variants():
    from app.voice.vapi.tool_registry import _spell_spoken, normalize_spoken_phone

    r1 = normalize_spoken_phone("Double 6 double 9 double 8 double 5 double 2")
    assert r1["valid"] is True and r1["normalized_phone"] == "6699885522"
    assert r1["spoken_words_en"] == "six six nine nine eight, eight five five two two"
    assert r1["spoken_words_hi"] == "छह छह नौ नौ आठ, आठ पांच पांच दो दो"
    assert _spell_spoken("APT12", "en") == "A P T one two"
    assert _spell_spoken("APT12", "hi") == "ए पी टी एक दो"

    r2 = normalize_spoken_phone("छह छह नौ नौ आठ आठ पांच पांच दो दो")
    assert r2["valid"] is True and r2["normalized_phone"] == "6699885522"

    r3 = normalize_spoken_phone("+91 98765-43210")
    assert r3["valid"] is True and r3["normalized_phone"] == "9876543210"

    r4 = normalize_spoken_phone("९८७६५ ४३२१०")
    assert r4["valid"] is True and r4["normalized_phone"] == "9876543210"

    r5 = normalize_spoken_phone("6 5 4 3 2")
    assert r5["valid"] is False and r5["normalized_phone"] == "65432" and r5["digit_count"] == 5
