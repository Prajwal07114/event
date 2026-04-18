"""
Admin Moderation Routes
=======================
GET  /admin/events           - List all events (any status)
POST /admin/events/action    - Approve or reject a pending event
GET  /admin/events/flagged   - View events under review
GET  /admin/users            - List all users
GET  /admin/kyc/pending      - View pending KYC submissions
GET  /admin/dashboard        - Platform overview stats
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional

from database import get_db
from models.schemas import AdminEventAction
from utils.auth import require_role
from utils.helpers import to_str_id, object_id, now_utc
from services.trust_score import compute_trust_score

router = APIRouter()


@router.get("/events")
async def admin_list_events(
    status_filter: Optional[str] = Query(None, alias="status"),
    page:  int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    admin=Depends(require_role("admin"))           # ← plain call
):
    """Admin view of all events with optional status filter."""
    db    = get_db()
    query = {}
    if status_filter:
        query["status"] = status_filter

    skip   = (page - 1) * limit
    cursor = db.events.find(query).sort("created_at", -1).skip(skip).limit(limit)
    events = await cursor.to_list(length=limit)

    enriched = []
    for e in events:
        e = to_str_id(e)
        org = await db.users.find_one({"_id": object_id(e["organizer_id"])})
        e["organizer_name"]  = org["name"] if org else "Unknown"
        e["organizer_email"] = org.get("email", "") if org else ""
        e["organizer_kyc"]   = org.get("kyc_status", "unknown") if org else "unknown"
        enriched.append(e)

    total = await db.events.count_documents(query)
    return {"total": total, "page": page, "events": enriched}


@router.post("/events/action")
async def admin_event_action(
    payload: AdminEventAction,
    admin=Depends(require_role("admin"))           # ← plain call
):
    """Approve or reject a pending / under_review event."""
    if payload.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Action must be 'approve' or 'reject'.")

    db = get_db()
    try:
        oid = object_id(payload.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    if event["status"] not in ("pending", "under_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Event status is '{event['status']}'. Only 'pending' or 'under_review' events can be actioned."
        )

    new_status = "approved" if payload.action == "approve" else "cancelled"

    await db.events.update_one(
        {"_id": oid},
        {"$set": {
            "status":            new_status,
            "admin_reviewed_by": str(admin["_id"]),
            "admin_reviewed_at": now_utc(),
            "admin_note":        payload.note or "",
        }}
    )

    return {
        "message":    f"Event '{event['title']}' has been {new_status}.",
        "event_id":   payload.event_id,
        "new_status": new_status,
    }


@router.get("/events/flagged")
async def get_flagged_events(
    admin=Depends(require_role("admin"))           # ← plain call
):
    """Return all events currently under review due to fraud reports."""
    db     = get_db()
    events = await db.events.find({"status": "under_review"}).sort("flagged_at", -1).to_list(length=100)

    result = []
    for e in events:
        e = to_str_id(e)
        e["total_reports"] = await db.reports.count_documents({"event_id": e["id"]})
        result.append(e)

    return {"total": len(result), "flagged_events": result}


@router.get("/users")
async def admin_list_users(
    role:  Optional[str] = Query(None),
    page:  int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    admin=Depends(require_role("admin"))           # ← plain call
):
    """List all users with optional role filter."""
    db    = get_db()
    query = {}
    if role:
        query["role"] = role

    skip  = (page - 1) * limit
    users = await db.users.find(query, {"password": 0}).skip(skip).limit(limit).to_list(length=limit)
    total = await db.users.count_documents(query)

    return {"total": total, "users": [to_str_id(u) for u in users]}


@router.get("/kyc/pending")
async def get_pending_kyc(
    admin=Depends(require_role("admin"))           # ← plain call
):
    """Return all organizers with KYC status pending."""
    db    = get_db()
    users = await db.users.find(
        {"kyc_status": "pending"}, {"password": 0}
    ).sort("kyc_document.submitted_at", 1).to_list(length=100)

    return {"total": len(users), "pending_kyc": [to_str_id(u) for u in users]}


@router.get("/dashboard")
async def admin_dashboard(
    admin=Depends(require_role("admin"))           # ← plain call
):
    """Platform-wide overview stats for the admin dashboard."""
    db = get_db()

    total_users      = await db.users.count_documents({})
    total_organizers = await db.users.count_documents({"role": "organizer"})
    verified_orgs    = await db.users.count_documents({"kyc_status": "verified"})
    pending_kyc      = await db.users.count_documents({"kyc_status": "pending"})

    total_events     = await db.events.count_documents({})
    approved_events  = await db.events.count_documents({"status": "approved"})
    pending_events   = await db.events.count_documents({"status": "pending"})
    flagged_events   = await db.events.count_documents({"status": "under_review"})
    completed_events = await db.events.count_documents({"status": "completed"})

    total_bookings   = await db.bookings.count_documents({})
    total_reports    = await db.reports.count_documents({})
    open_reports     = await db.reports.count_documents({"status": "open"})

    pipeline = [
        {"$match": {"payment_status": "in_escrow"}},
        {"$group": {"_id": None, "total": {"$sum": "$total_amount"}}}
    ]
    escrow_result = await db.bookings.aggregate(pipeline).to_list(length=1)
    escrow_total  = escrow_result[0]["total"] if escrow_result else 0.0

    return {
        "users":    {"total": total_users, "organizers": total_organizers, "verified": verified_orgs, "pending_kyc": pending_kyc},
        "events":   {"total": total_events, "approved": approved_events, "pending": pending_events, "flagged": flagged_events, "completed": completed_events},
        "bookings": {"total": total_bookings, "escrow_amount": round(escrow_total, 2)},
        "reports":  {"total": total_reports, "open": open_reports},
    }
