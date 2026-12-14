# PULSE STAGE — Concert Seat Booking System

A production-quality concert ticket booking platform built with **React + Vite**, **Django + Django REST Framework**, **PostgreSQL**, and optional **Redis** caching. Designed around strict concurrency guarantees so that a seat can **never** be sold to two users, holds expire automatically after **5 minutes**, and nobody pays for a seat they no longer hold.

---

## Features
- **Concert Discovery**: Browse live concerts with search, city filters, venue metadata, starting prices, and real-time remaining seat counts.
- **Interactive Seat Map**: Color-coded seating (`Available`, `Selected`, `Held`, `Booked`) grouped by section (`VIP`, `Premium`, `General`) and row.
- **Atomic 5-Minute Seat Holds**: All-or-nothing multi-seat locking using PostgreSQL transactions and deterministic `SELECT ... FOR UPDATE` row locking.
- **Server-Synced Checkout Timer**: Live 5-minute countdown synchronized with `server_now` and `expires_at`.
- **Simulated Payment & Safe Failure Handling**: Isolated payment simulator supporting both successful confirmation and simulated card declines without corrupting active holds.
- **Idempotent Mutations**: `Idempotency-Key` support for both hold and payment endpoints prevents duplicate bookings or double charges on retries.
- **Booking History**: View `PENDING_PAYMENT`, `CONFIRMED`, `EXPIRED`, and `CANCELLED` bookings per customer session, with quick demo-user switching in the navbar.

---

## Technology Stack
- **Frontend**: React 18, Vite 5, React Router, custom dark cinematic CSS
- **Backend**: Python 3.12, Django 5.1, Django REST Framework 3.15
- **Database**: PostgreSQL 16 (source of truth; SQLite fallback supported via `DB_ENGINE` for local verification)
- **Cache (Optional)**: Redis 7 (graceful degradation if disabled or unavailable)
- **API Testing**: Postman collection included in `postman/concert_booking.postman_collection.json`

---

## Architecture

```text
React + Vite SPA (localhost:5173)
        │  REST + X-Customer-Id + Idempotency-Key
        ▼
Django + DRF API (localhost:8000/api/v1)
   ├── concerts/   (Discovery, venue sections, lazy-expired seat maps)
   ├── bookings/   (Atomic holds, release, expiry, idempotency)
   └── payments/   (Isolated simulated payment processor)
        │
        ├──► PostgreSQL (Source of truth: row locks, unique & partial constraints)
        └──► Redis (Optional read cache & fast-path hold TTL keys)
```

---

## Folder Structure

```text
tech_ahir/
├── docker-compose.yml
├── README.md
├── postman/
│   └── concert_booking.postman_collection.json
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example
│   ├── config/             # settings, urls, wsgi, redis_client
│   ├── concerts/           # Concert, SeatSection, Seat, seed_concerts
│   ├── bookings/           # Customer, Booking, BookingSeat, IdempotencyRecord, services, tests
│   └── payments/           # Payment, isolated simulated payment service
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── .env.example
    └── src/
        ├── api/            # Centralized API client & idempotency helpers
        ├── context/        # Persisted demo customer session
        ├── components/     # Navbar, CountdownTimer
        ├── pages/          # ConcertList, ConcertDetail, Checkout, BookingConfirmation, MyBookings
        └── styles/         # Dark cinematic theme & responsive CSS
```

---

## Database Design
- **`concerts_concert`**: Concert metadata (`id` UUID, `title`, `artist`, `venue_name`, `city`, `event_date`, `status`).
- **`concerts_seatsection`**: Pricing tiers per concert (`VIP`, `Premium`, `General`) with `DecimalField` pricing and `UNIQUE (concert_id, name)`.
- **`concerts_seat`**: Individual seats (`row_label`, `seat_number`, `status`: `AVAILABLE | HELD | BOOKED`, `held_by_id`, `hold_expires_at`). Indexed on `(concert_id, status)` and `(hold_expires_at)`, with `UNIQUE (concert_id, row_label, seat_number)`.
- **`bookings_customer`**: Lightweight demo customer session (`id` UUID, `name`, `email`, `session_token`).
- **`bookings_booking`**: Booking header (`booking_reference`, `status`: `PENDING_PAYMENT | CONFIRMED | EXPIRED | CANCELLED | FAILED`, `total_amount`, `expires_at`, `idempotency_key`).
- **`bookings_bookingseat`**: Links bookings to seats (`price_at_booking`, `is_confirmed`), enforced by a **partial unique constraint** `UNIQUE (seat_id) WHERE is_confirmed = True` so a seat can never be confirmed in two bookings.
- **`bookings_idempotencyrecord`**: Stores `(customer, key, endpoint, request_hash, response_status, response_body)` for safe retries.
- **`payments_payment`**: Tracks simulated payment attempts (`INITIATED | SUCCEEDED | FAILED`, `provider_ref`, `idempotency_key`).

