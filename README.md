# 🔐 Event Authenticity & Post-Payment Trust System

A **production-ready** FastAPI backend for managing event authenticity, organizer trust scores, escrow-based payments, and post-event dispute resolution.

---

## 📁 Project Structure

```
event_trust_system/
├── main.py                   # FastAPI app entry point
├── database.py               # MongoDB connection (Motor async driver)
├── seed.py                   # Sample data seeder
├── requirements.txt
├── .env.example
│
├── models/
│   └── schemas.py            # Pydantic request/response models + Enums
│
├── routes/
│   ├── auth.py               # Register, Login, /me
│   ├── organizer.py          # KYC submission and review
│   ├── events.py             # CRUD + cancel + complete
│   ├── bookings.py           # Book tickets, view, cancel
│   ├── reports.py            # Fraud reporting
│   └── admin.py              # Admin moderation dashboard
│
├── services/
│   ├── trust_score.py        # Dynamic trust score engine
│   └── escrow.py             # Simulated escrow payment logic
│
└── utils/
    ├── auth.py               # JWT creation/verification, FastAPI deps
    └── helpers.py            # ObjectId conversion, date utilities
```

---

## ⚡ Quick Start

### 1. Prerequisites

- Python 3.11+
- MongoDB running locally on port 27017 (or set `MONGO_URL` in `.env`)

### 2. Install Dependencies

```bash
cd event_trust_system
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env if using a remote MongoDB or custom settings
```

### 4. Seed Sample Data

```bash
python seed.py
```

This creates 6 users, 5 events, 5 bookings, and 3 fraud reports.

### 5. Run the Server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Server starts at: **http://localhost:8000**  
Interactive Docs: **http://localhost:8000/docs**  
ReDoc: **http://localhost:8000/redoc**

---

## 🔑 Seeded Credentials

| Role       | Email                       | Password      |
|------------|-----------------------------|---------------|
| Admin      | admin@eventrust.com         | admin123      |
| Organizer  | priya@eventsbypriya.com     | organizer123  |
| Organizer  | arjun@mehtaevents.in        | organizer123  |
| User       | sneha@gmail.com             | user123       |
| User       | rohit@gmail.com             | user123       |
| User       | ananya@gmail.com            | user123       |

---

## 📡 API Reference

### Authentication

| Method | Endpoint         | Auth     | Description               |
|--------|------------------|----------|---------------------------|
| POST   | /auth/register   | None     | Create new account        |
| POST   | /auth/login      | None     | Get JWT token             |
| GET    | /auth/me         | Any user | Get own profile           |

#### Register
```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Test User",
    "email": "test@example.com",
    "password": "password123",
    "role": "user"
  }'
```

#### Login
```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@eventrust.com", "password": "admin123"}'
```
Save the `access_token` from the response as `TOKEN`.

---

### Organizer KYC

| Method | Endpoint                       | Auth        | Description              |
|--------|--------------------------------|-------------|--------------------------|
| POST   | /verify-organizer              | Organizer   | Submit KYC documents     |
| POST   | /verify-organizer/review       | Admin       | Approve/reject KYC       |
| GET    | /verify-organizer/status       | Organizer   | Check own KYC status     |
| GET    | /trust-score/{user_id}         | Public      | View trust score         |

#### Submit KYC (as organizer)
```bash
curl -X POST http://localhost:8000/verify-organizer \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "document_type": "pan",
    "document_number": "ABCXY1234Z",
    "full_legal_name": "Arjun Mehta",
    "organization": "Mehta Events Pvt Ltd"
  }'
```

#### Admin Reviews KYC
```bash
curl -X POST http://localhost:8000/verify-organizer/review \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "<organizer_id>", "approve": true, "note": "Documents verified."}'
```

---

### Events

| Method | Endpoint                    | Auth              | Description                  |
|--------|-----------------------------|-------------------|------------------------------|
| POST   | /events                     | Organizer/Admin   | Create event                 |
| GET    | /events                     | Public            | List approved events         |
| GET    | /events/{id}                | Public            | Get event details            |
| POST   | /cancel-event               | Organizer/Admin   | Cancel event + auto refund   |
| POST   | /events/{id}/complete       | Organizer/Admin   | Mark complete + release funds|

#### Create Event
```bash
curl -X POST http://localhost:8000/events \
  -H "Authorization: Bearer $ORGANIZER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "NodeJS Workshop",
    "description": "Full-day hands-on Node.js and Express workshop for beginners and intermediates.",
    "location": "TechHub, Koregaon Park, Pune",
    "event_date": "2025-11-20T09:00:00Z",
    "ticket_price": 799.0,
    "total_tickets": 50
  }'
```

#### List Events
```bash
curl http://localhost:8000/events
curl "http://localhost:8000/events?status=pending&page=1&limit=10"
```

---

### Bookings

