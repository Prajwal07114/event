"""
Authentication Routes
=====================
POST /auth/register  - Create a new user account
POST /auth/login     - Obtain a JWT access token
GET  /auth/me        - Get current user profile
"""

from fastapi import APIRouter, HTTPException, Depends, status
from datetime import datetime, timezone

from database import get_db
from models.schemas import RegisterRequest, LoginRequest, TokenResponse, UserOut, KYCStatus
from utils.auth import hash_password, verify_password, create_access_token, get_current_user
from utils.helpers import to_str_id, now_utc

router = APIRouter()


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    """
    Register a new user.
    - Checks for duplicate email
    - Hashes password before storing
    - Assigns default trust_score of 50 (raised after KYC)
    """
    db = get_db()

    # Check duplicate email
    existing = await db.users.find_one({"email": payload.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    user_doc = {
        "name":        payload.name,
        "email":       payload.email,
        "password":    hash_password(payload.password),
        "role":        payload.role.value,
        "kyc_status":  KYCStatus.not_submitted.value,
        "trust_score": 50.0,   # Neutral starting score
        "created_at":  now_utc(),
    }

    result = await db.users.insert_one(user_doc)
    created = await db.users.find_one({"_id": result.inserted_id})

    return {**to_str_id(created), "kyc_status": created["kyc_status"]}


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest):
    """
    Authenticate a user and return a JWT token.
    Token contains: sub (user_id), email, role.
    """
    db   = get_db()
    user = await db.users.find_one({"email": payload.email})

    if not user or not verify_password(payload.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    token = create_access_token({
        "sub":   str(user["_id"]),
        "email": user["email"],
        "role":  user["role"],
    })

    return {
        "access_token": token,
        "token_type":   "bearer",
        "role":         user["role"],
        "user_id":      str(user["_id"]),
    }


@router.get("/me", response_model=UserOut)
async def get_me(current_user=Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return to_str_id(current_user)