---

## Local Installation & Startup

### 1. Start PostgreSQL & Redis with Docker
```bash
docker compose up -d
```

### 2. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_concerts
python manage.py runserver
```

*(Note: If Docker is unavailable locally, you can run with SQLite by setting `DB_ENGINE=django.db.backends.sqlite3` and `REDIS_ENABLED=False` in `backend/.env`.)*

### 3. Frontend Setup
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
- Frontend URL: `http://localhost:5173`
- Backend API URL: `http://127.0.0.1:8000/api/v1`

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/session/` | Create or restore demo customer session |
| `GET` | `/api/v1/concerts/` | List concerts (`?search=`, `?city=`) |
| `GET` | `/api/v1/concerts/{id}/` | Concert details and section pricing |
| `GET` | `/api/v1/concerts/{id}/seats/` | Real-time seat map (lazily expires stale holds) |
| `POST` | `/api/v1/bookings/hold/` | Atomically hold 1..N seats for 5 minutes (`Idempotency-Key`) |
| `POST` | `/api/v1/bookings/{id}/release/` | Cancel active hold and release seats |
| `POST` | `/api/v1/bookings/{id}/pay/` | Complete simulated payment (`Idempotency-Key`) |
| `GET` | `/api/v1/bookings/` | List customer's booking history |
| `GET` | `/api/v1/bookings/{id}/` | Retrieve single booking details |

---

## Concurrency, Seat Locking, Expiry & Idempotency
1. **Deadlock-Free Atomic Locking**: `hold_seats` sorts requested `seat_ids` in ascending UUID order and locks them via `Seat.objects.select_for_update().order_by("id")` inside `transaction.atomic()`. If any seat is `HELD` (unexpired) or `BOOKED`, the entire transaction rolls back and returns `HTTP 409 Conflict` (all-or-nothing).
2. **Server-Side Expiry**: Every seat map read, hold request, and payment request checks `hold_expires_at <= now()` in the database. Expired holds are immediately reclaimed. A background cleanup command (`python manage.py cleanup_expired_holds`) can also be scheduled via cron/worker.
3. **Payment Guardrails**: `pay_booking` locks the `Booking` and its `Seat` rows, verifies ownership and `now < booking.expires_at`, and rejects expired holds with `HTTP 410 Gone` while releasing the seats.
4. **Idempotency**: `HoldSeatsView` and `PayBookingView` read `Idempotency-Key` and persist responses in `IdempotencyRecord`, returning the exact original response on network retries without creating duplicate bookings or payments.

---

## Scaling Design Note: 50,000 Seats & 500,000 Concurrent Users in 10 Minutes

- **Virtual Waiting Room & Edge Rate Limiting**: Place a CDN/edge queue (e.g., Cloudflare Waiting Room or Redis-backed token-bucket queue) in front of the seat-map and hold endpoints so 500,000 arriving users are admitted at a controlled rate matching database write capacity, preventing thundering-herd collapse.
- **Read/Write Separation & Pre-Aggregated Seat Maps**: Serve `GET /concerts/{id}/seats/` from Redis / CDN-cached compact bitmaps or JSON snapshots updated asynchronously/short-TTL (1–2s) and push deltas via WebSockets/SSE, keeping 95%+ of read traffic off PostgreSQL.
- **Partitioned / Sharded Seat Writes**: Partition `seats` and `bookings` by `concert_id` (and optionally shard hot concerts across PostgreSQL read-replicas + connection pooler like PgBouncer in transaction-pooling mode) so row-level locks on one event never starve other traffic.
- **Fast-Fail Redis Gate Before DB Locks**: Maintain `hold:seat:{id}` keys in a Redis Cluster (`SET NX EX 300`) as a **pre-filter** to reject obvious collisions in sub-millisecond memory before ever acquiring a PostgreSQL `SELECT ... FOR UPDATE` lock, while keeping PostgreSQL as the final ACID source of truth.
- **Bounded Hold Batches & Deterministic Lock Ordering**: Cap max seats per hold (e.g., 6–8 seats) and enforce ascending `seat_id` lock ordering to keep lock hold times under a few milliseconds and eliminate deadlocks under extreme contention.
- **Asynchronous Expiry Sweeper & Decoupled Payment Webhooks**: Run dedicated `cleanup_expired_holds` workers scanning indexed `hold_expires_at` batches every few seconds, and process real payment gateway webhooks idempotently with outbox/dead-letter queues so slow payment providers never block database connections.
#   c o n c e r t s e a t _ b o o k i n g  
 