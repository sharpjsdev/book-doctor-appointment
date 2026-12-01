"""
Fix/update seed script for Dr. Satyendra Sharma Clinic, Ujjain.
Run: cd backend && .\\venv\\Scripts\\python.exe -m app.scripts.seed_satya_clinic

What this does:
1. Updates existing tenant/profile to Dr. Satyendra Sharma Clinic, Ujjain
2. Fixes business hours: Mon-Sat 10:00-15:00 and 16:00-17:30 (split shift)
3. Adds staff schedules (Mon-Sat 10:00-17:30) + lunch break (15:00-16:00) for all doctors
4. If no doctors exist, creates Dr. Priya Sharma + Dr. Rahul Patel
"""
import asyncio
import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import (
    Tenant, TenantSettings, TenantMembership, User,
    BusinessProfile, BusinessHours,
    Staff, Service, StaffService, StaffSchedule, StaffBreak,
    Agent, AgentStatus,
    BusinessType, MemberRole, MemberStatus, TenantStatus,
    StaffType, ServiceCategory,
)


CLINIC_NAME = "Dr. Satyendra Sharma Clinic"
CLINIC_ADDRESS = "G, 5, Tower Chowk, Freeganj, Madhav Nagar, Ujjain, Madhya Pradesh 456010"
CLINIC_CITY = "Ujjain"
CLINIC_PHONE = "+917234567890"

# Mon-Sat: morning 10:00-15:00, afternoon 16:00-17:30; Sunday closed
BUSINESS_HOURS = [
    # (weekday, opens_at, closes_at, is_closed)
    (0, "10:00", "15:00", False),  # Mon morning
    (1, "10:00", "15:00", False),  # Tue morning
    (2, "10:00", "15:00", False),  # Wed morning
    (3, "10:00", "15:00", False),  # Thu morning
    (4, "10:00", "15:00", False),  # Fri morning
    (5, "10:00", "15:00", False),  # Sat morning
    (0, "16:00", "17:30", False),  # Mon afternoon
    (1, "16:00", "17:30", False),  # Tue afternoon
    (2, "16:00", "17:30", False),  # Wed afternoon
    (3, "16:00", "17:30", False),  # Thu afternoon
    (4, "16:00", "17:30", False),  # Fri afternoon
    (5, "16:00", "17:30", False),  # Sat afternoon
    (6, None, None, True),          # Sunday closed
]


