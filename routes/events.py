"""
Event Management Routes
=======================
POST /events                  - Create event (organizer only)
GET  /events                  - List all approved events
GET  /events/{id}             - Get single event details
POST /cancel-event            - Organizer cancels their event
POST /events/{id}/complete    - Mark event as completed
"""

from fastapi import APIRouter, HTTPException, Depends, status, Query
from datetime import datetime, timezone
from typing import Optional

from database import get_db
from models.schemas import EventCreateRequest, EventOut, CancelEventRequest
from utils.auth import get_current_user, require_role
from utils.helpers import to_str_id, object_id, now_utc
from services.trust_score import compute_trust_score
from services.escrow import refund_all_bookings_for_event

router = APIRouter()


async def _enrich_event(event: dict, db) -> dict:
    """Add organizer name and trust score to event document."""
    event = to_str_id(event)
    organizer_id = event.get("organizer_id")
    if organizer_id:
        try:
            org = await db.users.find_one({"_id": object_id(organizer_id)})
            event["organizer_name"] = org["name"] if org else "Unknown"
            event["trust_score"]    = org.get("trust_score", 50.0) if org else 0.0
        except Exception:
            event["organizer_name"] = "Unknown"
            event["trust_score"]    = 0.0
    event.setdefault("report_count", 0)
    return event


@router.post("/events", status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: EventCreateRequest,
    current_user=Depends(require_role("organizer", "admin"))   # ← plain call
):
    """Create a new event. Organizers must be KYC verified."""
    db = get_db()

    if current_user["role"] == "organizer" and current_user.get("kyc_status") != "verified":
        raise HTTPException(
            status_code=403,
            detail="You must complete KYC verification before creating events."
        )

    event_date = payload.event_date
    if event_date.tzinfo is None:
        event_date = event_date.replace(tzinfo=timezone.utc)
    if event_date <= now_utc():
        raise HTTPException(status_code=400, detail="Event date must be in the future.")

    initial_status = "approved" if current_user["role"] == "admin" else "pending"

    event_doc = {
        "title":         payload.title,
        "description":   payload.description,
        "location":      payload.location,
        "event_date":    event_date,
        "ticket_price":  payload.ticket_price,
        "total_tickets": payload.total_tickets,
        "tickets_sold":  0,
        "status":        initial_status,
        "organizer_id":  str(current_user["_id"]),
        "report_count":  0,
        "created_at":    now_utc(),
    }

    result   = await db.events.insert_one(event_doc)
    created  = await db.events.find_one({"_id": result.inserted_id})
    enriched = await _enrich_event(created, db)

    return {**enriched, "message": f"Event created with status '{initial_status}'."}


@router.get("/events", response_model=list[EventOut])
async def list_events(
    status_filter: Optional[str] = Query(None, alias="status"),
    page:  int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    """List events. Defaults to approved events only."""
    db    = get_db()
    query = {"status": status_filter or "approved"}
    skip  = (page - 1) * limit

    cursor = db.events.find(query).sort("event_date", 1).skip(skip).limit(limit)
    events = await cursor.to_list(length=limit)

    return [await _enrich_event(e, db) for e in events]


@router.get("/events/{event_id}", response_model=EventOut)
async def get_event(event_id: str):
    """Get full details for a single event by ID."""
    db = get_db()
    try:
        oid = object_id(event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    return await _enrich_event(event, db)


@router.post("/cancel-event")
async def cancel_event(
    payload: CancelEventRequest,
    current_user=Depends(get_current_user)
):
    """Organizer or Admin cancels an event. Triggers full refund for all bookings."""
    db = get_db()
    try:
        oid = object_id(payload.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    is_owner = event["organizer_id"] == str(current_user["_id"])
    is_admin  = current_user["role"] == "admin"
    if not (is_owner or is_admin):
        raise HTTPException(status_code=403, detail="You are not authorized to cancel this event.")

    if event["status"] in ("cancelled", "completed"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel an event that is already '{event['status']}'."
        )

    await db.events.update_one(
        {"_id": oid},
        {"$set": {
            "status":        "cancelled",
            "cancel_reason": payload.reason,
            "cancelled_at":  now_utc(),
            "cancelled_by":  str(current_user["_id"]),
        }}
    )

    refund_summary = await refund_all_bookings_for_event(payload.event_id, event["event_date"])
    await compute_trust_score(event["organizer_id"])

    return {
        "message":        "Event cancelled successfully.",
        "event_id":       payload.event_id,
        "refund_summary": refund_summary,
    }


@router.post("/events/{event_id}/complete")
async def mark_event_completed(
    event_id: str,
    current_user=Depends(get_current_user)
):
    """Mark an event as completed. Releases all escrow payments to organizer."""
    from services.escrow import release_payment_to_organizer

    db = get_db()
    try:
        oid = object_id(event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    is_owner = event["organizer_id"] == str(current_user["_id"])
    is_admin  = current_user["role"] == "admin"
    if not (is_owner or is_admin):
        raise HTTPException(status_code=403, detail="Not authorized.")

    if event["status"] != "approved":
        raise HTTPException(
            status_code=400,
            detail=f"Only approved events can be marked completed. Current: {event['status']}"
        )

    await db.events.update_one(
        {"_id": oid},
        {"$set": {"status": "completed", "completed_at": now_utc()}}
    )

    released_count = await release_payment_to_organizer(event_id)
    new_score      = await compute_trust_score(event["organizer_id"])

    return {
        "message":               "Event marked as completed. Payments released.",
        "event_id":              event_id,
        "payments_released":     released_count,
        "organizer_trust_score": new_score,
    }
