# PULSE STAGE — Concert Seat Booking System

A concert ticket booking platform built with **React + Vite**, **Django + Django REST Framework**, and **PostgreSQL**. Engineered around strict database concurrency guarantees so a seat can **never** be sold to two users, holds expire automatically after `HOLD_SECONDS` (default 300s / 5 minutes), and nobody pays for a seat they no longer hold.

---

## Features
- **Concert List**: Browse live concerts with venue metadata, starting prices, and real-time remaining seat counts.
- **Interactive Seat Map**: Color-coded seating (`Available`, `Selected`, `Held`, `Booked`) grouped by section (`VIP`, `Premium`, `General`) and row.
- **Atomic Seat Holds (Max 6)**: All-or-nothing multi-seat locking using PostgreSQL transactions and `SELECT ... FOR UPDATE` row locking in deterministic `id` order.
- **Server-Synced Countdown**: Live 5-minute countdown synchronized with `server_now` and `expires_at`.
- **Simulated Payment & Failure Handling**: Isolated payment simulator supporting both successful confirmation and simulated card declines without corrupting active holds.
- **Idempotent Mutations**: `Idempotency-Key` support for hold and payment endpoints prevents duplicate bookings or double charges on retries.
- **Signed Demo Sessions & My Bookings**: Customer sessions use `django.core.signing` signed tokens (`X-Session-Token`) and track `PENDING_PAYMENT`, `CONFIRMED`, `EXPIRED`, and `CANCELLED` bookings.

---

## Technology Stack
- **Frontend**: React 18, Vite 5, React Router, custom dark cinematic CSS
- **Backend**: Python 3.12, Django 5.1, Django REST Framework 3.15
- **Database**: PostgreSQL 16 (authoritative source of truth; no SQLite fallback)

---

## Architecture

```text
React + Vite SPA (localhost:5173)
        │  REST + X-Session-Token + Idempotency-Key
        ▼
Django + DRF API (127.0.0.1:8000/api/v1)
   ├── concerts/   (Concert list, venue sections, lazy-expired seat maps)
   ├── bookings/   (Atomic holds, release, expiry, idempotency, signed sessions)
   └── payments/   (Isolated simulated payment processor)
        │
        ▼
PostgreSQL (Authoritative source of truth: SELECT ... FOR UPDATE + partial unique constraints)
```

---

## Folder Structure

```text
tech_ahir/
├── README.md
├── ARCHITECTURE.md                 # Detailed engineering & concurrency design doc
├── scripts/
│   └── race_test.py                # 50-user concurrent race test against running server
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example
│   ├── config/                     # settings, urls, wsgi
│   ├── concerts/                   # Concert, SeatSection, Seat, seed_concerts
│   ├── bookings/                   # Customer, Booking, BookingSeat, IdempotencyRecord, services, tests
│   └── payments/           # Payment, isolated simulated payment service
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── .env.example
    └── src/
        ├── api/            # Centralized API client & idempotency helpers
        ├── context/        # Signed demo session state
        ├── components/     # Navbar, CountdownTimer
        ├── pages/          # ConcertList, ConcertDetail, Checkout, BookingConfirmation, MyBookings
        └── styles/         # Dark cinematic theme & responsive CSS
```

---

## Database Design & Concurrency Guarantees
- **`concerts_seat`**: Tracks `status` (`AVAILABLE | HELD | BOOKED`), `held_by_id`, and `hold_expires_at`, indexed on `(concert_id, status)` and `(hold_expires_at)`.
- **`bookings_bookingseat`**: Links bookings to seats with `is_active` boolean and a PostgreSQL partial unique constraint:
  - `UNIQUE (seat_id) WHERE is_active = True` — guarantees at the database level that two active holds or confirmed bookings can never reference the same seat.
  - `is_active` is set to `False` on release and expiry (including lazy expiry) before any new `BookingSeat` is created.
- **Deadlock-Free Lock Ordering**: Every path (`hold`, `pay`, `release`, `cleanup`) locks `Seat` rows sorted by `id` **first**, then `Booking` rows.
- **Expired Payment Handling**: If `expires_at <= now` during `pay`, the booking is marked `EXPIRED`, `BookingSeat.is_active` is set `False`, `HELD` seats are released, the transaction **commits**, and `HTTP 410 Gone` is returned. Cleanup and lazy expiry never release `BOOKED` seats.
- **Idempotency**: `IdempotencyRecord` is unique on `(customer, endpoint, key)` and inserted **first** inside the transaction so concurrent duplicates wait on the row lock and replay the stored response (`422` if payload differs).

