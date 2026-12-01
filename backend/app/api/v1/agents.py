"""
Voice Agent management routes — create, list, update, publish, test.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.agent import Agent, AgentStatus, AgentVersion
from app.models.tenant import MemberRole
from app.tenancy.context import CurrentTenant
from app.voice.vapi.assistant_factory import AssistantFactory
from app.voice.vapi.client import VapiAPIError
from app.voice.vapi.tool_registry import VapiToolExecutor

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentIn(BaseModel):
    name: str
    language: str = "hi"
    provider: str = "vapi"


class AgentUpdateIn(BaseModel):
    name: str | None = None
    language: str | None = None
    status: AgentStatus | None = None


class AgentOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    provider: str
    provider_assistant_id: str | None
    name: str
    language: str
    status: AgentStatus
    voice_provider: str | None = None
    voice_id: str | None = None
    voice_gender: str | None = None
    model_config = {"from_attributes": True}


class AgentVersionOut(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    version: int
    configuration: dict
    model_config = {"from_attributes": True}


class PublishAgentIn(BaseModel):
    voice_provider: str | None = None
    voice_id: str | None = None
    voice_gender: str | None = None  # "auto" | "male" | "female" | "neutral"


@router.post("", response_model=APIResponse[AgentOut])
async def create_agent(
    body: AgentIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    agent = Agent(
        tenant_id=ctx.tenant_id,
        name=body.name,
        language=body.language,
        provider=body.provider,
        status=AgentStatus.draft,
    )
    db.add(agent)
    await db.flush()
    await db.refresh(agent)
    return APIResponse.ok(AgentOut.model_validate(agent), "Agent created")


@router.get("", response_model=APIResponse[list[AgentOut]])
async def list_agents(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Agent).where(Agent.tenant_id == ctx.tenant_id))
    agents = list(res.scalars().all())
    out: list[AgentOut] = []
    for ag in agents:
        item = AgentOut.model_validate(ag)
        ver_res = await db.execute(
            select(AgentVersion)
            .where(AgentVersion.agent_id == ag.id)
            .order_by(AgentVersion.version.desc())
            .limit(1)
        )
        latest = ver_res.scalar_one_or_none()
        if latest and latest.configuration:
            v_cfg = latest.configuration.get("voice") or {}
            m_cfg = latest.configuration.get("metadata") or {}
            item.voice_provider = v_cfg.get("provider")
            item.voice_id = v_cfg.get("voiceId")
            item.voice_gender = m_cfg.get("voice_gender")
        out.append(item)
    return APIResponse.ok(out)


@router.get("/{agent_id}", response_model=APIResponse[AgentOut])
async def get_agent(agent_id: uuid.UUID, ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id)
    )
    agent = res.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return APIResponse.ok(AgentOut.model_validate(agent))


@router.patch("/{agent_id}", response_model=APIResponse[AgentOut])
async def update_agent(
    agent_id: uuid.UUID,
    body: AgentUpdateIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    res = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id)
    )
    agent = res.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(agent, k, v)
    await db.flush()
    await db.refresh(agent)
    return APIResponse.ok(AgentOut.model_validate(agent))


@router.post("/{agent_id}/publish", response_model=APIResponse[AgentVersionOut])
async def publish_agent(
    agent_id: uuid.UUID,
    ctx: CurrentTenant,
    body: PublishAgentIn | None = None,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    res = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id)
    )
    agent = res.scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    factory = AssistantFactory(db)
    try:
        version = await factory.publish_agent(
            ctx.tenant,
            agent,
            sync_remote=True,
            voice_id=body.voice_id if body else None,
            voice_gender=body.voice_gender if body else None,
            voice_provider=body.voice_provider if body else None,
        )
    except VapiAPIError as e:
        raise HTTPException(status_code=502, detail=f"Vapi sync failed: {e.detail}")
    return APIResponse.ok(AgentVersionOut.model_validate(version), "Agent published")


@router.post("/{agent_id}/test", response_model=APIResponse)
async def test_agent_tools(
    agent_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    """Run automated sanity checks on the tenant's voice tools (business info, services, doctors)."""
    res = await db.execute(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id)
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Agent not found")

    executor = VapiToolExecutor(db, ctx.tenant)
    import json
    info = json.loads(await executor.execute("get_business_info", {}))
    services = json.loads(await executor.execute("get_services", {}))
    staff = json.loads(await executor.execute("get_staff_or_doctors", {}))

    passed = bool(info.get("success") and services.get("success") and staff.get("success"))
    return APIResponse.ok({
        "passed": passed,
        "checks": {
            "business_info": info.get("success", False),
            "services_count": len(services.get("services", [])),
            "doctors_count": len(staff.get("staff", [])),
        },
    })
