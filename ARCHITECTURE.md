# Architecture & Engineering Design — PULSE STAGE

## 1. System Overview
PULSE STAGE is a concert seat booking system built with **React + Vite** (frontend), **Django + Django REST Framework** (backend API), and **PostgreSQL** (authoritative source of truth).

```text
React + Vite SPA (http://localhost:5173)
  │  REST JSON + X-Session-Token (signed) + Idempotency-Key
  ▼
Django + DRF API (http://127.0.0.1:8000/api/v1)
  ├── concerts/   Concert list, pricing sections, lazy-expired seat map
  ├── bookings/   Atomic holds, release, expiry, idempotency, signed sessions
  └── payments/   Isolated simulated payment processor
  │
  ▼
PostgreSQL (SELECT ... FOR UPDATE + partial unique constraints)
```

---

## 2. Database Schema & Invariants
- **`concerts_concert`**: Event metadata (`id` UUID, `title`, `artist`, `venue_name`, `city`, `event_date`, `status`).
- **`concerts_seatsection`**: Pricing tiers (`VIP`, `Premium`, `General`) with `DecimalField` prices and `UNIQUE (concert_id, name)`.
- **`concerts_seat`**: Individual seats (`row_label`, `seat_number`, `status`: `AVAILABLE | HELD | BOOKED`, `held_by_id`, `hold_expires_at`). Indexed on `(concert_id, status)` and `(hold_expires_at)`.
- **`bookings_customer`**: Lightweight customer session identified by a `django.core.signing.Signer` token (`X-Session-Token`).
- **`bookings_booking`**: Booking header (`booking_reference`, `status`: `PENDING_PAYMENT | CONFIRMED | EXPIRED | CANCELLED | FAILED`, `total_amount`, `expires_at`).
- **`bookings_bookingseat`**: Links bookings to seats with `is_active` boolean and a PostgreSQL partial unique constraint:
  - `UNIQUE (seat_id) WHERE is_active = True` (`unique_active_booking_per_seat`).
  - `is_active` is set to `False` on release and expiry (including lazy expiry) **before** creating any new `BookingSeat`.
- **`bookings_idempotencyrecord`**: Unique on `(customer, endpoint, key)` storing `request_hash`, `response_status`, and `response_body`.
- **`payments_payment`**: Tracks simulated payment attempts (`INITIATED | SUCCEEDED | FAILED`, `provider_ref`).

---

## 3. Concurrency Control & Deadlock Prevention
- **Deterministic Lock Ordering**: Every mutating or cleanup path (`hold_seats`, `pay_booking`, `release_booking_hold`, `release_expired_holds`) acquires row locks via `SELECT ... FOR UPDATE` in the exact same order:
  1. `Seat` rows sorted by ascending `id`
  2. `Booking` rows sorted by ascending `id`
  This eliminates circular wait deadlocks when multiple users select overlapping seats in different orders.
- **All-or-Nothing Multi-Seat Holds**: `hold_seats` caps holds at `6` seats, rejects duplicate or wrong-concert seat IDs, and rolls back the entire transaction with `HTTP 409 Conflict` if any requested seat is `HELD` (unexpired) or `BOOKED`.
- **Idempotency Under Concurrency**: `IdempotencyRecord` is inserted **first** inside `transaction.atomic()`. A concurrent duplicate request hits the unique constraint, waits on `select_for_update()`, and replays the committed response (`HTTP 422` if the payload differs).

---

## 4. Seat Hold Expiry & Payment Safety
- **Configurable Hold Duration**: Controlled by `HOLD_SECONDS` (default `300` seconds / 5 minutes).
- **Lazy + Active Expiry**: Seat reads (`GET /concerts/{id}/seats/`), hold attempts, and payment attempts check `hold_expires_at <= now()` in PostgreSQL. A management command (`python manage.py cleanup_expired_holds`) also cleans up stale holds in batches.
- **Confirmed Seats Protected**: Cleanup and lazy expiry filter strictly on `status = HELD`, never releasing `BOOKED` seats.
- **No Charge Without Seat**: In `pay_booking`, if `now >= booking.expires_at`, the booking is marked `EXPIRED`, `BookingSeat.is_active` is set `False`, `HELD` seats are released to `AVAILABLE`, the transaction **commits**, and `HTTP 410 Gone` is returned without charging. Simulated payment failures (`HTTP 402`) leave the active hold intact so the user can retry before expiry.

---

## 5. Scaling to 50,000 Seats & 500,000 Users in 10 Minutes
- **Virtual Waiting Room & Edge Rate Limiting**: Place a CDN/edge queue in front of seat-map and hold endpoints to admit 500,000 arriving users at a controlled rate matching database write capacity.
- **Read/Write Separation & Cached Seat Maps**: Serve `GET /concerts/{id}/seats/` from a Redis Cluster or CDN-cached compact snapshot updated asynchronously/short-TTL (1–2s) and push deltas via WebSockets/SSE, keeping 95%+ of read traffic off PostgreSQL.
- **Fast-Fail Redis Gate Before DB Locks**: Maintain `hold:seat:{id}` keys in Redis (`SET NX EX 300`) as a pre-filter to reject obvious collisions in sub-millisecond memory before acquiring a PostgreSQL `SELECT ... FOR UPDATE` lock, while keeping PostgreSQL as the final ACID source of truth.
- **Partitioned Seat Writes & Connection Pooling**: Partition `seats` and `bookings` by `concert_id` behind PgBouncer in transaction-pooling mode so row locks on one hot concert do not starve other traffic.
- **Bounded Hold Batches & Deterministic Lock Ordering**: Cap max seats per hold (6 seats) and enforce ascending `seat_id` -> `booking_id` lock ordering to keep lock duration minimal and eliminate deadlocks.
- **Asynchronous Expiry Sweeper & Decoupled Payment Webhooks**: Run dedicated `cleanup_expired_holds` workers scanning indexed `hold_expires_at` batches, and process payment gateway webhooks idempotently with outbox/dead-letter queues.
