"""
Booking Routes
==============
POST /book              - User books tickets for an event
GET  /bookings          - User views their bookings
POST /cancel-booking    - User cancels their own booking
"""

from fastapi import APIRouter, HTTPException, Depends, status

from database import get_db
from models.schemas import BookRequest, BookingOut, CancelBookingRequest
from utils.auth import get_current_user
from utils.helpers import to_str_id, object_id, now_utc
from services.escrow import process_payment_to_escrow, refund_booking

router = APIRouter()


@router.post("/book", status_code=status.HTTP_201_CREATED, response_model=BookingOut)
async def book_event(
    payload: BookRequest,
    current_user=Depends(get_current_user)
):
    """
    Book tickets for an approved event.
    - Validates ticket availability
    - Creates booking with payment in escrow
    - Updates tickets_sold counter atomically
    """
    db = get_db()
    try:
        event_oid = object_id(payload.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    if event["status"] != "approved":
        raise HTTPException(
            status_code=400,
            detail=f"This event is not available for booking (status: {event['status']})."
        )

    available = event["total_tickets"] - event["tickets_sold"]
    if payload.quantity > available:
        raise HTTPException(
            status_code=409,
            detail=f"Only {available} tickets available. You requested {payload.quantity}."
        )

    # Prevent organizer from booking their own event
    if event["organizer_id"] == str(current_user["_id"]):
        raise HTTPException(
            status_code=400, detail="Organizers cannot book their own events."
        )

    total_amount = round(event["ticket_price"] * payload.quantity, 2)

    booking_doc = {
        "event_id":       payload.event_id,
        "user_id":        str(current_user["_id"]),
        "quantity":       payload.quantity,
        "total_amount":   total_amount,
        "booking_status": "confirmed",
        "payment_status": "in_escrow",   # Payment held in escrow until event completes
        "booked_at":      now_utc(),
    }

    result  = await db.bookings.insert_one(booking_doc)
    booking_id = str(result.inserted_id)

    # Simulate payment capture → escrow
    await process_payment_to_escrow(booking_id, total_amount)

    # Atomically increment tickets_sold
    await db.events.update_one(
        {"_id": event_oid},
        {"$inc": {"tickets_sold": payload.quantity}}
    )

    created = await db.bookings.find_one({"_id": result.inserted_id})
    booking = to_str_id(created)
    booking["event_title"] = event.get("title")

    return booking


@router.get("/bookings", response_model=list[BookingOut])
async def get_my_bookings(current_user=Depends(get_current_user)):
    """Return all bookings for the authenticated user, newest first."""
    db = get_db()
    cursor = db.bookings.find(
        {"user_id": str(current_user["_id"])}
    ).sort("booked_at", -1)

    bookings = await cursor.to_list(length=100)
    result   = []

    for b in bookings:
        b = to_str_id(b)
        # Enrich with event title
        try:
            event = await db.events.find_one({"_id": object_id(b["event_id"])})
            b["event_title"] = event.get("title") if event else "N/A"
        except Exception:
            b["event_title"] = "N/A"
        result.append(b)

    return result


@router.post("/cancel-booking")
async def cancel_booking(
    payload: CancelBookingRequest,
    current_user=Depends(get_current_user)
):
    """
    Cancel a booking.
    - Computes refund based on time-before-event rules.
    - Updates booking and payment status accordingly.
    - Decrements tickets_sold on the event.
    """
    db = get_db()
    try:
        oid = object_id(payload.booking_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid booking ID.")

    booking = await db.bookings.find_one({"_id": oid})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found.")

    # Users can only cancel their own bookings
    if booking["user_id"] != str(current_user["_id"]) and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="You can only cancel your own bookings.")

    if booking["booking_status"] != "confirmed":
        raise HTTPException(
            status_code=400,
            detail=f"Booking is already '{booking['booking_status']}'."
        )

    # Fetch event for date-based refund calculation
    event = await db.events.find_one({"_id": object_id(booking["event_id"])})
    if not event:
        raise HTTPException(status_code=404, detail="Associated event not found.")

    if event["status"] in ("cancelled", "completed"):
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel a booking for a completed or cancelled event."
        )

    # Process refund via escrow service
    refund_result = await refund_booking(payload.booking_id, event["event_date"])

    # Free up tickets
    await db.events.update_one(
        {"_id": object_id(booking["event_id"])},
        {"$inc": {"tickets_sold": -booking["quantity"]}}
    )

    return {
        "message":      "Booking cancelled.",
        "refund_result": refund_result,
    }
