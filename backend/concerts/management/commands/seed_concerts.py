from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from concerts.models import Concert, Seat, SeatSection


CONCERTS_DATA = [
    {
        "title": "NEON HORIZON WORLD TOUR",
        "artist": "AURORA PULSE",
        "venue_name": "Madison Square Garden",
        "city": "New York",
        "days_ahead": 21,
        "poster_url": "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?auto=format&fit=crop&w=1200&q=80",
        "description": "An immersive synth-wave and orchestral electronic arena experience featuring 360-degree laser choreography and live analog modular ensembles.",
        "sections": [
            {"name": "VIP", "price": Decimal("299.00"), "color": "#A855F7", "rows": ["A", "B"], "seats_per_row": 8, "order": 1},
            {"name": "Premium", "price": Decimal("169.00"), "color": "#3B82F6", "rows": ["C", "D", "E"], "seats_per_row": 10, "order": 2},
            {"name": "General", "price": Decimal("89.00"), "color": "#10B981", "rows": ["F", "G", "H"], "seats_per_row": 12, "order": 3},
        ],
    },
    {
        "title": "MIDNIGHT ECLIPSE LIVE",
        "artist": "KAIRO & THE VELVET ECHO",
        "venue_name": "The O2 Arena",
        "city": "London",
        "days_ahead": 34,
        "poster_url": "https://images.unsplash.com/photo-1501386761578-eac5c94b800a?auto=format&fit=crop&w=1200&q=80",
        "description": "Alt-rock anthems meet cinematic string arrangements under a custom suspended LED monolith.",
        "sections": [
            {"name": "VIP", "price": Decimal("249.00"), "color": "#A855F7", "rows": ["A", "B"], "seats_per_row": 8, "order": 1},
            {"name": "Premium", "price": Decimal("145.00"), "color": "#3B82F6", "rows": ["C", "D", "E"], "seats_per_row": 10, "order": 2},
            {"name": "General", "price": Decimal("75.00"), "color": "#10B981", "rows": ["F", "G", "H"], "seats_per_row": 12, "order": 3},
        ],
    },
    {
        "title": "SOLARIS SYMPHONIC NIGHT",
        "artist": "ELENA VOSS",
        "venue_name": "Hollywood Bowl",
        "city": "Los Angeles",
        "days_ahead": 45,
        "poster_url": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?auto=format&fit=crop&w=1200&q=80",
        "description": "Open-air nocturnal performance blending neo-classical piano, spatial audio, and contemporary electronic percussion.",
        "sections": [
            {"name": "VIP", "price": Decimal("320.00"), "color": "#A855F7", "rows": ["A", "B"], "seats_per_row": 8, "order": 1},
            {"name": "Premium", "price": Decimal("185.00"), "color": "#3B82F6", "rows": ["C", "D", "E"], "seats_per_row": 10, "order": 2},
            {"name": "General", "price": Decimal("95.00"), "color": "#10B981", "rows": ["F", "G", "H"], "seats_per_row": 12, "order": 3},
        ],
    },
    {
        "title": "AFTERGLOW STADIUM FINALE",
        "artist": "NOCTURNE COLLECTIVE",
        "venue_name": "Tokyo Dome",
        "city": "Tokyo",
        "days_ahead": 60,
        "poster_url": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?auto=format&fit=crop&w=1200&q=80",
        "description": "Closing night of the global Afterglow tour with guest vocalists, pyrotechnics, and panoramic stage design.",
        "sections": [
            {"name": "VIP", "price": Decimal("279.00"), "color": "#A855F7", "rows": ["A", "B"], "seats_per_row": 8, "order": 1},
            {"name": "Premium", "price": Decimal("159.00"), "color": "#3B82F6", "rows": ["C", "D", "E"], "seats_per_row": 10, "order": 2},
            {"name": "General", "price": Decimal("79.00"), "color": "#10B981", "rows": ["F", "G", "H"], "seats_per_row": 12, "order": 3},
        ],
    },
]


class Command(BaseCommand):
    help = "Seed realistic demo concerts, sections, and seats."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing concerts before seeding.",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            Concert.objects.all().delete()
            self.stdout.write(self.style.WARNING("Cleared existing concerts."))

        if Concert.objects.exists():
            self.stdout.write(
                self.style.NOTICE("Concerts already exist. Use --reset to re-seed.")
            )
            return

        now = timezone.now()
        total_seats = 0

        for item in CONCERTS_DATA:
            concert = Concert.objects.create(
                title=item["title"],
                artist=item["artist"],
                venue_name=item["venue_name"],
                city=item["city"],
                event_date=now + timedelta(days=item["days_ahead"]),
                poster_url=item["poster_url"],
                description=item["description"],
                status=Concert.Status.ON_SALE,
            )

            seats_to_create = []
            for sec in item["sections"]:
                section = SeatSection.objects.create(
                    concert=concert,
                    name=sec["name"],
                    price=sec["price"],
                    color_hex=sec["color"],
                    display_order=sec["order"],
                )
                for row_label in sec["rows"]:
                    for num in range(1, sec["seats_per_row"] + 1):
                        seats_to_create.append(
                            Seat(
                                concert=concert,
                                section=section,
                                row_label=row_label,
                                seat_number=num,
                                status=Seat.Status.AVAILABLE,
                            )
                        )

            Seat.objects.bulk_create(seats_to_create)
            total_seats += len(seats_to_create)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Seeded '{concert.title}' in {concert.city} ({len(seats_to_create)} seats)"
                )
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {len(CONCERTS_DATA)} concerts, {total_seats} total seats."
            )
        )
