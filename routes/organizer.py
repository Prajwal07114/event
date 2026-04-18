"""
Organizer KYC Routes
====================
POST /verify-organizer        - Organizer submits KYC documents
POST /verify-organizer/review - Admin approves or rejects KYC
GET  /verify-organizer/status - Check own KYC status
GET  /trust-score/{user_id}   - Get trust score breakdown (public)
"""

from fastapi import APIRouter, HTTPException, Depends, status

from database import get_db
from models.schemas import KYCSubmitRequest, KYCVerifyRequest, TrustScoreOut
from utils.auth import get_current_user, require_role
from utils.helpers import to_str_id, object_id, now_utc
from services.trust_score import compute_trust_score, get_trust_breakdown

router = APIRouter()


@router.post("/verify-organizer", status_code=status.HTTP_202_ACCEPTED)
async def submit_kyc(
    payload: KYCSubmitRequest,
    current_user=Depends(get_current_user)
):
    """Organizer submits KYC documents for admin review."""
    if current_user["role"] not in ("organizer", "admin"):
        raise HTTPException(status_code=403, detail="Only organizers can submit KYC documents.")

    if current_user.get("kyc_status") == "verified":
        raise HTTPException(status_code=400, detail="Your account is already KYC verified.")

    db = get_db()

    kyc_doc = {
        "document_type":   payload.document_type,
        "document_number": payload.document_number,
        "full_legal_name": payload.full_legal_name,
        "organization":    payload.organization,
        "submitted_at":    now_utc(),
        "status":          "pending",
    }

    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"kyc_status": "pending", "kyc_document": kyc_doc}}
    )

    return {"message": "KYC documents submitted successfully. Pending admin review.", "status": "pending"}


@router.post("/verify-organizer/review")
async def review_kyc(
    payload: KYCVerifyRequest,
    admin=Depends(require_role("admin"))          # ← plain call, no await
):
    """Admin approves or rejects an organizer's KYC."""
    db  = get_db()
    oid = object_id(payload.user_id)

    user = await db.users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if user.get("kyc_status") not in ("pending",):
        raise HTTPException(
            status_code=400,
            detail=f"KYC is currently '{user.get('kyc_status')}', not pending review."
        )

    new_status = "verified" if payload.approve else "rejected"

    await db.users.update_one(
        {"_id": oid},
        {"$set": {
            "kyc_status":      new_status,
            "kyc_reviewed_at": now_utc(),
            "kyc_review_note": payload.note or "",
            "kyc_reviewed_by": str(admin["_id"]),
        }}
    )

    new_score = await compute_trust_score(payload.user_id)

    return {
        "message":     f"KYC {new_status} successfully.",
        "user_id":     payload.user_id,
        "kyc_status":  new_status,
        "trust_score": new_score,
    }


@router.get("/verify-organizer/status")
async def get_kyc_status(current_user=Depends(get_current_user)):
    """Get the current KYC status for the authenticated organizer."""
    return {
        "user_id":     str(current_user["_id"]),
        "kyc_status":  current_user.get("kyc_status", "not_submitted"),
        "trust_score": current_user.get("trust_score", 50.0),
    }


@router.get("/trust-score/{user_id}", response_model=TrustScoreOut)
async def get_trust_score(user_id: str):
    """Public endpoint: get the trust score breakdown for any organizer."""
    try:
        breakdown = await get_trust_breakdown(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user ID format.")

    if not breakdown:
        raise HTTPException(status_code=404, detail="User not found.")

    return breakdown
