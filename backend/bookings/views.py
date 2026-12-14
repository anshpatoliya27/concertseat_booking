import uuid
from django.core.signing import BadSignature, Signer
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from bookings.models import Booking, Customer
from bookings.serializers import BookingSerializer, CustomerSerializer
from bookings.services import (
    BookingError,
    hold_seats,
    pay_booking,
    release_booking_hold,
    release_expired_holds,
)

_signer = Signer(salt="pulse-stage-session")


def sign_customer_id(customer_id):
    return _signer.sign(str(customer_id))


def unsign_session_token(token):
    if not token:
        return None
    try:
        raw_id = _signer.unsign(token)
        return uuid.UUID(raw_id)
    except (BadSignature, ValueError):
        return None


def extract_session_token(request):
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return request.headers.get("X-Session-Token", "").strip()


def _get_authenticated_customer(request):
    token = extract_session_token(request)
    if not token:
        return None, Response(
            {"detail": "Missing signed session token."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    customer_uuid = unsign_session_token(token)
    if not customer_uuid:
        return None, Response(
            {"detail": "Invalid or tampered session token."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    customer = Customer.objects.filter(id=customer_uuid).first()
    if not customer:
        return None, Response(
            {"detail": "Customer session not found."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return customer, None


class SessionInitView(APIView):
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        token = data.get("session_token") or extract_session_token(request)
        name = (data.get("name") or "").strip() or "Guest Fan"
        email = (data.get("email") or "").strip() or None

        customer = None
        if token:
            cid = unsign_session_token(token)
            if cid:
                customer = Customer.objects.filter(id=cid).first()

        if customer is None and email:
            customer = Customer.objects.filter(email__iexact=email).first()

        if customer is None:
            customer = Customer.objects.create(name=name, email=email)
        else:
            updated = False
            if name and name != "Guest Fan" and customer.name != name:
                customer.name = name
                updated = True
            if email and not customer.email:
                if not Customer.objects.filter(email__iexact=email).exclude(id=customer.id).exists():
                    customer.email = email
                    updated = True
            if updated:
                customer.save()

        payload = CustomerSerializer(customer).data
        payload["session_token"] = sign_customer_id(customer.id)
        return Response(payload, status=status.HTTP_200_OK)


class HoldSeatsView(APIView):
    def post(self, request):
        customer, err = _get_authenticated_customer(request)
        if err:
            return err

        concert_id = request.data.get("concert_id")
        seat_ids = request.data.get("seat_ids") or []
        idempotency_key = request.headers.get("Idempotency-Key")

        if not concert_id:
            return Response(
                {"detail": "concert_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            body, code, replayed = hold_seats(
                customer=customer,
                concert_id=concert_id,
                seat_ids=seat_ids,
                idempotency_key=idempotency_key,
            )
            resp = Response(body, status=code)
            if replayed:
                resp["X-Idempotent-Replay"] = "true"
            return resp
        except BookingError as exc:
            return Response({"detail": exc.message, **exc.extra}, status=exc.status_code)


class ReleaseBookingView(APIView):
    def post(self, request, booking_id):
        customer, err = _get_authenticated_customer(request)
        if err:
            return err

        try:
            result = release_booking_hold(customer=customer, booking_id=booking_id)
            return Response(result, status=status.HTTP_200_OK)
        except BookingError as exc:
            return Response({"detail": exc.message, **exc.extra}, status=exc.status_code)


class PayBookingView(APIView):
    def post(self, request, booking_id):
        customer, err = _get_authenticated_customer(request)
        if err:
            return err

        idempotency_key = request.headers.get("Idempotency-Key")
        simulate_failure = bool(
            isinstance(request.data, dict) and request.data.get("simulate_failure", False)
        )

        try:
            body, code, replayed = pay_booking(
                customer=customer,
                booking_id=booking_id,
                idempotency_key=idempotency_key,
                simulate_failure=simulate_failure,
            )
            resp = Response(body, status=code)
            if replayed:
                resp["X-Idempotent-Replay"] = "true"
            return resp
        except BookingError as exc:
            return Response({"detail": exc.message, **exc.extra}, status=exc.status_code)


class BookingListView(APIView):
    def get(self, request):
        customer, err = _get_authenticated_customer(request)
        if err:
            return err

        release_expired_holds()
        bookings = (
            Booking.objects.filter(customer=customer)
            .select_related("concert", "customer")
            .prefetch_related("booking_seats__seat__section", "payments")
        )
        return Response(
            {
                "server_now": timezone.now().isoformat(),
                "results": BookingSerializer(bookings, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class BookingDetailView(APIView):
    def get(self, request, booking_id):
        customer, err = _get_authenticated_customer(request)
        if err:
            return err

        release_expired_holds()
        booking = get_object_or_404(
            Booking.objects.select_related("concert", "customer").prefetch_related(
                "booking_seats__seat__section", "payments"
            ),
            id=booking_id,
            customer=customer,
        )
        data = BookingSerializer(booking).data
        data["server_now"] = timezone.now().isoformat()
        return Response(data, status=status.HTTP_200_OK)
