from django.core.management.base import BaseCommand
from bookings.services import release_expired_holds


class Command(BaseCommand):
    help = "Release all expired seat holds and mark expired pending bookings."

    def handle(self, *args, **options):
        released_seats, expired_bookings = release_expired_holds()
        self.stdout.write(
            self.style.SUCCESS(
                f"Cleanup complete: {released_seats} seat(s) released, {expired_bookings} booking(s) expired."
            )
        )
