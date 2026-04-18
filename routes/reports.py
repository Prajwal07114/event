"""
Fraud Reporting Routes
======================
POST /report-event     - User reports a suspicious event
GET  /reports/{event}  - View reports for an event (admin/organizer)
"""

from fastapi import APIRouter, HTTPException, Depends, status

from database import get_db
from models.schemas import ReportRequest
from utils.auth import get_current_user, require_role
from utils.helpers import to_str_id, object_id, now_utc
from services.trust_score import compute_trust_score

router = APIRouter()

REPORT_THRESHOLD = 3


@router.post("/report-event", status_code=status.HTTP_201_CREATED)
async def report_event(
    payload: ReportRequest,
    current_user=Depends(get_current_user)
):
    """File a fraud or misconduct report against an event."""
    db = get_db()
    try:
        event_oid = object_id(payload.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    if event["status"] in ("cancelled", "completed"):
        raise HTTPException(status_code=400, detail="Cannot report a cancelled or completed event.")

    existing_report = await db.reports.find_one({
        "event_id":    payload.event_id,
        "reporter_id": str(current_user["_id"]),
    })
    if existing_report:
        raise HTTPException(status_code=409, detail="You have already filed a report for this event.")

    if event["organizer_id"] == str(current_user["_id"]):
        raise HTTPException(status_code=400, detail="You cannot report your own event.")

    report_doc = {
        "event_id":    payload.event_id,
        "reporter_id": str(current_user["_id"]),
        "reason":      payload.reason,
        "report_type": payload.report_type,
        "status":      "open",
        "created_at":  now_utc(),
    }

    await db.reports.insert_one(report_doc)
    await db.events.update_one({"_id": event_oid}, {"$inc": {"report_count": 1}})

    event        = await db.events.find_one({"_id": event_oid})
    report_count = event.get("report_count", 0)

    flagged = False
    if report_count >= REPORT_THRESHOLD and event["status"] == "approved":
        await db.events.update_one(
            {"_id": event_oid},
            {"$set": {"status": "under_review", "flagged_at": now_utc()}}
        )
        flagged = True

    new_trust_score = await compute_trust_score(event["organizer_id"])

    return {
        "message":         "Report filed successfully.",
        "report_count":    report_count,
        "event_flagged":   flagged,
        "organizer_trust": new_trust_score,
        **({"warning": f"Event has been placed under review after {report_count} reports."} if flagged else {}),
    }


@router.get("/reports/{event_id}")
async def get_event_reports(
    event_id: str,
    admin=Depends(require_role("admin", "organizer"))   # ← plain call
):
    """View all reports for an event. Organizers see only their own events."""
    db = get_db()
    try:
        event_oid = object_id(event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid event ID.")

    event = await db.events.find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found.")

    if admin["role"] == "organizer" and event["organizer_id"] != str(admin["_id"]):
        raise HTTPException(status_code=403, detail="You can only view reports for your own events.")

    reports = await db.reports.find({"event_id": event_id}).sort("created_at", -1).to_list(length=200)

    return {
        "event_id":    event_id,
        "event_title": event.get("title"),
        "total":       len(reports),
        "reports":     [to_str_id(r) for r in reports],
    }
