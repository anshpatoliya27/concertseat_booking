import uuid
from django.db import models
from django.db.models import Q


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120, default="Guest Fan")
    email = models.EmailField(unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.id})"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending Payment"
        CONFIRMED = "CONFIRMED", "Confirmed"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking_reference = models.CharField(max_length=16, unique=True, db_index=True)
    customer = models.ForeignKey(
        Customer, related_name="bookings", on_delete=models.CASCADE
    )
    concert = models.ForeignKey(
        "concerts.Concert", related_name="bookings", on_delete=models.CASCADE
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    expires_at = models.DateTimeField()
    idempotency_key = models.CharField(max_length=128, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="unique_booking_idempotency_per_customer",
            )
        ]
        indexes = [
            models.Index(
                fields=["customer", "created_at"], name="idx_booking_customer_created"
            ),
            models.Index(
                fields=["status", "expires_at"], name="idx_booking_status_expires"
            ),
        ]

    def __str__(self):
        return f"{self.booking_reference} ({self.status})"


class BookingSeat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(
        Booking, related_name="booking_seats", on_delete=models.CASCADE
    )
    seat = models.ForeignKey(
        "concerts.Seat", related_name="booking_seats", on_delete=models.CASCADE
    )
    price_at_booking = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "seat"], name="unique_seat_per_booking"
            ),
            models.UniqueConstraint(
                fields=["seat"],
                condition=Q(is_active=True),
                name="unique_active_booking_per_seat",
            ),
        ]

    def __str__(self):
        return f"{self.booking.booking_reference} -> {self.seat.label}"


class IdempotencyRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, related_name="idempotency_records"
    )
    endpoint = models.CharField(max_length=128)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveIntegerField(default=0)
    response_body = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "endpoint", "key"],
                name="unique_idempotency_record",
            )
        ]

    def __str__(self):
        return f"{self.endpoint} [{self.key}]"
