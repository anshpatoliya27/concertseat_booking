from django.urls import path
from bookings.views import (
    BookingDetailView,
    BookingListView,
    HoldSeatsView,
    PayBookingView,
    ReleaseBookingView,
    SessionInitView,
)

urlpatterns = [
    path("auth/session/", SessionInitView.as_view(), name="auth-session"),
    path("bookings/hold/", HoldSeatsView.as_view(), name="booking-hold"),
    path("bookings/<uuid:booking_id>/release/", ReleaseBookingView.as_view(), name="booking-release"),
    path("bookings/<uuid:booking_id>/pay/", PayBookingView.as_view(), name="booking-pay"),
    path("bookings/", BookingListView.as_view(), name="booking-list"),
    path("bookings/<uuid:booking_id>/", BookingDetailView.as_view(), name="booking-detail"),
]