| Method | Endpoint        | Auth | Description                       |
|--------|-----------------|------|-----------------------------------|
| POST   | /book           | User | Book tickets (payment to escrow)  |
| GET    | /bookings       | User | View own bookings                 |
| POST   | /cancel-booking | User | Cancel booking + get refund       |

#### Book Tickets
```bash
curl -X POST http://localhost:8000/book \
  -H "Authorization: Bearer $USER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"event_id": "<event_id>", "quantity": 2}'
```

#### Cancel Booking
```bash
curl -X POST http://localhost:8000/cancel-booking \
  -H "Authorization: Bearer $USER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"booking_id": "<booking_id>"}'
```

---

### Fraud Reporting

| Method | Endpoint              | Auth              | Description              |
|--------|-----------------------|-------------------|--------------------------|
| POST   | /report-event         | Any user          | File a fraud report      |
| GET    | /reports/{event_id}   | Admin/Organizer   | View reports for event   |

#### Report an Event
```bash
curl -X POST http://localhost:8000/report-event \
  -H "Authorization: Bearer $USER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "event_id": "<event_id>",
    "reason": "The organizer is requesting payment outside the platform and not responding to queries.",
    "report_type": "fraud"
  }'
```

---

### Admin

| Method | Endpoint                  | Auth  | Description                     |
|--------|---------------------------|-------|---------------------------------|
| GET    | /admin/events             | Admin | All events (any status)         |
| POST   | /admin/events/action      | Admin | Approve or reject an event      |
| GET    | /admin/events/flagged     | Admin | Events under review             |
| GET    | /admin/users              | Admin | All users                       |
| GET    | /admin/kyc/pending        | Admin | Pending KYC submissions         |
| GET    | /admin/dashboard          | Admin | Platform stats overview         |

#### Approve an Event
```bash
curl -X POST http://localhost:8000/admin/events/action \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"event_id": "<event_id>", "action": "approve", "note": "Looks good!"}'
```

#### View Dashboard
```bash
curl http://localhost:8000/admin/dashboard \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

---

## 🧠 Core System Design

### Trust Score Engine (0–100)

The trust score is dynamically recalculated on every key action:

| Component              | Weight  | Trigger                            |
|------------------------|---------|------------------------------------|
| KYC Verified           | +40 pts | Admin approves KYC                 |
| Event Success Rate     | +40 pts | Based on completed / total events  |
| Fraud Report Penalty   | –30 pts | Scales with report count           |

**New Organizer (no history):** Starts at ~70 (KYC) + 20 (50% benefit of doubt) = ~70

### Escrow Payment Flow

```
User Pays → [IN_ESCROW] → Event Completes → [RELEASED] to Organizer
                       ↘ User Cancels     → [REFUNDED] per policy
                       ↘ Organizer Cancels → [REFUNDED] 100% to all users
```

### Refund Policy

| Time Before Event | Refund % |
|-------------------|----------|
| > 48 hours        | 100%     |
| 24 – 48 hours     | 50%      |
| < 24 hours        | 0%       |
| Organizer cancels | 100% always |

### Fraud Reporting Pipeline

```
Report Filed → report_count++ → if count ≥ 3 → status: "under_review"
                                              → Trust score recalculated
                                              → Admin notified (simulated)
Admin Reviews → approve → status: "approved"
             → reject  → status: "cancelled" → Full refund to all users
```

---

## 🔒 Security Notes

- Passwords are hashed with **bcrypt** (never stored in plaintext)
- JWT tokens expire after **24 hours** (configurable)
- Document numbers in KYC should be **encrypted at rest** in production
- Use **HTTPS** in production — never run with plain HTTP
- The `SECRET_KEY` in `.env.example` is a placeholder — **generate a real one**:
  ```bash
  openssl rand -hex 32
  ```

---

## 🚀 Production Checklist

- [ ] Set strong `SECRET_KEY` in environment variables
- [ ] Use MongoDB Atlas or a managed MongoDB with auth enabled
- [ ] Encrypt sensitive KYC data at rest (PII)
- [ ] Integrate real payment gateway (Razorpay / Stripe)
- [ ] Add rate limiting middleware (slowapi)
- [ ] Add structured logging (loguru or structlog)
- [ ] Set up background task queue (Celery + Redis) for email notifications
- [ ] Add S3/GCS for real document uploads
- [ ] Restrict CORS origins in `main.py`
- [ ] Set up health checks and monitoring (Prometheus + Grafana)

---

## 🧪 Running Tests (Manual Flow)

```bash
# 1. Login as admin
ADMIN_TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@eventrust.com","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2. View dashboard
curl -s http://localhost:8000/admin/dashboard -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool

# 3. View pending events
curl -s "http://localhost:8000/admin/events?status=pending" -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool

# 4. View flagged events
curl -s http://localhost:8000/admin/events/flagged -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool
```

---

Built with ❤️ for hackathon speed + production quality.
#   e v e n t  
 