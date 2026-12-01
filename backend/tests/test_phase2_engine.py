"""
Phase 2 — Appointment Engine unit tests.
Tests slot generation, conflict detection, and atomic booking.
No DB needed — logic tested via pure Python where possible.
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pytest


# ── TimeSlot overlap tests ────────────────────────────────────────────────────

def make_slot(h_start: int, h_end: int, tz_str: str = "Asia/Kolkata"):
    tz = ZoneInfo(tz_str)
    d = date(2026, 12, 1)
    return datetime(d.year, d.month, d.day, h_start, 0, tzinfo=tz), \
           datetime(d.year, d.month, d.day, h_end, 0, tzinfo=tz)


def test_slot_no_overlap():
    from app.services.availability_engine import TimeSlot
    s1 = TimeSlot(*make_slot(9, 10))
    bs, be = make_slot(10, 11)
    assert not s1.overlaps(bs, be)


def test_slot_overlap_full():
    from app.services.availability_engine import TimeSlot
    s1 = TimeSlot(*make_slot(9, 11))
    bs, be = make_slot(10, 12)
    assert s1.overlaps(bs, be)


def test_slot_overlap_contained():
    from app.services.availability_engine import TimeSlot
    s1 = TimeSlot(*make_slot(9, 11))
    bs, be = make_slot(9, 10)
    assert s1.overlaps(bs, be)


def test_slot_overlap_adjacent_no_overlap():
    """Adjacent slots (end == next start) should NOT overlap."""
    from app.services.availability_engine import TimeSlot
    s1 = TimeSlot(*make_slot(9, 10))
    bs, be = make_slot(10, 11)
    # end of s1 == start of blocked → no overlap [)
    assert not s1.overlaps(bs, be)


# ── Time parsing test ─────────────────────────────────────────────────────────

def test_parse_time_on_date():
    from app.services.availability_engine import AvailabilityEngine
    tz = ZoneInfo("Asia/Kolkata")
    d = date(2026, 12, 1)
    dt = AvailabilityEngine._parse_time_on_date("09:30", d, tz)
    assert dt.hour == 9
    assert dt.minute == 30
    assert dt.tzinfo == tz


# ── Booking reference generation ──────────────────────────────────────────────

def test_booking_reference_format():
    from app.services.appointment_engine import _gen_reference
    for _ in range(20):
        ref = _gen_reference()
        assert ref.startswith("APT")
        assert len(ref) == 9
        assert ref[3:].isdigit()


# ── BookingError is retryable on conflict ─────────────────────────────────────

def test_booking_error_slot_conflict_is_retryable():
    from app.services.appointment_engine import BookingError
    err = BookingError("SLOT_CONFLICT", "Taken", retryable=True)
    assert err.retryable is True
    assert err.code == "SLOT_CONFLICT"


def test_booking_error_not_found_not_retryable():
    from app.services.appointment_engine import BookingError
    err = BookingError("NOT_FOUND", "Missing")
    assert err.retryable is False


# ── AvailabilityError ─────────────────────────────────────────────────────────

def test_availability_error():
    from app.services.availability_engine import AvailabilityError
    err = AvailabilityError("HOLIDAY", "Closed")
    assert err.code == "HOLIDAY"
    assert str(err) == "Closed"


@pytest.mark.asyncio
async def test_split_shift_business_hours_and_staff_slots():
    """Verify AvailabilityEngine handles multiple BusinessHours rows (split shifts) per weekday."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock
    from app.models.business import BusinessHours
    from app.models.staff import Service, Staff, StaffSchedule, StaffType, ServiceCategory
    from app.services.availability_engine import AvailabilityEngine

    tenant_id = uuid.uuid4()
    svc_id = uuid.uuid4()
    staff_id = uuid.uuid4()
    service = Service(
        id=svc_id, tenant_id=tenant_id, name="General Consultation",
        duration_minutes=30, buffer_minutes=0, category=ServiceCategory.consultation, is_active=True,
    )
    staff = Staff(
        id=staff_id, tenant_id=tenant_id, name="Dr. Satyendra Sharma",
        staff_type=StaffType.doctor, is_active=True,
    )
    bh_morning = BusinessHours(tenant_id=tenant_id, weekday=0, opens_at="10:00", closes_at="11:00", is_closed=False)
    bh_afternoon = BusinessHours(tenant_id=tenant_id, weekday=0, opens_at="16:00", closes_at="17:00", is_closed=False)
    sched = StaffSchedule(tenant_id=tenant_id, staff_id=staff_id, weekday=0, start_time="10:00", end_time="17:30")

    def make_result(scalar=None, scalars_list=None):
        res = MagicMock()
        res.scalar_one_or_none.return_value = scalar
        sc = MagicMock()
        sc.all.return_value = scalars_list if scalars_list is not None else []
        res.scalars.return_value = sc
        return res

    db = AsyncMock()
    db.execute.side_effect = [
        make_result(scalar=service),                  # _get_service
        make_result(scalar=staff),                    # _resolve_staff (load staff)
        make_result(scalar=None),                     # _resolve_staff (check StaffService mappings)
        make_result(scalars_list=[bh_morning, bh_afternoon]),  # _check_business_hours
        make_result(scalar=None),                     # _check_holiday
        make_result(scalars_list=[sched]),            # StaffSchedule
        make_result(scalars_list=[]),                 # StaffBreak
        make_result(scalar=None),                     # StaffLeave
        make_result(scalars_list=[]),                 # Appointment
        make_result(scalars_list=[]),                 # AppointmentHold
    ]

    engine = AvailabilityEngine(db)
    # Use a future Monday (2027-01-04 is a Monday)
    out = await engine.get_available_slots(tenant_id, svc_id, date(2027, 1, 4), staff_id=staff_id)
    starts = [s["start"][11:16] for s in out["available_slots"]]
    assert starts == ["10:00", "10:30", "16:00", "16:30"]
