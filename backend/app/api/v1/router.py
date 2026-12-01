"""
Main API v1 router — registers all sub-routers.
"""
from fastapi import APIRouter

from app.api.v1 import (
    auth, tenants, business, services, staff,
    appointments, availability, customers, agents, voice,
    notifications, analytics, public, superadmin,
)

api_router = APIRouter()

api_router.include_router(public.router)
api_router.include_router(superadmin.router)

api_router.include_router(auth.router)
api_router.include_router(tenants.router)
api_router.include_router(business.router)
api_router.include_router(services.router)
api_router.include_router(staff.router)
api_router.include_router(appointments.router)
api_router.include_router(availability.router)
api_router.include_router(customers.router)
api_router.include_router(agents.router)
api_router.include_router(voice.router)
api_router.include_router(notifications.router)
api_router.include_router(analytics.router)
