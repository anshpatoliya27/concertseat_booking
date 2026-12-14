import hashlib
import json
import secrets
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.utils import timezone

from bookings.models import Booking, BookingSeat, IdempotencyRecord
from concerts.models import Concert, Seat
from payments.services import process_simulated_payment

MAX_SEATS_PER_HOLD = 6


class BookingError(Exception):
    def __init__(self, message, status_code=400, extra=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.extra = extra or {}


def _hash_payload(payload):
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _json_safe(data):
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def _generate_booking_reference():
    return f"PS-{secrets.token_hex(3).upper()}"


def _acquire_idempotency_record(customer, endpoint, key, req_hash):
    """
    Insert IdempotencyRecord first inside the active transaction so a concurrent
    duplicate blocks on the unique constraint / row lock, then replays the
    stored response. Returns (record, replayed_tuple_or_None).
    """
    if not key:
        return None, None

    try:
        with transaction.atomic():
            record = IdempotencyRecord.objects.create(
                customer=customer,
                endpoint=endpoint,
                key=key,
                request_hash=req_hash,
                response_status=0,
                response_body={},
            )
        return record, None
    except IntegrityError:
        existing = IdempotencyRecord.objects.select_for_update().get(
            customer=customer, endpoint=endpoint, key=key
        )
        if existing.request_hash != req_hash:
            raise BookingError(
                "Idempotency-Key reused with a different request payload.",
                status_code=422,
            )
        return existing, (existing.response_body, existing.response_status, True)


def release_expired_holds(concert_id=None):
    """
    Safely expire stale holds in PostgreSQL.
    Lock order: Seat rows (sorted by id) FIRST, then Booking rows (sorted by id).
    Never releases BOOKED seats.
    """
    now = timezone.now()
    with transaction.atomic():
        seat_qs = Seat.objects.select_for_update().filter(
            status=Seat.Status.HELD, hold_expires_at__lte=now
        )
        if concert_id is not None:
            seat_qs = seat_qs.filter(concert_id=concert_id)

        expired_seats = list(seat_qs.order_by("id"))
        expired_seat_ids = [s.id for s in expired_seats]

        booking_qs = Booking.objects.select_for_update().filter(
            status=Booking.Status.PENDING_PAYMENT, expires_at__lte=now
        )
        if concert_id is not None:
            booking_qs = booking_qs.filter(concert_id=concert_id)

        expired_bookings = list(booking_qs.order_by("id"))
        expired_booking_ids = [b.id for b in expired_bookings]

        if expired_booking_ids:
            BookingSeat.objects.filter(
                booking_id__in=expired_booking_ids,
                is_active=True,
                booking__status=Booking.Status.PENDING_PAYMENT,
            ).update(is_active=False)
            Booking.objects.filter(id__in=expired_booking_ids).update(
                status=Booking.Status.EXPIRED
            )

        if expired_seat_ids:
            BookingSeat.objects.filter(
                seat_id__in=expired_seat_ids,
                is_active=True,
                booking__status__in=[
                    Booking.Status.PENDING_PAYMENT,
                    Booking.Status.EXPIRED,
                    Booking.Status.CANCELLED,
                ],
            ).update(is_active=False)
            Seat.objects.filter(
                id__in=expired_seat_ids, status=Seat.Status.HELD
            ).update(
                status=Seat.Status.AVAILABLE,
                held_by=None,
                hold_expires_at=None,
                updated_at=now,
            )

    return len(expired_seat_ids), len(expired_booking_ids)


def _expire_stale_seat_holds_in_tx(locked_seats, now):
    """
    Lazy expiry inside an active transaction where Seat rows are ALREADY locked.
    Locks associated PENDING_PAYMENT Booking rows second (sorted by id),
    sets BookingSeat.is_active=False before any new BookingSeat is created,
    and never touches BOOKED seats.
    """
    stale_seat_ids = [
        s.id
        for s in locked_seats
        if s.status == Seat.Status.HELD and s.hold_expires_at and s.hold_expires_at <= now
    ]
    if not stale_seat_ids:
        return

    stale_bookings = list(
        Booking.objects.select_for_update()
        .filter(
            status=Booking.Status.PENDING_PAYMENT,
            booking_seats__seat_id__in=stale_seat_ids,
            booking_seats__is_active=True,
        )
        .distinct()
        .order_by("id")
    )
    stale_booking_ids = [b.id for b in stale_bookings]

    if stale_booking_ids:
        Booking.objects.filter(id__in=stale_booking_ids).update(
            status=Booking.Status.EXPIRED
        )

    BookingSeat.objects.filter(
        seat_id__in=stale_seat_ids,
        is_active=True,
        booking__status__in=[
            Booking.Status.PENDING_PAYMENT,
            Booking.Status.EXPIRED,
            Booking.Status.CANCELLED,
        ],
    ).update(is_active=False)

    for seat in locked_seats:
        if seat.id in stale_seat_ids and seat.status == Seat.Status.HELD:
            seat.status = Seat.Status.AVAILABLE
            seat.held_by = None
            seat.hold_expires_at = None


def hold_seats(customer, concert_id, seat_ids, idempotency_key=None):
    """
    Atomically hold 1..6 seats for HOLD_SECONDS.
    Lock order: Seat rows (sorted by id) FIRST, then stale Booking rows.
    """
    if not seat_ids or not isinstance(seat_ids, list):
        raise BookingError("Please select at least one seat.", status_code=400)

    if len(seat_ids) > MAX_SEATS_PER_HOLD:
        raise BookingError(
            f"You can hold at most {MAX_SEATS_PER_HOLD} seats per booking.",
            status_code=400,
        )

    try:
        parsed_ids = [str(uuid.UUID(str(sid))) for sid in seat_ids]
    except ValueError:
        raise BookingError("Invalid seat ID format.", status_code=400)

    if len(parsed_ids) != len(set(parsed_ids)):
        raise BookingError("Duplicate seat IDs are not allowed.", status_code=400)

    unique_sorted_ids = sorted(parsed_ids)
    endpoint = "POST:/api/v1/bookings/hold/"
    req_hash = _hash_payload({"concert_id": str(concert_id), "seat_ids": unique_sorted_ids})

    with transaction.atomic():
        record, replayed = _acquire_idempotency_record(
            customer, endpoint, idempotency_key, req_hash
        )
        if replayed is not None:
            return replayed

        concert = Concert.objects.filter(id=concert_id).first()
        if not concert:
            raise BookingError("Concert not found.", status_code=404)

        now = timezone.now()
        # Lock Seat rows sorted by id FIRST
        locked_seats = list(
            Seat.objects.select_for_update()
            .select_related("section")
            .filter(concert_id=concert.id, id__in=unique_sorted_ids)
            .order_by("id")
        )

        if len(locked_seats) != len(unique_sorted_ids):
            found_ids = {str(s.id) for s in locked_seats}
            invalid = [sid for sid in unique_sorted_ids if sid not in found_ids]
            raise BookingError(
                "One or more seat IDs do not belong to this concert.",
                status_code=400,
                extra={"invalid_seat_ids": invalid},
            )

        # Lazy expiry (locks stale Booking rows second & sets BookingSeat.is_active=False)
        _expire_stale_seat_holds_in_tx(locked_seats, now)

        unavailable = [
            {"id": str(s.id), "label": s.label, "status": s.status}
            for s in locked_seats
            if s.status != Seat.Status.AVAILABLE
        ]
        if unavailable:
            labels = ", ".join(u["label"] for u in unavailable)
            raise BookingError(
                f"Seats no longer available: {labels}.",
                status_code=409,
                extra={"unavailable_seats": unavailable},
            )

        hold_seconds = settings.HOLD_SECONDS
        expires_at = now + timedelta(seconds=hold_seconds)
        total_amount = sum((s.section.price for s in locked_seats), Decimal("0.00"))

        booking = Booking.objects.create(
            booking_reference=_generate_booking_reference(),
            customer=customer,
            concert=concert,
            status=Booking.Status.PENDING_PAYMENT,
            total_amount=total_amount,
            expires_at=expires_at,
            idempotency_key=idempotency_key,
        )

        BookingSeat.objects.bulk_create(
            [
                BookingSeat(
                    booking=booking,
                    seat=seat,
                    price_at_booking=seat.section.price,
                    is_active=True,
                )
                for seat in locked_seats
            ]
        )

        Seat.objects.filter(id__in=[s.id for s in locked_seats]).update(
            status=Seat.Status.HELD,
            held_by=customer,
            hold_expires_at=expires_at,
            updated_at=now,
        )

        from bookings.serializers import BookingSerializer

        booking = (
            Booking.objects.select_related("concert", "customer")
            .prefetch_related("booking_seats__seat__section", "payments")
            .get(id=booking.id)
        )
        response_body = _json_safe(BookingSerializer(booking).data)
        response_body["server_now"] = now.isoformat()

        if record is not None:
            record.response_status = 201
            record.response_body = response_body
            record.save(update_fields=["response_status", "response_body"])

    return response_body, 201, False


def release_booking_hold(customer, booking_id):
    """
    Manually release an active PENDING_PAYMENT hold.
    Lock order: Seat rows (sorted by id) FIRST, then Booking row.
    """
    now = timezone.now()
    with transaction.atomic():
        locked_seats = list(
            Seat.objects.select_for_update()
            .filter(booking_seats__booking_id=booking_id)
            .order_by("id")
        )
        booking = (
            Booking.objects.select_for_update()
            .filter(id=booking_id)
            .order_by("id")
            .first()
        )
        if not booking:
            raise BookingError("Booking not found.", status_code=404)
        if booking.customer_id != customer.id:
            raise BookingError("You do not have permission to modify this booking.", status_code=403)
        if booking.status == Booking.Status.CONFIRMED:
            raise BookingError("Confirmed bookings cannot be released.", status_code=409)

        released_count = 0
        if booking.status == Booking.Status.PENDING_PAYMENT:
            BookingSeat.objects.filter(booking=booking, is_active=True).update(
                is_active=False
            )
            for seat in locked_seats:
                if seat.status == Seat.Status.HELD and seat.held_by_id == customer.id:
                    seat.status = Seat.Status.AVAILABLE
                    seat.held_by = None
                    seat.hold_expires_at = None
                    seat.updated_at = now
                    seat.save(
                        update_fields=["status", "held_by", "hold_expires_at", "updated_at"]
                    )
                    released_count += 1

            booking.status = (
                Booking.Status.EXPIRED
                if booking.expires_at <= now
                else Booking.Status.CANCELLED
            )
            booking.save(update_fields=["status"])

    return {
        "booking_id": str(booking.id),
        "status": booking.status,
        "released_seats": released_count,
    }


def pay_booking(customer, booking_id, idempotency_key=None, simulate_failure=False):
    """
    Complete simulated payment for an active hold inside a single atomic transaction.
    Lock order: Seat rows (sorted by id) FIRST, then Booking row.
    If hold expired, saves EXPIRED + releases HELD seats + sets BookingSeat.is_active=False,
    COMMITS, and returns (error_body, 410, False) without raising.
    """
    endpoint = f"POST:/api/v1/bookings/{booking_id}/pay/"
    req_hash = _hash_payload(
        {"booking_id": str(booking_id), "simulate_failure": bool(simulate_failure)}
    )

    with transaction.atomic():
        record, replayed = _acquire_idempotency_record(
            customer, endpoint, idempotency_key, req_hash
        )
        if replayed is not None:
            return replayed

        # Lock Seat rows sorted by id FIRST, then Booking row
        locked_seats = list(
            Seat.objects.select_for_update()
            .filter(booking_seats__booking_id=booking_id)
            .order_by("id")
        )
        booking = (
            Booking.objects.select_for_update()
            .select_related("concert")
            .filter(id=booking_id)
            .order_by("id")
            .first()
        )
        if not booking:
            raise BookingError("Booking not found.", status_code=404)
        if booking.customer_id != customer.id:
            raise BookingError("You do not have permission to pay for this booking.", status_code=403)

        now = timezone.now()

        if booking.status == Booking.Status.CONFIRMED:
            raise BookingError("This booking has already been confirmed.", status_code=409)

        if booking.status != Booking.Status.PENDING_PAYMENT:
            raise BookingError(
                f"Booking is {booking.status.lower()} and cannot be paid.",
                status_code=409,
            )

        # Hold expired -> save EXPIRED, deactivate BookingSeat, release HELD seats, COMMIT, return 410
        if now >= booking.expires_at:
            booking.status = Booking.Status.EXPIRED
            booking.save(update_fields=["status"])
            BookingSeat.objects.filter(booking=booking, is_active=True).update(
                is_active=False
            )
            for seat in locked_seats:
                if seat.status == Seat.Status.HELD and seat.held_by_id == customer.id:
                    seat.status = Seat.Status.AVAILABLE
                    seat.held_by = None
                    seat.hold_expires_at = None
                    seat.updated_at = now
                    seat.save(
                        update_fields=["status", "held_by", "hold_expires_at", "updated_at"]
                    )

            error_body = {
                "detail": "Your seat hold has expired. The seats have been released.",
                "code": "HOLD_EXPIRED",
                "booking_id": str(booking.id),
                "status": booking.status,
            }
            if record is not None:
                record.response_status = 410
                record.response_body = error_body
                record.save(update_fields=["response_status", "response_body"])
            return error_body, 410, False

        expected_count = booking.booking_seats.count()
        invalid_seats = [
            s.label
            for s in locked_seats
            if s.status != Seat.Status.HELD
            or s.held_by_id != customer.id
            or (s.hold_expires_at and s.hold_expires_at <= now)
        ]
        if len(locked_seats) != expected_count or invalid_seats:
            raise BookingError(
                "One or more seats are no longer held by your session.",
                status_code=409,
                extra={"invalid_seats": invalid_seats},
            )

        payment = process_simulated_payment(
            booking=booking,
            idempotency_key=idempotency_key,
            simulate_failure=simulate_failure,
        )

        if payment.status == payment.Status.FAILED:
            from bookings.serializers import BookingSerializer

            booking_data = _json_safe(
                BookingSerializer(
                    Booking.objects.select_related("concert", "customer")
                    .prefetch_related("booking_seats__seat__section", "payments")
                    .get(id=booking.id)
                ).data
            )
            error_body = {
                "detail": payment.failure_reason or "Payment failed. Your seats remain held until expiry.",
                "code": "PAYMENT_FAILED",
                "booking": booking_data,
            }
            if record is not None:
                record.response_status = 402
                record.response_body = error_body
                record.save(update_fields=["response_status", "response_body"])
            return error_body, 402, False

        booking.status = Booking.Status.CONFIRMED
        booking.confirmed_at = now
        booking.save(update_fields=["status", "confirmed_at"])

        Seat.objects.filter(id__in=[s.id for s in locked_seats]).update(
            status=Seat.Status.BOOKED,
            held_by=None,
            hold_expires_at=None,
            updated_at=now,
        )

        from bookings.serializers import BookingSerializer

        booking = (
            Booking.objects.select_related("concert", "customer")
            .prefetch_related("booking_seats__seat__section", "payments")
            .get(id=booking.id)
        )
        response_body = _json_safe(BookingSerializer(booking).data)
        response_body["server_now"] = now.isoformat()

        if record is not None:
            record.response_status = 200
            record.response_body = response_body
            record.save(update_fields=["response_status", "response_body"])

    return response_body, 200, False
