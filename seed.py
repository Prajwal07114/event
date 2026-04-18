"""
Seed Script
===========
Populates MongoDB with realistic sample data for development/demo.

Run with:  python seed.py

Creates:
  - 1 Admin user
  - 2 Organizers (1 KYC verified, 1 pending)
  - 3 Regular users
  - 4 Events (various statuses)
  - Sample bookings and reports
"""

import asyncio
from datetime import datetime, timezone, timedelta
from motor.motor_asyncio import AsyncIOMotorClient
from passlib.context import CryptContext
from bson import ObjectId
import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
DB_NAME   = os.getenv("DB_NAME", "event_trust_db")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def now():
    return datetime.now(timezone.utc)


def future(days=30):
    return now() + timedelta(days=days)


def past(days=10):
    return now() - timedelta(days=days)


async def seed():
    client = AsyncIOMotorClient(MONGO_URL)
    db     = client[DB_NAME]

    print("🗑️  Clearing existing data...")
    await db.users.drop()
    await db.events.drop()
    await db.bookings.drop()
    await db.reports.drop()

    # ── Re-create indexes ──────────────────────────────────────────────────────
    await db.users.create_index("email", unique=True)
    await db.events.create_index("organizer_id")
    await db.events.create_index("status")
    await db.bookings.create_index("user_id")
    await db.bookings.create_index("event_id")
    await db.reports.create_index("event_id")

    print("👤  Seeding users...")

    # ── Admin ──────────────────────────────────────────────────────────────────
    admin_id = ObjectId()
    await db.users.insert_one({
        "_id":        admin_id,
        "name":       "Super Admin",
        "email":      "admin@eventrust.com",
        "password":   pwd_context.hash("admin123"),
        "role":       "admin",
        "kyc_status": "verified",
        "trust_score": 100.0,
        "created_at": now(),
    })

    # ── Verified Organizer ─────────────────────────────────────────────────────
    org1_id = ObjectId()
    await db.users.insert_one({
        "_id":        org1_id,
        "name":       "Priya Kapoor",
        "email":      "priya@eventsbypriya.com",
        "password":   pwd_context.hash("organizer123"),
        "role":       "organizer",
        "kyc_status": "verified",
        "trust_score": 85.0,
        "kyc_document": {
            "document_type":   "pan",
            "document_number": "ABCDE1234F",
            "full_legal_name": "Priya Kapoor",
            "organization":    "Events by Priya Pvt Ltd",
            "submitted_at":    past(20),
            "status":          "verified",
        },
        "kyc_reviewed_at": past(18),
        "created_at":      past(30),
    })

    # ── Unverified Organizer (KYC Pending) ─────────────────────────────────────
    org2_id = ObjectId()
    await db.users.insert_one({
        "_id":        org2_id,
        "name":       "Arjun Mehta",
        "email":      "arjun@mehtaevents.in",
        "password":   pwd_context.hash("organizer123"),
        "role":       "organizer",
        "kyc_status": "pending",
        "trust_score": 50.0,
        "kyc_document": {
            "document_type":   "aadhaar",
            "document_number": "1234-5678-9012",
            "full_legal_name": "Arjun Mehta",
            "organization":    "Mehta Events",
            "submitted_at":    past(2),
            "status":          "pending",
        },
        "created_at": past(5),
    })

    # ── Regular Users ──────────────────────────────────────────────────────────
    user1_id = ObjectId()
    await db.users.insert_one({
        "_id":        user1_id,
        "name":       "Sneha Patil",
        "email":      "sneha@gmail.com",
        "password":   pwd_context.hash("user123"),
        "role":       "user",
        "kyc_status": "not_submitted",
        "trust_score": 50.0,
        "created_at": past(15),
    })

    user2_id = ObjectId()
    await db.users.insert_one({
        "_id":        user2_id,
        "name":       "Rohit Joshi",
        "email":      "rohit@gmail.com",
        "password":   pwd_context.hash("user123"),
        "role":       "user",
        "kyc_status": "not_submitted",
        "trust_score": 50.0,
        "created_at": past(10),
    })

    user3_id = ObjectId()
    await db.users.insert_one({
        "_id":        user3_id,
        "name":       "Ananya Singh",
        "email":      "ananya@gmail.com",
        "password":   pwd_context.hash("user123"),
        "role":       "user",
        "kyc_status": "not_submitted",
        "trust_score": 50.0,
        "created_at": past(7),
    })

    print("🎪  Seeding events...")

    # ── Approved Upcoming Event (by Priya) ─────────────────────────────────────
    event1_id = ObjectId()
    await db.events.insert_one({
        "_id":           event1_id,
        "title":         "Pune Tech Summit 2025",
        "description":   "The largest annual technology conference in Pune featuring keynotes from global tech leaders, workshops on AI/ML, cloud computing, and startup pitches. Networking dinner included.",
        "location":      "COEP Technological University, Wellesley Rd, Pune - 411005",
        "event_date":    future(45),
        "ticket_price":  999.0,
        "total_tickets": 500,
        "tickets_sold":  127,
        "status":        "approved",
        "organizer_id":  str(org1_id),
        "report_count":  0,
        "created_at":    past(20),
    })

    # ── Approved Upcoming Event (by Priya, free) ───────────────────────────────
    event2_id = ObjectId()
    await db.events.insert_one({
        "_id":           event2_id,
        "title":         "Startup Pitch Night – Pune Edition",
        "description":   "An evening where 10 handpicked startups pitch to a panel of venture capitalists and angel investors. Open to founders, investors, and enthusiasts.",
        "location":      "91springboard, Baner, Pune",
        "event_date":    future(20),
        "ticket_price":  0.0,
        "total_tickets": 200,
        "tickets_sold":  88,
        "status":        "approved",
        "organizer_id":  str(org1_id),
        "report_count":  0,
        "created_at":    past(10),
    })

    # ── Pending Event (by Priya, awaiting admin approval) ──────────────────────
    event3_id = ObjectId()
    await db.events.insert_one({
        "_id":           event3_id,
        "title":         "Classical Music Evening – Raga Yatra",
        "description":   "An intimate classical music concert featuring Pt. Vishwa Mohan Bhatt on Mohan Veena and tabla accompaniment by Ustad Zakir Hussain.",
        "location":      "Nehru Memorial Hall, Deccan Gymkhana, Pune",
        "event_date":    future(60),
        "ticket_price":  1500.0,
        "total_tickets": 300,
        "tickets_sold":  0,
        "status":        "pending",
        "organizer_id":  str(org1_id),
        "report_count":  0,
        "created_at":    past(1),
    })

    # ── Under Review Event (flagged by users) ─────────────────────────────────
    event4_id = ObjectId()
    await db.events.insert_one({
        "_id":           event4_id,
        "title":         "Exclusive Investment Masterclass",
        "description":   "Learn guaranteed 10x returns in 30 days! Exclusive techniques used by Wall Street insiders. Limited seats.",
        "location":      "Online (Zoom link sent after payment)",
        "event_date":    future(10),
        "ticket_price":  4999.0,
        "total_tickets": 100,
        "tickets_sold":  23,
        "status":        "under_review",
        "organizer_id":  str(org1_id),  # Same organizer for demo
        "report_count":  3,
        "flagged_at":    past(1),
        "created_at":    past(5),
    })

    # ── Completed Event ────────────────────────────────────────────────────────
    event5_id = ObjectId()
    await db.events.insert_one({
        "_id":           event5_id,
        "title":         "Data Science Bootcamp – Weekend Intensive",
        "description":   "A 2-day hands-on workshop covering Python, Pandas, ML with sklearn, and real-world project deployment.",
        "location":      "Symbiosis Institute of Technology, Lavale, Pune",
        "event_date":    past(5),
        "ticket_price":  2499.0,
        "total_tickets": 80,
        "tickets_sold":  75,
        "status":        "completed",
        "organizer_id":  str(org1_id),
        "report_count":  0,
        "completed_at":  past(3),
        "created_at":    past(40),
    })

    print("🎫  Seeding bookings...")

    # Booking 1 – Sneha booked Tech Summit (in escrow)
    booking1_id = ObjectId()
    await db.bookings.insert_one({
        "_id":            booking1_id,
        "event_id":       str(event1_id),
        "user_id":        str(user1_id),
        "quantity":       2,
        "total_amount":   1998.0,
        "booking_status": "confirmed",
        "payment_status": "in_escrow",
        "escrow_amount":  1998.0,
        "booked_at":      past(3),
    })

    # Booking 2 – Rohit booked Tech Summit (in escrow)
    booking2_id = ObjectId()
    await db.bookings.insert_one({
        "_id":            booking2_id,
        "event_id":       str(event1_id),
        "user_id":        str(user2_id),
        "quantity":       1,
        "total_amount":   999.0,
        "booking_status": "confirmed",
        "payment_status": "in_escrow",
        "escrow_amount":  999.0,
        "booked_at":      past(2),
    })

    # Booking 3 – Ananya booked Startup Night (free)
    await db.bookings.insert_one({
        "_id":            ObjectId(),
        "event_id":       str(event2_id),
        "user_id":        str(user3_id),
        "quantity":       1,
        "total_amount":   0.0,
        "booking_status": "confirmed",
        "payment_status": "released",   # Free event, no escrow needed
        "booked_at":      past(5),
    })

    # Booking 4 – Sneha booked completed event (payment released)
    await db.bookings.insert_one({
        "_id":            ObjectId(),
        "event_id":       str(event5_id),
        "user_id":        str(user1_id),
        "quantity":       1,
        "total_amount":   2499.0,
        "booking_status": "confirmed",
        "payment_status": "released",
        "released_at":    past(3),
        "booked_at":      past(35),
    })

    # Booking 5 – Rohit cancelled (refunded)
    await db.bookings.insert_one({
        "_id":            ObjectId(),
        "event_id":       str(event1_id),
        "user_id":        str(user2_id),
        "quantity":       1,
        "total_amount":   999.0,
        "booking_status": "cancelled",
        "payment_status": "refunded",
        "refund_amount":  999.0,
        "refund_policy":  "full_refund (>48h before event)",
        "refunded_at":    past(1),
        "booked_at":      past(4),
    })

    print("🚩  Seeding fraud reports...")

    # 3 reports on the "Investment Masterclass" event (triggering under_review)
    for i, (uid, reason) in enumerate([
        (user1_id, "The promise of '10x guaranteed returns' is classic investment fraud language."),
        (user2_id, "The organizer has no verifiable credentials. Zoom link is suspicious."),
        (user3_id, "This is a scam. Same organizer ran a similar event last year and disappeared."),
    ]):
        await db.reports.insert_one({
            "_id":         ObjectId(),
            "event_id":    str(event4_id),
            "reporter_id": str(uid),
            "reason":      reason,
            "report_type": "fraud",
            "status":      "open",
            "created_at":  past(i + 1),
        })

    client.close()
    print("\n✅  Seed complete! Here are your login credentials:\n")
    print("  Role       | Email                        | Password")
    print("  -----------|------------------------------|-------------")
    print("  Admin      | admin@eventrust.com           | admin123")
    print("  Organizer  | priya@eventsbypriya.com       | organizer123")
    print("  Organizer  | arjun@mehtaevents.in          | organizer123")
    print("  User       | sneha@gmail.com               | user123")
    print("  User       | rohit@gmail.com               | user123")
    print("  User       | ananya@gmail.com              | user123")
    print()


if __name__ == "__main__":
    asyncio.run(seed())