async def seed():
    async with AsyncSessionLocal() as db:
        # Find existing tenant
        tenant_res = await db.execute(select(Tenant).where(Tenant.business_type == BusinessType.clinic).limit(1))
        tenant = tenant_res.scalar_one_or_none()

        if not tenant:
            # Create new tenant if none exists
            user = User(
                email="demo@satya-clinic.in",
                password_hash=hash_password("Demo@1234"),
                full_name="Dr. Admin",
            )
            db.add(user)
            await db.flush()

            tenant = Tenant(
                name=CLINIC_NAME,
                slug="satya-clinic",
                business_type=BusinessType.clinic,
                timezone="Asia/Kolkata",
                status=TenantStatus.active,
            )
            db.add(tenant)
            await db.flush()

            db.add(TenantMembership(
                tenant_id=tenant.id,
                user_id=user.id,
                role=MemberRole.owner,
                status=MemberStatus.active,
            ))
            db.add(TenantSettings(
                tenant_id=tenant.id,
                default_language="hi",
                booking_rules={
                    "advance_booking_days": 30,
                    "cancellation_hours": 2,
                    "buffer_minutes": 5,
                },
            ))
            print(f"✅ Created new tenant: {CLINIC_NAME}")
        else:
            # Update existing tenant name
            tenant.name = CLINIC_NAME
            print(f"ℹ️  Updating existing tenant: {tenant.id}")

        await db.flush()

        # Update / create business profile
        prof_res = await db.execute(
            select(BusinessProfile).where(BusinessProfile.tenant_id == tenant.id)
        )
        profile = prof_res.scalar_one_or_none()
        if profile:
            profile.display_name = CLINIC_NAME
            profile.address = CLINIC_ADDRESS
            profile.city = CLINIC_CITY
            profile.phone = CLINIC_PHONE
            profile.email = "contact@satyendrasharma.in"
            profile.description = "Dr. Satyendra Sharma – General Physician Clinic, Ujjain"
        else:
            db.add(BusinessProfile(
                tenant_id=tenant.id,
                display_name=CLINIC_NAME,
                phone=CLINIC_PHONE,
                email="contact@satyendrasharma.in",
                address=CLINIC_ADDRESS,
                city=CLINIC_CITY,
                description="Dr. Satyendra Sharma – General Physician Clinic, Ujjain",
            ))

        # Delete existing business hours and re-add with split shifts
        await db.execute(delete(BusinessHours).where(BusinessHours.tenant_id == tenant.id))
        for (wd, opens, closes, closed) in BUSINESS_HOURS:
            db.add(BusinessHours(
                tenant_id=tenant.id,
                weekday=wd,
                opens_at=opens,
                closes_at=closes,
                is_closed=closed,
            ))

        await db.flush()

        # Ensure services exist
        svc_res = await db.execute(select(Service).where(Service.tenant_id == tenant.id, Service.is_active == True))
        existing_svcs = list(svc_res.scalars().all())
        if not existing_svcs:
            services = [
                Service(tenant_id=tenant.id, name="General Consultation",
                        description="OPD consultation with general physician",
                        price=300.0, duration_minutes=15, buffer_minutes=5,
                        category=ServiceCategory.consultation),
                Service(tenant_id=tenant.id, name="Follow-up Visit",
                        description="Follow-up for existing patients",
                        price=150.0, duration_minutes=10, buffer_minutes=5,
                        category=ServiceCategory.follow_up),
                Service(tenant_id=tenant.id, name="Detailed Consultation",
                        description="Extended OPD consultation",
                        price=500.0, duration_minutes=20, buffer_minutes=5,
                        category=ServiceCategory.consultation),
            ]
            for s in services:
                db.add(s)
            await db.flush()
            existing_svcs = services

        # Ensure doctors exist and include Dr. Satyendra Sharma
        staff_res = await db.execute(
            select(Staff).where(Staff.tenant_id == tenant.id, Staff.is_active == True)
        )
        doctors = list(staff_res.scalars().all())

        if not any("satyendra" in d.name.lower() for d in doctors):
            dr_satya = Staff(
                tenant_id=tenant.id,
                name="Dr. Satyendra Sharma",
                phone=CLINIC_PHONE,
                staff_type=StaffType.doctor,
                specialization="General Medicine",
            )
            db.add(dr_satya)
            await db.flush()
            for svc in existing_svcs:
                db.add(StaffService(tenant_id=tenant.id, staff_id=dr_satya.id, service_id=svc.id))
            doctors.insert(0, dr_satya)
            print("✅ Added Dr. Satyendra Sharma")

        # For each doctor: delete old schedule/breaks and set Mon-Sat 10:00-17:30 + lunch break
        for doc in doctors:
            await db.execute(delete(StaffSchedule).where(
                StaffSchedule.staff_id == doc.id,
                StaffSchedule.tenant_id == tenant.id,
            ))
            await db.execute(delete(StaffBreak).where(
                StaffBreak.staff_id == doc.id,
                StaffBreak.tenant_id == tenant.id,
            ))

            # Schedule: Mon-Sat 10:00-17:30 (single window; break below handles the gap)
            for wd in range(6):  # 0=Mon to 5=Sat
                db.add(StaffSchedule(
                    tenant_id=tenant.id,
                    staff_id=doc.id,
                    weekday=wd,
                    start_time="10:00",
                    end_time="17:30",
                ))
                # Lunch break 15:00-16:00
                db.add(StaffBreak(
                    tenant_id=tenant.id,
                    staff_id=doc.id,
                    weekday=wd,
                    start_time="15:00",
                    end_time="16:00",
                ))
            print(f"✅ Set schedule for {doc.name}: Mon-Sat 10:00-17:30, break 15:00-16:00")

        # Update agent if exists
        agent_res = await db.execute(select(Agent).where(Agent.tenant_id == tenant.id))
        agent = agent_res.scalar_one_or_none()
        if agent:
            agent.name = f"{CLINIC_NAME} - Hindi Receptionist"
        else:
            db.add(Agent(
                tenant_id=tenant.id,
                provider="vapi",
                name=f"{CLINIC_NAME} - Hindi Receptionist",
                language="hi",
                status=AgentStatus.draft,
            ))

        await db.commit()
        print(f"\n✅ Seed complete!")
        print(f"   Tenant ID : {tenant.id}")
        print(f"   Clinic    : {CLINIC_NAME}")
        print(f"   Hours     : Mon-Sat 10:00-15:00, 16:00-17:30 | Sunday closed")
        print(f"   Doctors   : {len(doctors)} doctor(s) with Mon-Sat schedule + lunch break")
        print(f"\n👉 Next: restart uvicorn, go to /agents, click Publish to Vapi")


if __name__ == "__main__":
    asyncio.run(seed())
