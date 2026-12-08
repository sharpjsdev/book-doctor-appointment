# AppointmentAI 🏥

> **Multi-Tenant AI Voice Appointment Booking SaaS — Clinic-First**

AppointmentAI is a full-stack, multi-tenant SaaS platform built around a **bilingual Hindi & English AI voice receptionist** for clinics. Patients can discover active clinics on a public voice portal and book, reschedule, or cancel appointments over natural voice calls, while clinic teams and platform superadmins manage schedules, doctors, services, calls, and SaaS subscriptions from dedicated dashboards.

---

## 🎬 Live Demo Walkthroughs

> Watch live bilingual **Hindi & English AI Voice Receptionist** bookings against **Dr. Satyendra Sharma Clinic**'s real-time doctor schedules.

| Demo Video | Highlights | Duration | Resolution | Watch / Download |
|---|---|---|---|---|
| **Part 1 — Public Voice Portal & Booking** | Clinic discovery, live browser call & slot booking | `03:46` | `854 × 480` | **[▶ Watch `DemoVideo1.mp4`](https://github.com/sharpjsdev/book-doctor-appointment/raw/main/DemoVideo1.mp4)** · [📁 View in Repo](./DemoVideo1.mp4) |
| **Part 2 — Live Clinic Concierge Flow** | Clinic details, real-time conversation & scheduling | `03:04` | `854 × 480` | **[▶ Watch `DemoVideo2.mp4`](https://github.com/sharpjsdev/book-doctor-appointment/raw/main/DemoVideo2.mp4)** · [📁 View in Repo](./DemoVideo2.mp4) |

---

## Architecture Overview

```mermaid
flowchart LR
    Patient["Patient Browser (/)<br/>@vapi-ai/web + Caller Tune"] -->|WebRTC Voice| Vapi["Vapi Voice Cloud<br/>Deepgram Nova-3 · GPT-4o-mini · Azure/11Labs"]
    Vapi -->|"POST /api/v1/voice/vapi/webhook<br/>(X-Vapi-Secret)"| Webhook["Webhook Handler & Tool Executor"]
    Webhook --> Engines["AvailabilityEngine & AppointmentEngine"]
    ClinicUI["Clinic Dashboard (/dashboard, /agents, ...)"] -->|"JWT + X-Tenant-ID"| API["FastAPI v1 API"]
    SuperUI["Superadmin Console (/superadmin)"] -->|"JWT (is_superadmin)"| API
    API --> Engines
    Engines --> DB[("PostgreSQL 16<br/>btree_gist Overlap Exclusion")]
```

### Design Principles
- **Voice-Provider Independent Core**: Scheduling and atomic booking live in pure Python/PostgreSQL services, decoupled from Vapi so providers can be swapped without rewriting clinic logic.
- **No Redis Required**: Uses async PostgreSQL (`asyncpg` + SQLAlchemy 2.x), in-process FastAPI handling, and PostgreSQL GiST exclusion constraints for concurrency safety.
- **Strict Tenant Isolation**: Every clinic API route resolves `TenantContext` from the caller's JWT and active `TenantMembership` (`X-Tenant-ID`). Voice tool calls resolve `tenant_id` strictly on the server from Vapi assistant/call metadata—never from LLM arguments.

---

## Product Portals & Features

### 1. Public Patient Voice Portal (`/`)
- **Unauthenticated Clinic Directory**: Lists `active` clinics with city, address, opening hours summary, doctors (name & specialization), services (duration & INR fees), and live `AI Live` / `Setup` readiness badges.
- **Instant Search**: Filter clinics in real time by clinic name, doctor name, specialization, city, or service.
- **Browser Mic Calling**: Connects directly to the selected clinic's active Vapi assistant via `POST /api/v1/public/voice/session` (exposing only `VAPI_PUBLIC_KEY` and `assistant_id`).
- **Connecting Caller Tune**: Starts a Web Audio API caller tune synchronously on tap (bypassing browser autoplay restrictions), shows a `Ringing <Clinic>…` indicator, and smoothly fades out (~120 ms) before the microphone unmutes on `call-start`.
- **Live Call Controls**: Mic volume level ring animation, Mute/Unmute toggle, and End Call control.

### 2. Clinic Admin Dashboard
Authenticated clinic users (`owner`, `manager`, `receptionist`, `staff`, `doctor`) access a role-gated workspace:

| Page | Route | Capabilities |
|---|---|---|
| **Overview** | `/dashboard` | Today's schedule snapshot, appointment/doctor/service KPIs, booking references, 30s auto-refresh |
| **Appointments** | `/appointments` | Filter by status (`confirmed`, `pending`, `completed`, `cancelled`, `no_show`), slot-verified manual booking modal, confirm/complete/cancel actions, voice vs dashboard source tags |
| **Patients** | `/customers` | Tenant-scoped patient directory, search by name or phone, edit contact info & clinical notes |
| **Doctors & Staff** | `/staff` | Add/edit/deactivate doctors, assign services (`staff_services`), configure per-weekday working hours & breaks |
| **Services** | `/services` | Manage consultation, follow-up, procedure, and diagnostic offerings with INR fees, slot duration, and buffer minutes |
| **AI Agent** | `/agents` | Create draft agents, select voice preset & gender tone, configure & preview Connecting Caller Tune, run automated tool sanity tests, publish/sync to Vapi, and test via live browser call with real-time transcripts |
| **Calls** | `/calls` | Inspect inbound/browser call history, view full call transcripts, and trigger manual human handoff |
| **Analytics** | `/analytics` | Track total calls, AI-answered calls, human handoffs, voice bookings, conversion rate (%), cancellations, no-show rate (%), and estimated completed revenue (INR) |
| **Settings** | `/settings` | Edit clinic profile, configure **split-shift opening hours** (e.g., morning + evening shifts per weekday), manage holidays, configure email notifications, and send test emails |

### 3. Platform Superadmin Console (`/superadmin`)
Completely separated from clinic accounts (`User.is_superadmin == True`). Public self-registration (`/api/v1/auth/register`) is disabled (`403`); clinics are onboarded here:
- **Clinics Management**: View platform KPIs (Total Clinics, Active on `/`, Est. Monthly MRR, Total Bookings, Total AI Calls); register new clinics alongside their owner login credentials (automatically initializing default settings, business profile, Mon–Sat hours, and a draft Vapi agent); edit details/plans; toggle portal visibility (`active` ↔ `suspended`); delete clinics.
- **SaaS Subscription Plans**: Create, edit, enable/disable, and delete plans with monthly pricing, `max_doctors`, `max_agents`, `max_monthly_calls`, and feature bullets. Seeded defaults:
  - **Starter** (`starter`): ₹0/mo · 2 doctors · 1 AI agent · 300 calls/mo
  - **Growth** (`growth`): ₹2,999/mo · 10 doctors · 3 AI agents · 1,500 calls/mo
  - **Enterprise** (`enterprise`): ₹7,999/mo · 100 doctors · 10 AI agents · 10,000 calls/mo
- **Clinic Owners**: Inspect all non-superadmin users, their clinic/role/plan, and activate or suspend login access.
- **Voice & Webhook Diagnostics**: Live verification of `VAPI_PUBLIC_KEY`, `VAPI_PRIVATE_API_KEY`, `VAPI_WEBHOOK_SECRET`, and `GET {BACKEND_URL}/health` reachability, plus single-clinic and bulk **Sync All Voices** actions.

---

## AI Voice Receptionist (Vapi) Deep Dive

### Speech, LLM & Voice Stack
When publishing an agent, `AssistantFactory` builds a clinic-specific Vapi assistant payload (and automatically recreates it if the remote Vapi assistant returns `404`):
- **Transcriber (STT)**: Deepgram `nova-3` (`language: "multi"`, `endpointing: 450` ms to avoid cutting callers off mid-sentence or between phone number chunks), dynamically biased with up to 25 `keyterm` tokens extracted from the clinic name and doctor names.
- **Turn-Taking Tuning**: `startSpeakingPlan.waitSeconds: 0.5` and `stopSpeakingPlan` (`numWords: 2`, `voiceSeconds: 0.2`, `backoffSeconds: 0.4`).
- **Model (LLM)**: OpenAI `gpt-4o-mini` (`temperature: 0.2`) with server-backed function tools.
- **Voices (TTS)**:
  - **Azure Indian Neural** (default `hi-IN-AaravNeural`): Male (`Aarav`, `Arjun`, `Madhur`, `Kunal`, `Rehaan`, `en-IN-PrabhatNeural`) & Female (`Ananya`, `Kavya`, `Swara`, `en-IN-NeerjaNeural`)
  - **ElevenLabs** (`11labs`, model `eleven_flash_v2_5`): Presets (`Adam`, `Rachel`, etc.) or custom Voice IDs
  - Automatic gender resolution (`KNOWN_VOICE_GENDERS`) adapts Hindi verb conjugation (`"कर सकता हूँ"` vs `"कर सकती हूँ"` vs neutral).

### Bilingual Prompt & Conversation Rules
- **Greeting & Language Lock**: Greets in Hindi/English and locks cleanly into **100% Devanagari Hindi** or **100% Indian English** for the rest of the call without code-mixing.
- **Natural TTS Number Spelling**: Instructs the LLM to spell out dates, times, fees, spoken phone readbacks (`spoken_words_hi` / `spoken_words_en`), and booking references (`booking_reference_spoken_hi` / `booking_reference_spoken_en`) as words so TTS voices do not mispronounce bare digits.
- **Single-Doctor Optimization**: If a clinic has only 1 active doctor, the prompt and `get_staff_or_doctors` explicitly instruct the AI to name that doctor directly and skip asking *"which doctor?"*.
- **Medical Safety Guardrails**: Strictly refuses medical advice, diagnoses, or prescriptions, never fabricates slots/fees, and escalates emergency symptoms (`108/112` + `request_human_handoff`).

### Server-Side Voice Tools
All 10 tools are defined in `tool_registry.py` and executed via `POST /api/v1/voice/vapi/webhook`:

| Tool | Purpose & Built-in Intelligence |
|---|---|
| `get_business_info` | Returns `current_date_ist`, `current_time_ist`, clinic contact/address, split-shift hours, and booking rules |
| `get_services` | Lists active clinic services, INR prices, durations, and categories |
| `get_staff_or_doctors` | Lists active doctors/specializations (never exposes `registration_number`); adds `single_doctor` guidance |
| `check_availability` | Resolves service & fuzzy doctor name (`difflib.SequenceMatcher`), auto-corrects LLM-hallucinated past years/dates, returns real-time slots, and scans up to **14 days ahead** (`next_available_date` / `next_available_slots`) if empty |
| `verify_phone_number` | Parses spoken Indian mobile numbers including `"double"`/`"triple"`, Hindi/English digit words, Devanagari digits (`०-९`), `+91`/`0` prefixes, and multi-turn digit chunks; returns `spoken_words_en` & `spoken_words_hi` |
| `create_appointment` | Validates 10-digit phone, picks an available doctor if omitted, upserts `Customer`, atomically books via `AppointmentEngine`, and returns `APT######` reference + spoken forms |
| `get_customer_appointments` | Looks up upcoming `pending`/`confirmed` appointments by normalized patient phone |
| `reschedule_appointment` | Atomically moves an existing appointment to a verified free slot and logs an audit event |
| `cancel_appointment` | Cancels an appointment with optional reason and logs an audit event |
| `request_human_handoff` | Logs escalation/emergency handoff requests |

### Webhook Processing & Security
- Validates `X-Vapi-Secret` using `hmac.compare_digest` when `VAPI_WEBHOOK_SECRET` is configured.
- Deduplicates incoming events in `webhook_events` (`event_id`).
- Resolves tenant & agent via `assistantId` → `phoneNumberId` → `metadata.agent_id`.
- Persists `CallSession` (`browser` vs `inbound`), `CallEvent` (`tool_call:*`, `transcript`), and `CallTranscript` (`transcript`, `recording_url`) on `end-of-call-report`.

---

## Scheduling, Concurrency & Data Model

### Slot Generation Flow (`AvailabilityEngine`)
1. Validates active `Service` (`duration_minutes`, `buffer_minutes`).
2. Resolves `Staff` via `StaffService` mappings (if a doctor has no explicit `StaffService` rows yet, allows any clinic service).
3. Loads `BusinessHours` for the weekday (supporting multiple split-shift windows) and rejects dates present in `BusinessHoliday`.
4. Intersects clinic open windows with the doctor's `StaffSchedule` windows.
5. Collects blocked intervals from `StaffBreak`, `StaffLeave`, active `Appointment`s (`pending`, `confirmed`), and unexpired `AppointmentHold`s (`expires_at > now`).
6. Steps through open windows by `duration_minutes + buffer_minutes`, skips past slots, and deduplicates across doctors by start timestamp.

### Double-Booking Prevention (`AppointmentEngine`)
- Re-checks `_assert_slot_free` inside the DB transaction before creating or rescheduling.
- Backed by PostgreSQL extension `btree_gist` and constraint `prevent_staff_booking_overlap`:
  - `EXCLUDE USING gist (tenant_id WITH =, staff_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (staff_id IS NOT NULL AND status IN ('pending', 'confirmed'))`
- Catches `IntegrityError` and returns a retryable `BookingError("SLOT_CONFLICT")`.

### PostgreSQL Schema Summary
- **Tenancy & SaaS**: `tenants`, `tenant_settings`, `users`, `tenant_memberships`, `saas_plans`
- **Clinic Configuration**: `business_profiles`, `business_hours`, `business_holidays`
- **Staff & Services**: `services`, `staff`, `staff_services`, `staff_schedules`, `staff_breaks`, `staff_leaves`
- **Booking & Audit**: `customers`, `appointments`, `appointment_events`, `appointment_holds`
- **Voice & Calls**: `agents`, `agent_versions`, `agent_phone_numbers`, `call_sessions`, `call_events`, `call_transcripts`
- **Integrations & Ops**: `tenant_integrations`, `notifications`, `webhook_events`, `audit_logs`

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.12+, FastAPI (async), Uvicorn, Pydantic v2 & Pydantic Settings |
| **Database** | PostgreSQL 16 (`btree_gist` extension, no Redis) |
| **ORM & Migrations** | SQLAlchemy 2.x (`asyncpg`), Alembic (`0001_initial` → `0003_saas_plans`) |
| **Auth & Security** | JWT (`python-jose`, `HS256`), `passlib[bcrypt]`, `cryptography`, `hmac` webhook verification |
| **Voice AI** | Vapi REST API + `@vapi-ai/web`, Deepgram `nova-3`, OpenAI `gpt-4o-mini`, Azure Neural / ElevenLabs |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query v5, React Router v6, Axios, Lucide React |
| **Deployment** | Docker + Docker Compose |

---

## Environment Configuration

Copy `.env.example` to `.env` before starting:

| Variable | Default / Example | Purpose |
|---|---|---|
| `APP_NAME`, `APP_ENV`, `APP_DEBUG` | `AppointmentAI`, `development`, `true` | App metadata & Swagger (`/docs`) visibility |
| `APP_SECRET_KEY`, `JWT_SECRET_KEY` | *(32+ char secret)* | Signing secrets for app & JWT tokens |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `30`, `7` | Token lifetimes |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:password@localhost:5432/appointment_ai` | Async PostgreSQL connection (`@db:5432` inside Docker) |
| `DEFAULT_TIMEZONE`, `DEFAULT_LANGUAGE` | `Asia/Kolkata`, `hi` | Default clinic timezone and receptionist language |
| `VAPI_PRIVATE_API_KEY` | *(from Vapi dashboard)* | Server-side assistant creation/updates |
| `VAPI_PUBLIC_KEY` | *(from Vapi dashboard)* | Authorized browser WebRTC calling |
| `VAPI_WEBHOOK_SECRET` | *(random secret)* | Validates `X-Vapi-Secret` on incoming Vapi webhooks |
| `VAPI_VOICE_PROVIDER`, `VAPI_VOICE_ID`, `VAPI_VOICE_MODEL`, `VAPI_VOICE_GENDER` | `azure`, `hi-IN-AaravNeural`, `eleven_flash_v2_5`, `auto` | Default TTS settings when publishing agents |
| `FRONTEND_URL` | `http://localhost:5173` | Allowed CORS origin |
| `BACKEND_URL` | `http://localhost:8000` (or public `https://...` tunnel) | Base URL registered in Vapi for webhook callbacks |
| `EMAIL_PROVIDER`, `EMAIL_API_KEY` | `""` | Email provider config (Phase 7) |
| `ENCRYPTION_KEY` | *(base64 32-byte key)* | Application-layer key for integration credentials |

---

## Setup & Running Locally

### Option A: Docker Compose
```bash
cp .env.example .env
# Fill in Vapi keys and secrets in .env

docker-compose up --build

# First-time migrations
docker-compose exec backend alembic upgrade head

# Optional: seed demo clinic (City Clinic -> demo@cityclinic.in / Demo@1234)
docker-compose exec backend python -m app.scripts.seed_clinic
```

### Option B: Local Development (Without Docker for App)

**1. Backend (FastAPI + PostgreSQL 16):**
```bash
cd backend
python -m venv venv
# Windows: .\venv\Scripts\activate
# Linux/macOS: source venv/bin/activate
pip install -r requirements.txt

alembic upgrade head
python -m app.scripts.seed_clinic         # Optional: City Clinic demo
# or: python -m app.scripts.seed_satya_clinic  # Optional: split-shift clinic seed

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**2. Frontend (Vite + React):**
```bash
cd frontend
npm install
npm run dev
```

**Local URLs:**
- **Public Patient Voice Portal**: `http://localhost:5173/`
- **Login (Clinic / Superadmin)**: `http://localhost:5173/login`
- **Swagger API Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health`

---

## Vapi Webhook Tunnel Workflow (Local Dev)

Because Vapi's cloud servers call your backend over HTTPS for live tool calls (`check_availability`, `create_appointment`, etc.):
1. Expose port `8000` over HTTPS (e.g., `ngrok http 8000`).
2. Update `BACKEND_URL=https://<your-tunnel-url>` in `.env` and restart `uvicorn`.
3. Re-sync your assistant(s) so Vapi updates the stored `serverUrl` and tool URLs:
   - **Clinic Dashboard**: `/agents` → **Publish to Vapi**, or
   - **Superadmin Console**: `/superadmin` → **Voice & Webhook** → verify `Webhook Reachable` and click **Sync**.

*(Tip: If an assistant fails with a technical problem message during a call, check `/superadmin` → **Voice & Webhook** first—an expired or stopped `ngrok` tunnel prevents Vapi from reaching `/api/v1/voice/vapi/webhook`.)*

---

## API Endpoint Reference

All API routes are mounted under `/api/v1` (except `GET /health`):

| Group | Key Endpoints | Auth |
|---|---|---|
| **Public** | `GET /public/clinics`, `POST /public/voice/session` | None |
| **Auth** | `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me` (`POST /auth/register` returns `403`) | JWT |
| **Superadmin** | `GET/POST /superadmin/clinics`, `PATCH/DELETE /superadmin/clinics/{id}`, `PATCH /superadmin/clinics/{id}/status`, `GET/POST/PATCH/DELETE /superadmin/plans`, `GET /superadmin/owners`, `PATCH /superadmin/owners/{id}/status`, `GET /superadmin/platform-status`, `POST /superadmin/clinics/{id}/sync-voice`, `POST /superadmin/sync-all-voices` | `SuperAdminUser` |
| **Tenants** | `GET/POST /tenants`, `GET/PATCH /tenants/current`, `GET/POST /tenants/current/members`, `PATCH /tenants/current/members/{id}` | JWT / `CurrentTenant` |
| **Business** | `GET/POST /business/profile`, `GET/POST /business/hours`, `GET/POST/DELETE /business/holidays` | `CurrentTenant` |
| **Staff & Services** | `GET/POST/PATCH/DELETE /staff`, `GET/POST /staff/{id}/schedules`, `GET/POST /staff/{id}/breaks`, `GET/POST /staff/{id}/leaves`, `POST /staff/{id}/services`, `GET/POST/PATCH/DELETE /services` | `CurrentTenant` |
| **Availability & Booking** | `POST /availability/search`, `POST/DELETE /availability/hold`, `GET/POST /appointments`, `GET /appointments/{id}`, `POST /appointments/{id}/{reschedule,cancel,confirm,complete,no-show}`, `GET/PATCH /customers` | `CurrentTenant` |
| **Agents, Voice & Calls** | `GET/POST/PATCH /agents`, `POST /agents/{id}/publish`, `POST /agents/{id}/test`, `POST /voice/browser/session`, `GET /calls`, `GET /calls/{id}`, `POST /calls/{id}/handoff` | `CurrentTenant` |
| **Vapi Webhook** | `POST /voice/vapi/webhook` | `X-Vapi-Secret` |
| **Analytics & Notifications** | `GET /analytics/{overview,calls,bookings}`, `GET /notifications`, `POST /notifications/test`, `GET /integrations`, `POST /integrations/email` | `CurrentTenant` |

---

## Testing & Build Verification

```bash
# Backend unit tests (Availability/Appointment engines & Vapi prompts/tools)
cd backend
pytest tests/test_phase2_engine.py tests/test_phase4_vapi.py -v

# Frontend TypeScript check & production bundle
cd frontend
npm run build
```

*(Note: `backend/tests/test_phase1.py` targets the early Phase-1 open registration flow before `POST /api/v1/auth/register` was locked down to Superadmin onboarding.)*

---

## Implementation Status & Known Roadmap

| Capability | Status | Notes |
|---|---|---|
| Multi-tenant Auth, RBAC & Superadmin Console | ✅ Implemented | Clinics, SaaS plans, owner access control, platform voice diagnostics |
| Clinic Config (Profile, Split Shifts, Holidays, Doctors, Services) | ✅ Implemented | Multi-window weekday hours, breaks, leaves, service mapping |
| Availability & Atomic Appointment Engine | ✅ Implemented | PostgreSQL `btree_gist` overlap exclusion, slot holds, audit trail |
| Vapi Voice AI, Tool Calling & Browser Calling | ✅ Implemented | Hindi/English prompt lock, 10 tools, webhooks, transcripts, caller tune |
| Clinic Dashboard & Analytics | ✅ Implemented | Schedule overview, appointments, patients, call history, revenue/conversion stats |
| External Email Delivery | 🔜 Planned | `NotificationService` currently records DB notification logs (`Notification`) without dispatching via SMTP/Resend yet |
| Runtime SaaS Quota Enforcement | 🔜 Planned | `SaasPlan` stores `max_doctors`, `max_agents`, and `max_monthly_calls`; runtime enforcement on creation/calls is pending |
