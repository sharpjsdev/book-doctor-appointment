"""
Vapi Tool Registry & Server-side Tool Executor.

Security rules:
- NEVER accept tenant_id from LLM tool arguments.
- tenant_id is ALWAYS passed from server-side call/assistant resolution.
- Never expose sensitive doctor fields (e.g., registration_number).
- All availability & booking logic delegates to AvailabilityEngine / AppointmentEngine.
"""
import difflib
import json
import logging
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentSource, AppointmentStatus, Customer
from app.models.business import BusinessHours, BusinessProfile
from app.models.staff import Service, Staff
from app.models.tenant import Tenant, TenantSettings
from app.services.appointment_engine import AppointmentEngine, BookingError
from app.services.availability_engine import AvailabilityEngine, AvailabilityError

logger = logging.getLogger(__name__)


# ── Tool JSON Schemas (sent to Vapi when creating/updating assistant) ─────────

def get_vapi_tool_definitions(server_url: str, server_secret: str = "") -> list[dict[str, Any]]:
    """Return Vapi 'function' tool definitions pointing to our webhook."""
    tools_spec = [
        {
            "name": "get_business_info",
            "description": "Get clinic name, address, phone, opening hours, and booking/cancellation policies.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "get_services",
            "description": "Get the list of available consultation types, services, fees, and duration in minutes.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "get_staff_or_doctors",
            "description": "Get the list of active doctors/staff and their specializations.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "check_availability",
            "description": "Check real-time available appointment slots for a service and optional doctor on a date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "description": "Exact service_id UUID returned by get_services",
                    },
                    "staff_id": {
                        "type": "string",
                        "description": "Optional doctor/staff UUID returned by get_staff_or_doctors",
                    },
                    "date": {
                        "type": "string",
                        "description": "Requested date in YYYY-MM-DD format",
                    },
                },
                "required": ["service_id", "date"],
                "additionalProperties": False,
            },
        },
        {
            "name": "create_appointment",
            "description": "Book an appointment after explicit patient confirmation of service, doctor, date, time, name, and phone.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {"type": "string", "description": "Service UUID"},
                    "staff_id": {"type": "string", "description": "Doctor/staff UUID"},
                    "starts_at": {"type": "string", "description": "ISO-8601 start timestamp from check_availability"},
                    "ends_at": {"type": "string", "description": "ISO-8601 end timestamp from check_availability"},
                    "customer_name": {"type": "string", "description": "Patient full name"},
                    "customer_phone": {"type": "string", "description": "Patient phone number"},
                    "notes": {"type": "string", "description": "Optional note (e.g., new/existing patient)"},
                },
                "required": ["service_id", "starts_at", "ends_at", "customer_name", "customer_phone"],
                "additionalProperties": False,
            },
        },
        {
            "name": "get_customer_appointments",
            "description": "Look up upcoming appointments for a patient by their verified phone number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_phone": {"type": "string", "description": "Patient phone number"},
                },
                "required": ["customer_phone"],
                "additionalProperties": False,
            },
        },
        {
            "name": "reschedule_appointment",
            "description": "Reschedule an existing appointment to a new confirmed slot.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "string", "description": "Appointment UUID"},
                    "new_starts_at": {"type": "string", "description": "New ISO-8601 start timestamp"},
                    "new_ends_at": {"type": "string", "description": "New ISO-8601 end timestamp"},
                },
                "required": ["appointment_id", "new_starts_at", "new_ends_at"],
                "additionalProperties": False,
            },
        },
        {
            "name": "cancel_appointment",
            "description": "Cancel an existing appointment after patient confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "string", "description": "Appointment UUID"},
                    "reason": {"type": "string", "description": "Optional cancellation reason"},
                },
                "required": ["appointment_id"],
                "additionalProperties": False,
            },
        },
        {
            "name": "verify_phone_number",
            "description": "Parse and validate a spoken 10-digit Indian mobile number (supports 'double 6', 'triple 9', Hindi digits, +91 prefix, spaces). Always call this before rejecting a caller's mobile number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "raw_phone": {
                        "type": "string",
                        "description": "Exact phone number string or spoken digit phrase from caller (combine chunks if spoken across turns)",
                    },
                },
                "required": ["raw_phone"],
                "additionalProperties": False,
            },
        },
        {
            "name": "request_human_handoff",
            "description": "Escalate or transfer the call to a human receptionist/staff member.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "Reason for human handoff"},
                    "is_emergency": {"type": "boolean", "description": "True if medical emergency"},
                },
                "required": ["reason"],
                "additionalProperties": False,
            },
        },
    ]

    server_obj: dict[str, Any] = {"url": server_url}
    if server_secret:
        server_obj["secret"] = server_secret

    return [
        {
            "type": "function",
            "function": spec,
            "server": dict(server_obj),
        }
        for spec in tools_spec
    ]


