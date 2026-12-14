from rest_framework import serializers
from bookings.models import Booking, BookingSeat, Customer
from payments.models import Payment


class CustomerSerializer(serializers.ModelSerializer):
    customer_id = serializers.UUIDField(source="id", read_only=True)

    class Meta:
        model = Customer
        fields = ["customer_id", "name", "email", "created_at"]


class BookingSeatSerializer(serializers.ModelSerializer):
    seat_id = serializers.UUIDField(source="seat.id", read_only=True)
    row_label = serializers.CharField(source="seat.row_label", read_only=True)
    seat_number = serializers.IntegerField(source="seat.seat_number", read_only=True)
    label = serializers.CharField(source="seat.label", read_only=True)
    section_name = serializers.CharField(source="seat.section.name", read_only=True)
    section_color = serializers.CharField(source="seat.section.color_hex", read_only=True)

    class Meta:
        model = BookingSeat
        fields = [
            "seat_id",
            "row_label",
            "seat_number",
            "label",
            "section_name",
            "section_color",
            "price_at_booking",
            "is_active",
        ]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "amount",
            "status",
            "provider_ref",
            "failure_reason",
            "created_at",
        ]


class BookingSerializer(serializers.ModelSerializer):
    concert_id = serializers.UUIDField(source="concert.id", read_only=True)
    concert_title = serializers.CharField(source="concert.title", read_only=True)
    concert_artist = serializers.CharField(source="concert.artist", read_only=True)
    concert_venue = serializers.CharField(source="concert.venue_name", read_only=True)
    concert_city = serializers.CharField(source="concert.city", read_only=True)
    concert_date = serializers.DateTimeField(source="concert.event_date", read_only=True)
    concert_poster = serializers.URLField(source="concert.poster_url", read_only=True)
    seats = BookingSeatSerializer(source="booking_seats", many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "booking_reference",
            "customer_id",
            "concert_id",
            "concert_title",
            "concert_artist",
            "concert_venue",
            "concert_city",
            "concert_date",
            "concert_poster",
            "status",
            "total_amount",
            "expires_at",
            "created_at",
            "confirmed_at",
            "seats",
            "payments",
        ]
