from django.conf import settings
from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.services import release_expired_holds
from bookings.views import extract_session_token, unsign_session_token
from concerts.models import Concert, Seat
from concerts.serializers import (
    ConcertDetailSerializer,
    ConcertListSerializer,
    SeatSectionSerializer,
    SeatSerializer,
)


def _annotated_concerts_queryset():
    return Concert.objects.annotate(
        starting_price=Min("sections__price"),
        total_seats_count=Count("seats", distinct=True),
        available_seats_count=Count(
            "seats",
            filter=Q(seats__status=Seat.Status.AVAILABLE),
            distinct=True,
        ),
    )


class ConcertListView(APIView):
    def get(self, request):
        release_expired_holds()
        qs = _annotated_concerts_queryset()
        serializer = ConcertListSerializer(qs, many=True)
        return Response({"results": serializer.data})


class ConcertDetailView(APIView):
    def get(self, request, concert_id):
        release_expired_holds(concert_id=concert_id)
        concert = get_object_or_404(_annotated_concerts_queryset(), id=concert_id)
        serializer = ConcertDetailSerializer(concert)
        return Response(serializer.data)


class ConcertSeatsView(APIView):
    def get(self, request, concert_id):
        concert = get_object_or_404(Concert, id=concert_id)
        release_expired_holds(concert_id=concert.id)

        token = extract_session_token(request)
        customer_id = unsign_session_token(token)

        sections = concert.sections.annotate(
            total_count_val=Count("seats", distinct=True),
            available_count_val=Count(
                "seats",
                filter=Q(seats__status=Seat.Status.AVAILABLE),
                distinct=True,
            ),
        )
        seats = concert.seats.select_related("section").all()

        return Response(
            {
                "concert_id": str(concert.id),
                "server_now": timezone.now().isoformat(),
                "hold_duration_seconds": settings.HOLD_SECONDS,
                "sections": SeatSectionSerializer(sections, many=True).data,
                "seats": SeatSerializer(
                    seats, many=True, context={"customer_id": customer_id}
                ).data,
            },
            status=status.HTTP_200_OK,
        )
