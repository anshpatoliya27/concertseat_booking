from django.urls import path
from concerts.views import ConcertDetailView, ConcertListView, ConcertSeatsView

urlpatterns = [
    path("concerts/", ConcertListView.as_view(), name="concert-list"),
    path("concerts/<uuid:concert_id>/", ConcertDetailView.as_view(), name="concert-detail"),
    path("concerts/<uuid:concert_id>/seats/", ConcertSeatsView.as_view(), name="concert-seats"),
]