# ── Tool Execution Dispatcher ─────────────────────────────────────────────────

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

_DIGIT_WORDS: dict[str, str] = {
    "0": "0", "zero": "0", "oh": "0", "shunya": "0", "शून्य": "0",
    "1": "1", "one": "1", "ek": "1", "एक": "1",
    "2": "2", "two": "2", "do": "2", "दो": "2",
    "3": "3", "three": "3", "teen": "3", "तीन": "3",
    "4": "4", "four": "4", "char": "4", "चार": "4",
    "5": "5", "five": "5", "panch": "5", "paanch": "5", "पांच": "5", "पाँच": "5",
    "6": "6", "six": "6", "chhe": "6", "che": "6", "छह": "6", "छे": "6",
    "7": "7", "seven": "7", "saat": "7", "सात": "7",
    "8": "8", "eight": "8", "aath": "8", "आठ": "8",
    "9": "9", "nine": "9", "nau": "9", "नौ": "9",
}
_DEVANAGARI_TRANS = str.maketrans("०१२३४५६७८९", "0123456789")


_EN_DIGIT_NAMES = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}
_HI_DIGIT_NAMES = {"0": "शून्य", "1": "एक", "2": "दो", "3": "तीन", "4": "चार", "5": "पांच", "6": "छह", "7": "सात", "8": "आठ", "9": "नौ"}
_HI_LATIN_LETTERS = {
    "A": "ए", "B": "बी", "C": "सी", "D": "डी", "E": "ई", "F": "एफ", "G": "जी", "H": "एच",
    "I": "आई", "J": "जे", "K": "के", "L": "एल", "M": "एम", "N": "एन", "O": "ओ", "P": "पी",
    "Q": "क्यू", "R": "आर", "S": "एस", "T": "टी", "U": "यू", "V": "वी", "W": "डब्ल्यू",
    "X": "एक्स", "Y": "वाई", "Z": "ज़ेड",
}


def _spell_spoken(value: str, lang: str = "en") -> str:
    dmap = _HI_DIGIT_NAMES if lang == "hi" else _EN_DIGIT_NAMES
    out: list[str] = []
    for ch in value.upper():
        if ch in dmap:
            out.append(dmap[ch])
        elif lang == "hi" and ch in _HI_LATIN_LETTERS:
            out.append(_HI_LATIN_LETTERS[ch])
        elif ch.isalnum():
            out.append(ch)
    return " ".join(out)


