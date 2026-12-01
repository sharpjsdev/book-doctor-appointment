"""
Vapi Webhook Handler — processes Vapi server-url events:
- tool-calls
- status-update
- transcript
- end-of-call-report
- assistant-request
"""
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import (
    Agent, AgentPhoneNumber, CallDirection, CallEvent, CallSession, CallStatus, CallTranscript,
)
from app.models.integration import WebhookEvent, WebhookStatus
from app.models.tenant import Tenant
from app.voice.vapi.tool_registry import VapiToolExecutor


class VapiWebhookHandler:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def handle(self, payload: dict[str, Any]) -> dict[str, Any]:
        message = payload.get("message") or {}
        event_type = message.get("type") or payload.get("type") or "unknown"

        # Record raw webhook event (best-effort idempotency)
        event_id = message.get("timestamp") and f"{event_type}:{message.get('call', {}).get('id', '')}:{message.get('timestamp')}"
        if event_id:
            existing = await self.db.execute(
                select(WebhookEvent).where(WebhookEvent.event_id == event_id)
            )
            if existing.scalar_one_or_none():
                return {"ok": True, "deduplicated": True}

        wh = WebhookEvent(
            provider="vapi",
            event_id=event_id,
            event_type=event_type,
            payload=payload,
            status=WebhookStatus.received,
        )
        self.db.add(wh)
        await self.db.flush()

        # Resolve tenant & agent from call/assistant/phoneNumber
        tenant, agent = await self._resolve_tenant_and_agent(message)
        if not tenant:
            wh.status = WebhookStatus.failed
            return {"error": "Unable to resolve tenant for call"}

        call_obj = message.get("call") or {}
        session = await self._get_or_create_call_session(tenant, agent, call_obj)

        # Dispatch by event type
        if event_type == "tool-calls":
            result = await self._handle_tool_calls(tenant, session, message)
        elif event_type == "status-update":
            await self._handle_status_update(session, message)
            result = {"ok": True}
        elif event_type == "transcript":
            await self._handle_transcript_chunk(tenant, session, message)
            result = {"ok": True}
        elif event_type == "end-of-call-report":
            await self._handle_end_of_call(tenant, session, message)
            result = {"ok": True}
        elif event_type == "assistant-request":
            result = {"assistantId": agent.provider_assistant_id} if agent and agent.provider_assistant_id else {}
        else:
            result = {"ok": True}

        wh.status = WebhookStatus.processed
        wh.processed_at = datetime.now(tz=timezone.utc)
        await self.db.flush()
        return result

    async def _resolve_tenant_and_agent(self, message: dict[str, Any]) -> tuple[Tenant | None, Agent | None]:
        call_obj = message.get("call") or {}
        assistant_id = call_obj.get("assistantId") or (message.get("assistant") or {}).get("id")
        phone_number_id = call_obj.get("phoneNumberId") or (message.get("phoneNumber") or {}).get("id")

        agent: Agent | None = None
        if assistant_id:
            res = await self.db.execute(
                select(Agent).where(Agent.provider_assistant_id == assistant_id)
            )
            agent = res.scalar_one_or_none()

        if not agent and phone_number_id:
            pn_res = await self.db.execute(
                select(AgentPhoneNumber).where(
                    AgentPhoneNumber.provider_number_id == phone_number_id,
                    AgentPhoneNumber.is_active == True,
                )
            )
            pn = pn_res.scalar_one_or_none()
            if pn:
                ag_res = await self.db.execute(select(Agent).where(Agent.id == pn.agent_id))
                agent = ag_res.scalar_one_or_none()

        # Fallback: metadata.tenant_id / metadata.agent_id (set by AssistantFactory)
        if not agent:
            meta = (call_obj.get("assistantOverrides") or {}).get("metadata") or (message.get("assistant") or {}).get("metadata") or {}
            if meta.get("agent_id"):
                try:
                    ag_res = await self.db.execute(select(Agent).where(Agent.id == uuid.UUID(meta["agent_id"])))
                    agent = ag_res.scalar_one_or_none()
                except ValueError:
                    pass

        if not agent:
            return None, None

        ten_res = await self.db.execute(select(Tenant).where(Tenant.id == agent.tenant_id))
        return ten_res.scalar_one_or_none(), agent

    async def _get_or_create_call_session(
        self, tenant: Tenant, agent: Agent | None, call_obj: dict[str, Any]
    ) -> CallSession | None:
        provider_call_id = call_obj.get("id")
        if not provider_call_id:
            return None

        res = await self.db.execute(
            select(CallSession).where(CallSession.provider_call_id == provider_call_id)
        )
        session = res.scalar_one_or_none()
        if session:
            return session

        call_type = call_obj.get("type", "")
        direction = CallDirection.browser if "web" in call_type.lower() else CallDirection.inbound
        customer_phone = (call_obj.get("customer") or {}).get("number")

        session = CallSession(
            tenant_id=tenant.id,
            agent_id=agent.id if agent else None,
            provider_call_id=provider_call_id,
            customer_phone=customer_phone,
            direction=direction,
            status=CallStatus.in_progress,
            started_at=datetime.now(tz=timezone.utc),
        )
        self.db.add(session)
        await self.db.flush()
        return session

    async def _handle_tool_calls(
        self, tenant: Tenant, session: CallSession | None, message: dict[str, Any]
    ) -> dict[str, Any]:
        tool_calls = message.get("toolCalls") or message.get("toolCallList") or []
        executor = VapiToolExecutor(
            db=self.db,
            tenant=tenant,
            call_session_id=session.id if session else None,
        )

        results = []
        for tc in tool_calls:
            tc_id = tc.get("id")
            fn = tc.get("function") or {}
            name = fn.get("name") or tc.get("name", "")
            raw_args = fn.get("arguments") or tc.get("arguments") or {}
            if isinstance(raw_args, str):
                import json
                try:
                    raw_args = json.loads(raw_args)
                except ValueError:
                    raw_args = {}

            output = await executor.execute(name, raw_args)
            results.append({"toolCallId": tc_id, "result": output})

            if session:
                self.db.add(CallEvent(
                    tenant_id=tenant.id,
                    call_session_id=session.id,
                    event_type=f"tool_call:{name}",
                    payload={"arguments": raw_args, "result": output},
                ))

        return {"results": results}

    async def _handle_status_update(self, session: CallSession | None, message: dict[str, Any]):
        if not session:
            return
        status_str = message.get("status", "")
        if status_str == "ended":
            session.status = CallStatus.completed
            session.ended_at = datetime.now(tz=timezone.utc)
        elif status_str == "in-progress":
            session.status = CallStatus.in_progress

    async def _handle_transcript_chunk(self, tenant: Tenant, session: CallSession | None, message: dict[str, Any]):
        if not session:
            return
        self.db.add(CallEvent(
            tenant_id=tenant.id,
            call_session_id=session.id,
            event_type="transcript",
            payload={
                "role": message.get("role"),
                "transcript": message.get("transcript"),
                "transcriptType": message.get("transcriptType"),
            },
        ))

    async def _handle_end_of_call(self, tenant: Tenant, session: CallSession | None, message: dict[str, Any]):
        if not session:
            return
        session.status = CallStatus.completed
        session.ended_at = datetime.now(tz=timezone.utc)

        transcript_text = message.get("transcript") or (message.get("artifact") or {}).get("transcript")
        recording_url = message.get("recordingUrl") or (message.get("artifact") or {}).get("recordingUrl")

        existing_tr = await self.db.execute(
            select(CallTranscript).where(CallTranscript.call_session_id == session.id)
        )
        tr = existing_tr.scalar_one_or_none()
        if tr:
            tr.transcript = transcript_text
            tr.recording_url = recording_url
        else:
            self.db.add(CallTranscript(
                tenant_id=tenant.id,
                call_session_id=session.id,
                transcript=transcript_text,
                recording_url=recording_url,
            ))