---

## Local Installation & Startup

### 1. Database Setup (Neon PostgreSQL)
Create a PostgreSQL database on [Neon](https://neon.tech) and copy the **direct** connection string (not pooler) with `sslmode=require`.

### 2. Backend Setup
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # Windows PowerShell
pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and set DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
python manage.py migrate
python manage.py seed_concerts
python manage.py runserver 127.0.0.1:8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

### 4. Running Tests & Concurrency Race Script
```bash
cd backend
python manage.py test bookings.tests -v 2

# Against the running backend server (expects 1x 201, 49x 409, 0x 500):
cd ..
python scripts/race_test.py
```

#### Observed Verification Results (PostgreSQL 16)
- `manage.py test bookings.tests -v 2 --noinput`: **9/9 tests passed** (`Ran 9 tests in 15.326s — OK`), including real 10-thread `TransactionTestCase` same-seat race, `BookingSeat.is_active` partial unique constraint, lazy + command-based expiry (`BOOKED` seats preserved), `410 Gone` on expired payment after commit, idempotent replay + `422` payload mismatch, max-6 seat validation, and signed session token verification.
- `python scripts/race_test.py` (50 concurrent users against running Django + PostgreSQL): **`{409: 49, 201: 1}` — PASS** (1 winner, 49 conflicts, 0 server errors).
- `frontend` production build (`npm run build`): **Passed** (`dist/` built in `3.36s`), with clean flat app UI.

## Known Limitations
- **Neon `DATABASE_URL` not yet executed in this environment**: After switching `settings.py` to read `DATABASE_URL` (`sslmode=require`) and removing `docker-compose.yml`, `DATABASE_URL` was not present in `backend/.env` during the final audit run, so `migrate`, `seed_concerts`, and `bookings.tests` have not yet been re-executed against Neon specifically (all 9 tests and `scripts/race_test.py` passed previously on PostgreSQL 16).
- **Simulated Payment**: `payments/services.py` simulates card authorization locally rather than integrating a live payment gateway.
- **Browser UI Click-Through**: Chrome remote debugging (`DevToolsActivePort`) was unavailable on this host, so automated browser click-through could not attach; API flows (`hold`, simulated failure `402`, `pay` `200`, `bookings`) and Vite dev/build (`HTTP 200`) were verified directly.

---

## Scaling Design Note: 50,000 Seats & 500,000 Concurrent Users in 10 Minutes

- **Virtual Waiting Room & Edge Rate Limiting**: Place a CDN/edge queue (e.g., Cloudflare Waiting Room) in front of the seat-map and hold endpoints so 500,000 arriving users are admitted at a controlled rate matching database write capacity, preventing thundering-herd collapse.
- **Read/Write Separation & Cached Seat Maps**: Serve `GET /concerts/{id}/seats/` from a Redis Cluster or CDN-cached compact snapshot updated asynchronously/short-TTL (1–2s) and push deltas via WebSockets/SSE, keeping 95%+ of read traffic off PostgreSQL.
- **Fast-Fail Redis Gate Before DB Locks**: Maintain `hold:seat:{id}` keys in Redis (`SET NX EX 300`) as a pre-filter to reject obvious collisions in sub-millisecond memory before ever acquiring a PostgreSQL `SELECT ... FOR UPDATE` lock, while keeping PostgreSQL as the final ACID source of truth.
- **Partitioned Seat Writes & Connection Pooling**: Partition `seats` and `bookings` by `concert_id` behind PgBouncer in transaction-pooling mode so row-level locks on one hot concert never starve other traffic.
- **Bounded Hold Batches & Deterministic Lock Ordering**: Cap max seats per hold (6 seats) and enforce ascending `seat_id` -> `booking_id` lock ordering to keep lock hold times under a few milliseconds and eliminate deadlocks under extreme contention.
- **Asynchronous Expiry Sweeper & Decoupled Payment Webhooks**: Run dedicated `cleanup_expired_holds` workers scanning indexed `hold_expires_at` batches every few seconds, and process payment gateway webhooks idempotently with outbox/dead-letter queues so slow payment providers never block database connections.
