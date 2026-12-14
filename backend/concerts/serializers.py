from rest_framework import serializers
from concerts.models import Concert, Seat, SeatSection


class SeatSectionSerializer(serializers.ModelSerializer):
    available_count = serializers.SerializerMethodField()
    total_count = serializers.SerializerMethodField()

    class Meta:
        model = SeatSection
        fields = [
            "id",
            "name",
            "price",
            "color_hex",
            "display_order",
            "available_count",
            "total_count",
        ]

    def get_available_count(self, obj):
        return getattr(obj, "available_count_val", obj.seats.filter(status=Seat.Status.AVAILABLE).count())

    def get_total_count(self, obj):
        return getattr(obj, "total_count_val", obj.seats.count())


class ConcertListSerializer(serializers.ModelSerializer):
    starting_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )
    available_seats_count = serializers.IntegerField(read_only=True)
    total_seats_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Concert
        fields = [
            "id",
            "title",
            "artist",
            "venue_name",
            "city",
            "event_date",
            "poster_url",
            "description",
            "status",
            "starting_price",
            "available_seats_count",
            "total_seats_count",
        ]


class ConcertDetailSerializer(ConcertListSerializer):
    sections = SeatSectionSerializer(many=True, read_only=True)

    class Meta(ConcertListSerializer.Meta):
        fields = ConcertListSerializer.Meta.fields + ["sections"]


class SeatSerializer(serializers.ModelSerializer):
    section_id = serializers.UUIDField(source="section.id", read_only=True)
    section_name = serializers.CharField(source="section.name", read_only=True)
    section_color = serializers.CharField(source="section.color_hex", read_only=True)
    price = serializers.DecimalField(
        source="section.price", max_digits=10, decimal_places=2, read_only=True
    )
    label = serializers.CharField(read_only=True)
    is_held_by_me = serializers.SerializerMethodField()

    class Meta:
        model = Seat
        fields = [
            "id",
            "section_id",
            "section_name",
            "section_color",
            "price",
            "row_label",
            "seat_number",
            "label",
            "status",
            "held_by_id",
            "hold_expires_at",
            "is_held_by_me",
        ]

    def get_is_held_by_me(self, obj):
        customer_id = self.context.get("customer_id")
        if not customer_id or obj.status != Seat.Status.HELD or not obj.held_by_id:
            return False
        return str(obj.held_by_id) == str(customer_id)
