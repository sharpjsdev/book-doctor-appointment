"""
Seed script: creates a demo clinic tenant for local testing.
Run: docker-compose exec backend python -m app.scripts.seed_clinic
"""
import asyncio
import uuid

from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import (
    Tenant, TenantSettings, TenantMembership, User,
    BusinessProfile, BusinessHours,
    Staff, Service, StaffService, StaffSchedule,
    Agent, AgentStatus,
    BusinessType, MemberRole, MemberStatus, TenantStatus,
    StaffType, ServiceCategory,
)


async def seed():
    async with AsyncSessionLocal() as db:
        existing = await db.execute(select(User).where(User.email == "demo@cityclinic.in"))
        if existing.scalar_one_or_none():
            print("ℹ️  Demo clinic already seeded (demo@cityclinic.in exists). Skipping.")
            return

        # User
        user = User(
            email="demo@cityclinic.in",
            password_hash=hash_password("Demo@1234"),
            full_name="Dr. Admin",
        )
        db.add(user)
        await db.flush()

        # Tenant (Clinic)
        tenant = Tenant(
            name="City Clinic",
            slug="city-clinic",
            business_type=BusinessType.clinic,
            timezone="Asia/Kolkata",
            status=TenantStatus.active,
        )
        db.add(tenant)
        await db.flush()

        # Settings
        db.add(TenantSettings(
            tenant_id=tenant.id,
            default_language="hi",
            booking_rules={
                "advance_booking_days": 30,
                "cancellation_hours": 2,
                "buffer_minutes": 10,
            },
        ))

        # Owner membership
        db.add(TenantMembership(
            tenant_id=tenant.id,
            user_id=user.id,
            role=MemberRole.owner,
            status=MemberStatus.active,
        ))

        # Business profile
        db.add(BusinessProfile(
            tenant_id=tenant.id,
            display_name="City Clinic",
            phone="+911234567890",
            email="contact@cityclinic.in",
            address="123, Main Street",
            city="Mumbai",
            description="Multi-specialty outpatient clinic",
        ))

        # Business hours: Mon–Sat 9 AM – 7 PM, Sunday closed
        for weekday in range(6):   # 0=Mon to 5=Sat
            db.add(BusinessHours(
                tenant_id=tenant.id,
                weekday=weekday,
                opens_at="09:00",
                closes_at="19:00",
                is_closed=False,
            ))
        db.add(BusinessHours(tenant_id=tenant.id, weekday=6, is_closed=True))  # Sunday

        await db.flush()

        # Services (Clinic)
        services = [
            Service(
                tenant_id=tenant.id,
                name="General Consultation",
                description="OPD consultation with general physician",
                price=500.0,
                duration_minutes=20,
                buffer_minutes=5,
                category=ServiceCategory.consultation,
            ),
            Service(
                tenant_id=tenant.id,
                name="Dermatology Consultation",
                description="Skin specialist consultation",
                price=800.0,
                duration_minutes=30,
                buffer_minutes=5,
                category=ServiceCategory.consultation,
            ),
            Service(
                tenant_id=tenant.id,
                name="Follow-up Visit",
                description="Follow-up for existing patients",
                price=300.0,
                duration_minutes=15,
                buffer_minutes=5,
                category=ServiceCategory.follow_up,
            ),
        ]
        for s in services:
            db.add(s)
        await db.flush()

        # Doctors
        dr_sharma = Staff(
            tenant_id=tenant.id,
            name="Dr. Priya Sharma",
            phone="+911111111111",
            staff_type=StaffType.doctor,
            specialization="General Medicine",
        )
        dr_patel = Staff(
            tenant_id=tenant.id,
            name="Dr. Rahul Patel",
            phone="+912222222222",
            staff_type=StaffType.doctor,
            specialization="Dermatology",
        )
        for d in [dr_sharma, dr_patel]:
            db.add(d)
        await db.flush()

        # Assign services to doctors
        db.add(StaffService(tenant_id=tenant.id, staff_id=dr_sharma.id, service_id=services[0].id))
        db.add(StaffService(tenant_id=tenant.id, staff_id=dr_sharma.id, service_id=services[2].id))
        db.add(StaffService(tenant_id=tenant.id, staff_id=dr_patel.id, service_id=services[1].id))
        db.add(StaffService(tenant_id=tenant.id, staff_id=dr_patel.id, service_id=services[2].id))

        # Schedules: Mon–Fri 9–17 for Dr. Sharma, Mon/Wed/Fri 10–18 for Dr. Patel
        for weekday in range(5):
            db.add(StaffSchedule(
                tenant_id=tenant.id, staff_id=dr_sharma.id,
                weekday=weekday, start_time="09:00", end_time="17:00",
            ))
        for weekday in [0, 2, 4]:  # Mon, Wed, Fri
            db.add(StaffSchedule(
                tenant_id=tenant.id, staff_id=dr_patel.id,
                weekday=weekday, start_time="10:00", end_time="18:00",
            ))

        # Default AI Receptionist Agent (draft — ready to publish once Vapi key is set)
        db.add(Agent(
            tenant_id=tenant.id,
            provider="vapi",
            name="City Clinic Hindi Receptionist",
            language="hi",
            status=AgentStatus.draft,
        ))

        await db.commit()
        print("✅ Demo clinic seeded successfully!")
        print(f"   Tenant ID : {tenant.id}")
        print(f"   Login     : demo@cityclinic.in / Demo@1234")
        print(f"   API docs  : http://localhost:8000/docs")


if __name__ == "__main__":
    asyncio.run(seed())
