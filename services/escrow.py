"""
Simulated Escrow Payment Service
=================================
In production this would integrate with Razorpay / Stripe.
Here we simulate the escrow lifecycle:

  User books → payment "in_escrow"
  Event completes → payment "released" to organizer
  User/Organizer cancels → payment "refunded" to user

Refund Rules:
  - Cancel > 48h before event  → 100% refund
  - Cancel 24–48h before event → 50% refund
  - Cancel < 24h before event  → No refund (0%)
  - Organizer cancels anytime  → 100% refund to all users
"""

from datetime import datetime, timezone, timedelta
from database import get_db
from utils.helpers import object_id, now_utc


# Refund windows (hours before event)
FULL_REFUND_HOURS    = 48
PARTIAL_REFUND_HOURS = 24
PARTIAL_REFUND_PCT   = 0.50  # 50%


def calculate_refund_amount(total_amount: float, event_date: datetime) -> tuple[float, str]:
    """
    Calculate refund amount based on how close the cancellation is to the event.
    Returns (refund_amount, refund_policy_applied).
    """
    now = now_utc()

    # Ensure event_date is timezone-aware
    if event_date.tzinfo is None:
        event_date = event_date.replace(tzinfo=timezone.utc)

    hours_until_event = (event_date - now).total_seconds() / 3600

    if hours_until_event >= FULL_REFUND_HOURS:
        return total_amount, "full_refund (>48h before event)"
    elif hours_until_event >= PARTIAL_REFUND_HOURS:
        return round(total_amount * PARTIAL_REFUND_PCT, 2), "partial_refund_50pct (24–48h before event)"
    else:
        return 0.0, "no_refund (<24h before event)"


async def process_payment_to_escrow(booking_id: str, amount: float) -> bool:
    """
    Simulate capturing payment and placing it in escrow.
    In production: call payment gateway, store transaction ID.
    """
    db  = get_db()
    oid = object_id(booking_id)
    result = await db.bookings.update_one(
        {"_id": oid},
        {"$set": {
            "payment_status":    "in_escrow",
            "escrow_amount":     amount,
            "payment_captured_at": now_utc(),
        }}
    )
    return result.modified_count > 0


async def release_payment_to_organizer(event_id: str) -> int:
    """
    After event completion, release all escrow payments to organizer.
    Returns number of bookings updated.
    """
    db = get_db()
    result = await db.bookings.update_many(
        {"event_id": event_id, "payment_status": "in_escrow", "booking_status": "confirmed"},
        {"$set": {
            "payment_status":  "released",
            "released_at":     now_utc(),
        }}
    )
    return result.modified_count


async def refund_booking(booking_id: str, event_date: datetime, force_full: bool = False) -> dict:
    """
    Process a refund for a single booking.
    force_full=True bypasses time-based rules (used when organizer cancels).
    Returns refund details dict.
    """
    db  = get_db()
    oid = object_id(booking_id)

    booking = await db.bookings.find_one({"_id": oid})
    if not booking:
        return {"success": False, "reason": "Booking not found"}

    if booking.get("payment_status") not in ("in_escrow",):
        return {"success": False, "reason": f"Payment already {booking.get('payment_status')}"}

    total_amount = booking.get("total_amount", 0.0)

    if force_full:
        refund_amount  = total_amount
        policy_applied = "full_refund (organizer cancelled)"
    else:
        refund_amount, policy_applied = calculate_refund_amount(total_amount, event_date)

    # Update booking with refund details
    await db.bookings.update_one(
        {"_id": oid},
        {"$set": {
            "booking_status": "cancelled",
            "payment_status": "refunded",
            "refund_amount":  refund_amount,
            "refund_policy":  policy_applied,
            "refunded_at":    now_utc(),
        }}
    )

    return {
        "success":        True,
        "booking_id":     booking_id,
        "total_charged":  total_amount,
        "refund_amount":  refund_amount,
        "policy_applied": policy_applied,
    }


async def refund_all_bookings_for_event(event_id: str, event_date: datetime) -> dict:
    """
    Refund all confirmed bookings for a cancelled event (organizer cancel).
    Returns summary of refunds processed.
    """
    db = get_db()
    bookings = await db.bookings.find(
        {"event_id": event_id, "booking_status": "confirmed"}
    ).to_list(length=None)

    results    = []
    total_refunded = 0.0

    for booking in bookings:
        bid    = str(booking["_id"])
        result = await refund_booking(bid, event_date, force_full=True)
        results.append(result)
        if result["success"]:
            total_refunded += result["refund_amount"]

    return {
        "bookings_refunded": len([r for r in results if r["success"]]),
        "total_refunded":    total_refunded,
        "details":           results,
    }