def normalize_spoken_phone(raw_phone: str) -> dict[str, Any]:
    """
    Parse spoken Indian mobile numbers including 'double'/'triple',
    Devanagari numerals, Hindi/English digit words, spaces, hyphens, and +91/0 prefixes.
    """
    text = (raw_phone or "").translate(_DEVANAGARI_TRANS).lower()
    # Keep alphanumeric + Devanagari word tokens separated cleanly
    tokens = re.findall(r"[a-z]+|\d+|[\u0900-\u097f]+", text)

    digits_parts: list[str] = []
    repeat = 1
    for tok in tokens:
        if tok in ("double", "डबल"):
            repeat = 2
            continue
        if tok in ("triple", "ट्रिपल"):
            repeat = 3
            continue

        if tok in _DIGIT_WORDS:
            digits_parts.append(_DIGIT_WORDS[tok] * repeat)
            repeat = 1
        elif tok.isdigit():
            if repeat > 1:
                digits_parts.append((tok[0] * repeat) + tok[1:])
                repeat = 1
            else:
                digits_parts.append(tok)
        else:
            repeat = 1

    digits = "".join(digits_parts)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]

    is_valid = len(digits) == 10
    grouped = f"{digits[:5]} {digits[5:]}" if is_valid else digits
    spoken_en = (
        f"{_spell_spoken(digits[:5], 'en')}, {_spell_spoken(digits[5:], 'en')}"
        if is_valid
        else _spell_spoken(digits, "en")
    )
    spoken_hi = (
        f"{_spell_spoken(digits[:5], 'hi')}, {_spell_spoken(digits[5:], 'hi')}"
        if is_valid
        else _spell_spoken(digits, "hi")
    )
    return {
        "valid": is_valid,
        "normalized_phone": digits,
        "grouped_phone": grouped,
        "spoken_words_en": spoken_en,
        "spoken_words_hi": spoken_hi,
        "digit_count": len(digits),
    }


