"""
Pydantic models for request/response validation.
All MongoDB documents use string IDs (converted from ObjectId).
"""

from __future__ import annotations
from datetime import datetime
from typing import Optional, List
from enum import Enum

from pydantic import BaseModel, EmailStr, Field


# ─── Enums ────────────────────────────────────────────────────────────────────

class UserRole(str, Enum):
    user      = "user"
    organizer = "organizer"
    admin     = "admin"


class EventStatus(str, Enum):
    pending      = "pending"       # Awaiting admin approval
    approved     = "approved"      # Live and bookable
    cancelled    = "cancelled"     # Organizer cancelled
    completed    = "completed"     # Event has passed
    under_review = "under_review"  # Flagged by reports


class BookingStatus(str, Enum):
    confirmed = "confirmed"
    cancelled = "cancelled"
    refunded  = "refunded"


class PaymentStatus(str, Enum):
    in_escrow = "in_escrow"   # Held until event completes
    released  = "released"    # Paid out to organizer
    refunded  = "refunded"    # Returned to user


class KYCStatus(str, Enum):
    not_submitted = "not_submitted"
    pending       = "pending"
    verified      = "verified"
    rejected      = "rejected"


# ─── Auth Models ──────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    name:     str       = Field(..., min_length=2, max_length=100)
    email:    EmailStr
    password: str       = Field(..., min_length=6)
    role:     UserRole  = UserRole.user

    class Config:
        json_schema_extra = {
            "example": {
                "name": "Rahul Sharma",
                "email": "rahul@example.com",
                "password": "secure123",
                "role": "user"
            }
        }


class LoginRequest(BaseModel):
    email:    EmailStr
    password: str

    class Config:
        json_schema_extra = {
            "example": {
                "email": "rahul@example.com",
                "password": "secure123"
            }
        }


class TokenResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    role:         str
    user_id:      str


# ─── User Models ──────────────────────────────────────────────────────────────

class UserOut(BaseModel):
    id:          str
    name:        str
    email:       str
    role:        UserRole
    kyc_status:  KYCStatus
    trust_score: float
    created_at:  datetime


# ─── KYC / Organizer Models ───────────────────────────────────────────────────

class KYCSubmitRequest(BaseModel):
    document_type:   str = Field(..., description="e.g. 'aadhaar', 'pan', 'passport'")
    document_number: str = Field(..., min_length=4)
    full_legal_name: str
    organization:    str

    class Config:
        json_schema_extra = {
            "example": {
                "document_type": "aadhaar",
                "document_number": "1234-5678-9012",
                "full_legal_name": "Rahul Sharma",
                "organization": "Sharma Events Pvt Ltd"
            }
        }


class KYCVerifyRequest(BaseModel):
    user_id: str
    approve: bool
    note:    Optional[str] = None


# ─── Event Models ─────────────────────────────────────────────────────────────

class EventCreateRequest(BaseModel):
    title:       str      = Field(..., min_length=3, max_length=200)
    description: str      = Field(..., min_length=10)
    location:    str
    event_date:  datetime
    ticket_price: float   = Field(..., ge=0)
    total_tickets: int    = Field(..., gt=0)

    class Config:
        json_schema_extra = {
            "example": {
                "title": "Pune Tech Summit 2025",
                "description": "A premier tech conference with talks from industry leaders.",
                "location": "COEP Technological University, Pune",
                "event_date": "2025-12-15T10:00:00",
                "ticket_price": 999.0,
                "total_tickets": 500
            }
        }


class EventOut(BaseModel):
    id:               str
    title:            str
    description:      str
    location:         str
    event_date:       datetime
    ticket_price:     float
    total_tickets:    int
    tickets_sold:     int
    status:           EventStatus
    organizer_id:     str
    organizer_name:   Optional[str]
    trust_score:      float          # Organizer's trust score at time of query
    report_count:     int
    created_at:       datetime


# ─── Booking Models ───────────────────────────────────────────────────────────

class BookRequest(BaseModel):
    event_id:  str
    quantity:  int = Field(1, ge=1, le=10)

    class Config:
        json_schema_extra = {
            "example": {"event_id": "64a1b2c3d4e5f6a7b8c9d0e1", "quantity": 2}
        }


class BookingOut(BaseModel):
    id:              str
    event_id:        str
    user_id:         str
    quantity:        int
    total_amount:    float
    booking_status:  BookingStatus
    payment_status:  PaymentStatus
    booked_at:       datetime
    event_title:     Optional[str]


# ─── Cancellation Models ──────────────────────────────────────────────────────

class CancelEventRequest(BaseModel):
    event_id: str
    reason:   str = Field(..., min_length=10)


class CancelBookingRequest(BaseModel):
    booking_id: str


# ─── Report Models ────────────────────────────────────────────────────────────

class ReportRequest(BaseModel):
    event_id:    str
    reason:      str = Field(..., min_length=10, max_length=500)
    report_type: str = Field("fraud", description="fraud | misleading | no_show | other")

    class Config:
        json_schema_extra = {
            "example": {
                "event_id": "64a1b2c3d4e5f6a7b8c9d0e1",
                "reason": "The organizer has not responded to any queries and event details are misleading.",
                "report_type": "misleading"
            }
        }


# ─── Admin Models ─────────────────────────────────────────────────────────────

class AdminEventAction(BaseModel):
    event_id: str
    action:   str = Field(..., description="approve | reject")
    note:     Optional[str] = None


# ─── Trust Score ──────────────────────────────────────────────────────────────

class TrustScoreOut(BaseModel):
    user_id:              str
    trust_score:          float
    kyc_verified:         bool
    total_events_hosted:  int
    successful_events:    int
    total_reports:        int
    computed_at:          datetime
