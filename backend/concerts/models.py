import uuid
from django.db import models


class Concert(models.Model):
    class Status(models.TextChoices):
        UPCOMING = "UPCOMING", "Upcoming"
        ON_SALE = "ON_SALE", "On Sale"
        SOLD_OUT = "SOLD_OUT", "Sold Out"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    artist = models.CharField(max_length=160)
    venue_name = models.CharField(max_length=200)
    city = models.CharField(max_length=100, db_index=True)
    event_date = models.DateTimeField(db_index=True)
    poster_url = models.URLField(max_length=500, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ON_SALE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["event_date"]

    def __str__(self):
        return f"{self.artist} — {self.title} ({self.city})"


class SeatSection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    concert = models.ForeignKey(
        Concert, related_name="sections", on_delete=models.CASCADE
    )
    name = models.CharField(max_length=60)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    color_hex = models.CharField(max_length=16, default="#7C3AED")
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["concert", "name"], name="unique_section_per_concert"
            )
        ]

    def __str__(self):
        return f"{self.concert.title} - {self.name} (${self.price})"


class Seat(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        HELD = "HELD", "Held"
        BOOKED = "BOOKED", "Booked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    concert = models.ForeignKey(
        Concert, related_name="seats", on_delete=models.CASCADE
    )
    section = models.ForeignKey(
        SeatSection, related_name="seats", on_delete=models.CASCADE
    )
    row_label = models.CharField(max_length=8)
    seat_number = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.AVAILABLE
    )
    held_by = models.ForeignKey(
        "bookings.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="held_seats",
    )
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["section__display_order", "row_label", "seat_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["concert", "row_label", "seat_number"],
                name="unique_concert_seat",
            )
        ]
        indexes = [
            models.Index(fields=["concert", "status"], name="idx_seat_concert_status"),
            models.Index(fields=["hold_expires_at"], name="idx_seat_hold_expires"),
        ]

    @property
    def label(self):
        return f"{self.row_label}{self.seat_number}"

    def __str__(self):
        return f"{self.concert.title} {self.label} ({self.status})"