class VapiToolExecutor:
    """Executes Vapi tool calls strictly scoped to a resolved `tenant_id`."""

    def __init__(self, db: AsyncSession, tenant: Tenant, call_session_id: uuid.UUID | None = None):
        self.db = db
        self.tenant = tenant
        self.tenant_id = tenant.id
        self.call_session_id = call_session_id

    async def execute(self, tool_name: str, args: dict[str, Any]) -> str:
        """Execute tool and return JSON-serialized string result for Vapi."""
        handlers = {
            "get_business_info": self._get_business_info,
            "get_services": self._get_services,
            "get_staff_or_doctors": self._get_staff_or_doctors,
            "check_availability": self._check_availability,
            "create_appointment": self._create_appointment,
            "get_customer_appointments": self._get_customer_appointments,
            "reschedule_appointment": self._reschedule_appointment,
            "cancel_appointment": self._cancel_appointment,
            "verify_phone_number": self._verify_phone_number,
            "request_human_handoff": self._request_human_handoff,
        }
        handler = handlers.get(tool_name)
        if not handler:
            return json.dumps({"success": False, "error": f"Unknown tool: {tool_name}"})

        try:
            result = await handler(args or {})
            return json.dumps(result, default=str)
        except Exception:
            logger.exception("Vapi tool '%s' failed with unexpected error", tool_name)
            # Never leak internal stack traces or DB details to the LLM/caller
            return json.dumps({
                "success": False,
                "error": "Unable to complete request right now. Please offer human handoff if this persists.",
            })

    async def _get_business_info(self, _args: dict) -> dict:
        prof_res = await self.db.execute(
            select(BusinessProfile).where(BusinessProfile.tenant_id == self.tenant_id)
        )
        profile = prof_res.scalar_one_or_none()

        hrs_res = await self.db.execute(
            select(BusinessHours)
            .where(BusinessHours.tenant_id == self.tenant_id)
            .order_by(BusinessHours.weekday, BusinessHours.opens_at)
        )
        hours = [
            {
                "day": WEEKDAY_NAMES[h.weekday],
                "is_closed": h.is_closed,
                "opens_at": h.opens_at,
                "closes_at": h.closes_at,
            }
            for h in hrs_res.scalars().all()
        ]

        set_res = await self.db.execute(
            select(TenantSettings).where(TenantSettings.tenant_id == self.tenant_id)
        )
        t_settings = set_res.scalar_one_or_none()

        now_ist = datetime.now(tz=ZoneInfo(self.tenant.timezone))

        return {
            "success": True,
            "current_date_ist": now_ist.date().isoformat(),
            "current_time_ist": now_ist.strftime("%H:%M"),
            "business_name": profile.display_name if profile else self.tenant.name,
            "business_type": self.tenant.business_type,
            "phone": profile.phone if profile else None,
            "address": profile.address if profile else None,
            "city": profile.city if profile else None,
            "timezone": self.tenant.timezone,
            "hours": hours,
            "booking_rules": t_settings.booking_rules if t_settings else {},
        }

    async def _get_services(self, _args: dict) -> dict:
        res = await self.db.execute(
            select(Service).where(
                Service.tenant_id == self.tenant_id,
                Service.is_active == True,
            )
        )
        services = [
            {
                "service_id": str(s.id),
                "name": s.name,
                "description": s.description,
                "price_inr": float(s.price) if s.price is not None else None,
                "duration_minutes": s.duration_minutes,
                "category": s.category.value if hasattr(s.category, "value") else str(s.category),
            }
            for s in res.scalars().all()
        ]
        return {"success": True, "services": services}

    async def _get_staff_or_doctors(self, _args: dict) -> dict:
        res = await self.db.execute(
            select(Staff).where(
                Staff.tenant_id == self.tenant_id,
                Staff.is_active == True,
            )
        )
        # Never expose registration_number or private email
        staff_list = [
            {
                "staff_id": str(s.id),
                "name": s.name,
                "staff_type": s.staff_type.value if hasattr(s.staff_type, "value") else str(s.staff_type),
                "specialization": s.specialization,
            }
            for s in res.scalars().all()
        ]
        payload: dict[str, Any] = {
            "success": True,
            "doctor_count": len(staff_list),
            "single_doctor": len(staff_list) == 1,
            "staff": staff_list,
        }
        if len(staff_list) == 1:
            sole_name = staff_list[0]["name"]
            payload["instruction"] = (
                f"This clinic has ONLY ONE doctor ({sole_name}). "
                f"Do NOT ask the caller to choose a doctor — tell them directly that appointments are with {sole_name} "
                f"and proceed immediately with slots and booking."
            )
        return payload

    async def _resolve_service_id(self, raw_value: str | None) -> uuid.UUID | None:
        """Accept exact service UUID or fallback to case-insensitive name match."""
        if not raw_value:
            return None
        val = str(raw_value).strip()
        try:
            return uuid.UUID(val)
        except ValueError:
            res = await self.db.execute(
                select(Service).where(
                    Service.tenant_id == self.tenant_id,
                    Service.is_active == True,
                )
            )
            services = res.scalars().all()
            val_low = val.lower()
            for s in services:
                if s.name.lower() == val_low or val_low in s.name.lower():
                    return s.id
            return services[0].id if len(services) == 1 else None

    async def _resolve_staff(self, raw_value: str | None) -> tuple[Staff | None, dict[str, Any] | None]:
        """
        Resolve a doctor by UUID, substring, or fuzzy phonetic similarity.
        Returns (matched_staff, error_payload).
        """
        if not raw_value:
            return None, None
        val = str(raw_value).strip()
        res = await self.db.execute(
            select(Staff).where(
                Staff.tenant_id == self.tenant_id,
                Staff.is_active == True,
            )
        )
        all_staff = list(res.scalars().all())
        available_names = [f"{s.name} ({s.specialization or 'General'})" for s in all_staff]

        try:
            staff_uuid = uuid.UUID(val)
            matched = next((s for s in all_staff if s.id == staff_uuid), None)
            if matched:
                return matched, None
            return None, {
                "success": False,
                "code": "DOCTOR_NOT_FOUND",
                "error": f"Doctor not found. Available doctors are: {', '.join(available_names)}.",
                "available_doctors": [{"staff_id": str(s.id), "name": s.name, "specialization": s.specialization} for s in all_staff],
            }
        except ValueError:
            pass

        val_clean = val.lower().replace("dr.", "").replace("doctor", "").strip()
        # 1. Exact or substring matches
        exact_or_sub = [
            s for s in all_staff
            if s.name.lower() == val.lower()
            or (val_clean and val_clean in s.name.lower().replace("dr.", "").strip())
        ]
        if len(exact_or_sub) == 1:
            return exact_or_sub[0], None
        if len(exact_or_sub) > 1:
            names = [s.name for s in exact_or_sub]
            return None, {
                "success": False,
                "code": "AMBIGUOUS_DOCTOR",
                "error": f"'{raw_value}' matches multiple doctors: {', '.join(names)}. Politely tell the caller these exact names and ask which doctor they want.",
                "matching_doctors": [{"staff_id": str(s.id), "name": s.name, "specialization": s.specialization} for s in exact_or_sub],
            }

        # 2. Fuzzy similarity for STT misspellings (e.g. "Satya Sharma", "Satyandra", "Priya Sarnu")
        scored: list[tuple[float, Staff]] = []
        val_tokens = val_clean.split()
        for s in all_staff:
            st_clean = s.name.lower().replace("dr.", "").strip()
            st_tokens = st_clean.split()
            full_ratio = difflib.SequenceMatcher(None, val_clean, st_clean).ratio()
            # Average best match for each spoken token so shared last names ("Sharma") don't mask first-name match
            if val_tokens and st_tokens:
                tok_scores = [
                    max(difflib.SequenceMatcher(None, vt, st_tok).ratio() for st_tok in st_tokens)
                    for vt in val_tokens
                ]
                tok_avg = sum(tok_scores) / len(tok_scores)
                ratio = 0.5 * full_ratio + 0.5 * tok_avg
            else:
                ratio = full_ratio
            scored.append((ratio, s))
        scored.sort(key=lambda x: x[0], reverse=True)

        if scored and scored[0][0] >= 0.65:
            # Check if top two are very close to each other
            if len(scored) > 1 and abs(scored[0][0] - scored[1][0]) < 0.08:
                cands = [scored[0][1].name, scored[1][1].name]
                return None, {
                    "success": False,
                    "code": "AMBIGUOUS_DOCTOR",
                    "error": f"Did the caller mean {' or '.join(cands)}? Politely clarify using the exact doctor names.",
                    "available_doctors": [{"staff_id": str(s.id), "name": s.name, "specialization": s.specialization} for s in all_staff],
                }
            return scored[0][1], None

        return None, {
            "success": False,
            "code": "DOCTOR_NOT_FOUND",
            "error": f"No doctor named '{raw_value}' at this clinic. Tell the caller the available doctors are: {', '.join(available_names)}.",
            "available_doctors": [{"staff_id": str(s.id), "name": s.name, "specialization": s.specialization} for s in all_staff],
        }

    async def _check_availability(self, args: dict) -> dict:
        service_id = await self._resolve_service_id(args.get("service_id"))
        if not service_id:
            return {"success": False, "error": "Invalid or missing service_id. Call get_services first."}

        staff_obj, staff_err = await self._resolve_staff(args.get("staff_id"))
        if staff_err:
            return staff_err
        if not staff_obj:
            sole_res = await self.db.execute(
                select(Staff).where(Staff.tenant_id == self.tenant_id, Staff.is_active == True)
            )
            active_docs = list(sole_res.scalars().all())
            if len(active_docs) == 1:
                staff_obj = active_docs[0]
        staff_id = staff_obj.id if staff_obj else None

        try:
            req_date = date.fromisoformat(str(args["date"]).strip())
        except (KeyError, ValueError):
            return {"success": False, "error": "Invalid date (expected YYYY-MM-DD)."}

        tz_str = self.tenant.timezone or "Asia/Kolkata"
        today_ist = datetime.now(tz=ZoneInfo(tz_str)).date()
        adjusted_note: str | None = None

        # Guard against LLM hallucinating a past year or past date
        if req_date.year < today_ist.year:
            try:
                adjusted = req_date.replace(year=today_ist.year)
                if adjusted < today_ist:
                    adjusted = req_date.replace(year=today_ist.year + 1)
                adjusted_note = f"Adjusted past date {req_date.isoformat()} to {adjusted.isoformat()}. Today is {today_ist.isoformat()}."
                req_date = adjusted
            except ValueError:
                pass
        elif req_date < today_ist and (today_ist - req_date).days > 14:
            # e.g., today is 2026-11-27 and caller/LLM sent 2026-01-05 -> roll forward to 2027-01-05
            try:
                adjusted = req_date.replace(year=today_ist.year + 1)
                adjusted_note = f"Requested date {req_date.isoformat()} was in the past (today is {today_ist.isoformat()}). Checked {adjusted.isoformat()} instead."
                req_date = adjusted
            except ValueError:
                pass

        engine = AvailabilityEngine(self.db)
        try:
            res = await engine.get_available_slots(
                tenant_id=self.tenant_id,
                service_id=service_id,
                requested_date=req_date,
                staff_id=staff_id,
                timezone_str=tz_str,
            )
            res["today_date_ist"] = today_ist.isoformat()
            if staff_obj:
                res["doctor_name"] = staff_obj.name
            if adjusted_note:
                res["note"] = adjusted_note
            if res.get("total_slots", 0) > 0:
                if req_date > today_ist + timedelta(days=30):
                    # Also include nearest slots from today in case LLM meant this month
                    nearest = await self._find_next_available(engine, service_id, staff_id, today_ist - timedelta(days=1))
                    if nearest:
                        res["earliest_available_from_today"] = nearest
                return res

            # 0 slots on requested date — look ahead from max(req_date, today_ist)
            scan_start = max(req_date, today_ist - timedelta(days=1))
            next_info = await self._find_next_available(engine, service_id, staff_id, scan_start)
            res["message"] = "No slots available on the requested date."
            if next_info:
                res.update(next_info)
            return res
        except AvailabilityError as e:
            scan_start = max(req_date, today_ist - timedelta(days=1))
            next_info = await self._find_next_available(engine, service_id, staff_id, scan_start)
            err_res: dict[str, Any] = {
                "success": False,
                "code": e.code,
                "error": e.message,
                "today_date_ist": today_ist.isoformat(),
            }
            if next_info:
                err_res.update(next_info)
            return err_res

    async def _find_next_available(
        self,
        engine: AvailabilityEngine,
        service_id: uuid.UUID,
        staff_id: uuid.UUID | None,
        from_date: date,
    ) -> dict[str, Any] | None:
        """Scan up to 14 days ahead to find the next date with open slots."""
        tz_str = self.tenant.timezone or "Asia/Kolkata"
        today_ist = datetime.now(tz=ZoneInfo(tz_str)).date()
        base_date = max(from_date, today_ist - timedelta(days=1))
        for offset in range(1, 15):
            candidate = base_date + timedelta(days=offset)
            try:
                res = await engine.get_available_slots(
                    tenant_id=self.tenant_id,
                    service_id=service_id,
                    requested_date=candidate,
                    staff_id=staff_id,
                    timezone_str=tz_str,
                )
                slots = res.get("available_slots") or []
                if slots:
                    return {
                        "next_available_date": candidate.isoformat(),
                        "next_available_day": WEEKDAY_NAMES[candidate.weekday()],
                        "next_available_slots": slots[:4],
                    }
            except AvailabilityError:
                continue
        return None

    async def _create_appointment(self, args: dict) -> dict:
        service_id = await self._resolve_service_id(args.get("service_id"))
        if not service_id:
            return {"success": False, "error": "Invalid or missing service_id."}

        staff_obj, staff_err = await self._resolve_staff(args.get("staff_id"))
        if staff_err:
            return staff_err
        if not staff_obj:
            sole_res = await self.db.execute(
                select(Staff).where(Staff.tenant_id == self.tenant_id, Staff.is_active == True)
            )
            active_docs = list(sole_res.scalars().all())
            if len(active_docs) == 1:
                staff_obj = active_docs[0]
        staff_id = staff_obj.id if staff_obj else None
        tz_str = self.tenant.timezone or "Asia/Kolkata"
        tz = ZoneInfo(tz_str)

        try:
            starts_at_raw = str(args["starts_at"]).strip()
            starts_at = datetime.fromisoformat(starts_at_raw)
            if starts_at.tzinfo is None:
                starts_at = starts_at.replace(tzinfo=tz)

            svc_res = await self.db.execute(
                select(Service).where(Service.id == service_id, Service.tenant_id == self.tenant_id)
            )
            service = svc_res.scalar_one_or_none()
            if not service:
                return {"success": False, "error": "Service not found."}

            if args.get("ends_at"):
                ends_at = datetime.fromisoformat(str(args["ends_at"]).strip())
                if ends_at.tzinfo is None:
                    ends_at = ends_at.replace(tzinfo=tz)
            else:
                ends_at = starts_at + timedelta(minutes=service.duration_minutes)

            customer_name = str(args["customer_name"]).strip()
            phone_check = normalize_spoken_phone(str(args["customer_phone"]))
            customer_phone = phone_check["normalized_phone"]
            if not customer_name or not customer_phone:
                return {"success": False, "error": "Patient name and phone number are required."}
            if not phone_check["valid"]:
                return {
                    "success": False,
                    "code": "INVALID_PHONE",
                    "digit_count": phone_check["digit_count"],
                    "digits_received": customer_phone,
                    "error": f"Received {phone_check['digit_count']} digit(s) ({customer_phone}). Please ask the caller for a valid 10-digit mobile number.",
                }
        except (KeyError, ValueError, TypeError) as exc:
            return {"success": False, "error": f"Missing or invalid booking fields: {exc}"}

        # If no staff_id provided, pick a qualified free doctor for this service
        if staff_id is None:
            avail_engine = AvailabilityEngine(self.db)
            try:
                candidates = await avail_engine._resolve_staff(self.tenant_id, service_id, None)
                if candidates:
                    # Prefer first candidate who actually has this slot available
                    day_slots = await avail_engine.get_available_slots(
                        tenant_id=self.tenant_id,
                        service_id=service_id,
                        requested_date=starts_at.astimezone(tz).date(),
                        timezone_str=tz_str,
                    )
                    if day_slots.get("total_slots", 0) > 0:
                        for cand in candidates:
                            cand_res = await avail_engine._get_staff_slots(
                                tenant_id=self.tenant_id,
                                staff=cand,
                                service=service,
                                requested_date=starts_at.astimezone(tz).date(),
                                tz=tz,
                            )
                            if any(abs((s.start - starts_at).total_seconds()) < 60 for s in cand_res):
                                staff_id = cand.id
                                break
                    if staff_id is None:
                        staff_id = candidates[0].id
            except AvailabilityError:
                pass

        engine = AppointmentEngine(self.db)
        customer = await engine.get_or_create_customer(
            tenant_id=self.tenant_id,
            full_name=customer_name,
            phone=customer_phone,
        )
        try:
            appt = await engine.create_appointment(
                tenant_id=self.tenant_id,
                customer_id=customer.id,
                service_id=service_id,
                staff_id=staff_id,
                starts_at=starts_at,
                ends_at=ends_at,
                source=AppointmentSource.voice,
                notes=args.get("notes"),
                actor_id=str(self.call_session_id) if self.call_session_id else "vapi",
            )
            status_val = appt.status.value if hasattr(appt.status, "value") else str(appt.status)
            return {
                "success": True,
                "appointment_id": str(appt.id),
                "booking_reference": appt.booking_reference,
                "booking_reference_spoken_en": _spell_spoken(appt.booking_reference, "en"),
                "booking_reference_spoken_hi": _spell_spoken(appt.booking_reference, "hi"),
                "status": status_val,
                "starts_at": appt.starts_at.isoformat(),
                "ends_at": appt.ends_at.isoformat(),
                "customer_name": customer.full_name,
                "customer_phone": customer.phone,
            }
        except BookingError as e:
            return {"success": False, "code": e.code, "error": e.message, "retryable": e.retryable}

    async def _get_customer_appointments(self, args: dict) -> dict:
        phone_info = normalize_spoken_phone(str(args.get("customer_phone") or ""))
        phone = phone_info["normalized_phone"] or (args.get("customer_phone") or "").strip()
        if not phone:
            return {"success": False, "error": "Customer phone number is required."}

        cust_res = await self.db.execute(
            select(Customer).where(
                Customer.tenant_id == self.tenant_id,
                Customer.phone == phone,
            )
        )
        customer = cust_res.scalar_one_or_none()
        if not customer:
            return {"success": True, "appointments": []}

        now = datetime.now(tz=ZoneInfo(self.tenant.timezone))
        appt_res = await self.db.execute(
            select(Appointment).where(
                Appointment.tenant_id == self.tenant_id,
                Appointment.customer_id == customer.id,
                Appointment.starts_at >= now,
                Appointment.status.in_([AppointmentStatus.pending, AppointmentStatus.confirmed]),
            ).order_by(Appointment.starts_at)
        )
        appts = [
            {
                "appointment_id": str(a.id),
                "booking_reference": a.booking_reference,
                "service_id": str(a.service_id),
                "staff_id": str(a.staff_id) if a.staff_id else None,
                "starts_at": a.starts_at.isoformat(),
                "ends_at": a.ends_at.isoformat(),
                "status": a.status.value if hasattr(a.status, "value") else str(a.status),
            }
            for a in appt_res.scalars().all()
        ]
        return {"success": True, "customer_name": customer.full_name, "appointments": appts}

    async def _reschedule_appointment(self, args: dict) -> dict:
        try:
            appt_id = uuid.UUID(args["appointment_id"])
            new_starts = datetime.fromisoformat(args["new_starts_at"])
            new_ends = datetime.fromisoformat(args["new_ends_at"])
        except (KeyError, ValueError):
            return {"success": False, "error": "Invalid appointment_id or timestamps."}

        engine = AppointmentEngine(self.db)
        try:
            appt = await engine.reschedule_appointment(
                tenant_id=self.tenant_id,
                appointment_id=appt_id,
                new_starts_at=new_starts,
                new_ends_at=new_ends,
                actor_id=str(self.call_session_id) if self.call_session_id else "vapi",
            )
            return {
                "success": True,
                "appointment_id": str(appt.id),
                "booking_reference": appt.booking_reference,
                "starts_at": appt.starts_at.isoformat(),
                "ends_at": appt.ends_at.isoformat(),
                "status": appt.status.value if hasattr(appt.status, "value") else str(appt.status),
            }
        except BookingError as e:
            return {"success": False, "code": e.code, "error": e.message, "retryable": e.retryable}

    async def _cancel_appointment(self, args: dict) -> dict:
        try:
            appt_id = uuid.UUID(args["appointment_id"])
        except (KeyError, ValueError):
            return {"success": False, "error": "Invalid appointment_id."}

        engine = AppointmentEngine(self.db)
        try:
            appt = await engine.cancel_appointment(
                tenant_id=self.tenant_id,
                appointment_id=appt_id,
                actor_id=str(self.call_session_id) if self.call_session_id else "vapi",
                reason=args.get("reason"),
            )
            return {
                "success": True,
                "appointment_id": str(appt.id),
                "booking_reference": appt.booking_reference,
                "status": appt.status.value if hasattr(appt.status, "value") else str(appt.status),
            }
        except BookingError as e:
            return {"success": False, "code": e.code, "error": e.message}

    async def _verify_phone_number(self, args: dict) -> dict:
        raw = str(args.get("raw_phone") or "")
        info = normalize_spoken_phone(raw)
        if info["valid"]:
            return {
                "success": True,
                **info,
                "instruction": (
                    f"Valid 10-digit number ({info['normalized_phone']}). "
                    f"In English Mode, read ONLY '{info['spoken_words_en']}'. "
                    f"In Hindi Mode, read ONLY '{info['spoken_words_hi']}'. "
                    "Never mix languages. Ask caller to confirm final booking."
                ),
            }
        missing = max(0, 10 - info["digit_count"])
        return {
            "success": True,
            **info,
            "missing_digits": missing,
            "instruction": (
                f"Only {info['digit_count']} digits extracted ({info['normalized_phone'] or 'none'}). "
                f"In English Mode read '{info['spoken_words_en']}' and ask for remaining {missing} digit(s); "
                f"in Hindi Mode read '{info['spoken_words_hi']}' and ask in pure Hindi for remaining {missing} digit(s)."
            ) if info["digit_count"] < 10 else (
                f"Extracted {info['digit_count']} digits ({info['normalized_phone']}), which is more than 10 digits. "
                "Politely ask caller to repeat their exact 10-digit mobile number."
            ),
        }

    async def _request_human_handoff(self, args: dict) -> dict:
        return {
            "success": True,
            "handoff_requested": True,
            "is_emergency": bool(args.get("is_emergency", False)),
            "reason": args.get("reason", "Caller requested human receptionist"),
            "message": "Human handoff logged. Inform the caller politely that a team member will assist them.",
        }
