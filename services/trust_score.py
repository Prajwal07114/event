"""
Trust Score Engine
==================
Calculates a dynamic trust score (0–100) for organizers based on:
  - KYC verification status        (+40 points)
  - Past event success rate        (up to +40 points)
  - Number of fraud reports        (penalty up to -30 points)

The score is stored on the user document and re-computed on key events:
  - KYC approval/rejection
  - Event completion / cancellation
  - New fraud report filed
"""

from datetime import datetime, timezone
from database import get_db
from utils.helpers import object_id


# ─── Scoring Weights ──────────────────────────────────────────────────────────
KYC_VERIFIED_BONUS   = 40.0   # Base trust from identity verification
SUCCESS_RATE_WEIGHT  = 40.0   # Max points from event success history
REPORT_PENALTY_MAX   = 30.0   # Max deduction from reports
REPORT_THRESHOLD     = 5      # Reports needed for max penalty


async def compute_trust_score(user_id: str) -> float:
    """
    Compute and persist the trust score for a given organizer.
    Returns the computed score (float 0–100).
    """
    db   = get_db()
    oid  = object_id(user_id)
    user = await db.users.find_one({"_id": oid})

    if not user:
        return 0.0

    score = 0.0

    # ── 1. KYC Bonus ──────────────────────────────────────────────────────────
    if user.get("kyc_status") == "verified":
        score += KYC_VERIFIED_BONUS

    # ── 2. Event Success Rate ─────────────────────────────────────────────────
    total_events = await db.events.count_documents({"organizer_id": str(oid)})
    completed    = await db.events.count_documents({
        "organizer_id": str(oid),
        "status": "completed"
    })

    if total_events > 0:
        success_rate = completed / total_events  # 0.0 → 1.0
        score += SUCCESS_RATE_WEIGHT * success_rate
    else:
        # New organizer: neutral, no penalty
        score += SUCCESS_RATE_WEIGHT * 0.5  # Give benefit of the doubt

    # ── 3. Report Penalty ─────────────────────────────────────────────────────
    # Count all unique reports on this organizer's events
    organizer_events = await db.events.find(
        {"organizer_id": str(oid)}, {"_id": 1}
    ).to_list(length=None)

    event_ids = [str(e["_id"]) for e in organizer_events]
    total_reports = 0
    if event_ids:
        total_reports = await db.reports.count_documents(
            {"event_id": {"$in": event_ids}}
        )

    # Penalty scales linearly from 0 to REPORT_PENALTY_MAX at REPORT_THRESHOLD
    if total_reports > 0:
        penalty = min(total_reports / REPORT_THRESHOLD, 1.0) * REPORT_PENALTY_MAX
        score  -= penalty

    # Clamp to [0, 100]
    score = max(0.0, min(100.0, round(score, 2)))

    # Persist to user document
    await db.users.update_one(
        {"_id": oid},
        {"$set": {
            "trust_score":          score,
            "trust_score_updated":  datetime.now(timezone.utc),
        }}
    )

    return score


async def get_trust_breakdown(user_id: str) -> dict:
    """Return a detailed trust score breakdown for transparency."""
    db   = get_db()
    oid  = object_id(user_id)
    user = await db.users.find_one({"_id": oid})

    if not user:
        return {}

    total_events = await db.events.count_documents({"organizer_id": str(oid)})
    completed    = await db.events.count_documents({
        "organizer_id": str(oid), "status": "completed"
    })
    organizer_events = await db.events.find(
        {"organizer_id": str(oid)}, {"_id": 1}
    ).to_list(length=None)
    event_ids     = [str(e["_id"]) for e in organizer_events]
    total_reports = await db.reports.count_documents(
        {"event_id": {"$in": event_ids}}
    ) if event_ids else 0

    return {
        "user_id":              user_id,
        "trust_score":          user.get("trust_score", 0.0),
        "kyc_verified":         user.get("kyc_status") == "verified",
        "total_events_hosted":  total_events,
        "successful_events":    completed,
        "total_reports":        total_reports,
        "computed_at":          datetime.now(timezone.utc),
    }
