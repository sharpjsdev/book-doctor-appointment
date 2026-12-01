# AppointmentAI 🏥

> Multi-Tenant AI Voice Appointment Booking SaaS — Clinic-first MVP

Hindi-first AI receptionist jo clinic owners ke liye voice-based appointment booking automate kare.

## Tech Stack

| Layer     | Technology                    |
|-----------|-------------------------------|
| Backend   | Python 3.12 + FastAPI (async) |
| Frontend  | React 18 + TypeScript + Vite  |
| Database  | PostgreSQL 16                 |
| ORM       | SQLAlchemy 2.x (async)        |
| Migrations| Alembic                       |
| Auth      | JWT (python-jose)             |
| Voice     | Vapi (Phase 4+)               |
| Deploy    | Docker + Docker Compose       |

## Quick Start

```bash
# 1. Clone & enter
cd apointment-ai

# 2. Copy env
cp .env.example .env
# Edit .env with your values

# 3. Start services
docker-compose up --build

# 4. Run migrations (first time)
docker-compose exec backend alembic upgrade head

# 5. Seed demo data (optional)
docker-compose exec backend python -m app.scripts.seed_clinic

# API docs
open http://localhost:8000/docs

# Frontend
open http://localhost:5173
```

## Project Structure

```
apointment-ai/
├── backend/          # FastAPI application
│   ├── app/
│   │   ├── api/v1/   # Route handlers
│   │   ├── auth/     # JWT auth
│   │   ├── core/     # Config, DB, security
│   │   ├── models/   # SQLAlchemy models
│   │   ├── schemas/  # Pydantic schemas
│   │   ├── services/ # Business logic
│   │   └── tenancy/  # Multi-tenant middleware
│   └── alembic/      # DB migrations
├── frontend/         # React + TypeScript
│   └── src/
│       ├── pages/    # Route pages
│       ├── components/
│       └── services/ # API client
└── docker-compose.yml
```

## Implementation Phases

| Phase | Status | Description |
|-------|--------|-------------|
| 1 | ✅ In Progress | Foundation: Auth, Tenant, RBAC, DB |
| 2 | 🔜 | Business config: Doctors, services, hours |
| 3 | 🔜 | Appointment engine: Slots, booking, conflicts |
| 4 | 🔜 | Vapi integration: Voice tools, webhooks |
| 5 | 🔜 | Voice calling: Browser + phone |
| 6 | 🔜 | Full dashboard |
| 7 | 🔜 | Notifications & reminders |
| 8 | 🔜 | Production hardening |
