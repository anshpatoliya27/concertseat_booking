import threading
import uuid
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.db import IntegrityError, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking, BookingSeat, Customer
from bookings.views import sign_customer_id
from concerts.models import Concert, Seat, SeatSection
from payments.models import Payment


class BookingEngineTestCase(TransactionTestCase):
    def setUp(self):
        self.client = APIClient()
        self.concert = Concert.objects.create(
            title="Test Arena Show",
            artist="Test Artist",
            venue_name="Test Dome",
            city="New York",
            event_date=timezone.now() + timedelta(days=10),
        )
        self.other_concert = Concert.objects.create(
            title="Other Show",
            artist="Other Artist",
            venue_name="Other Arena",
            city="Boston",
            event_date=timezone.now() + timedelta(days=15),
        )
        self.section = SeatSection.objects.create(
            concert=self.concert,
            name="VIP",
            price=Decimal("200.00"),
            color_hex="#A855F7",
            display_order=1,
        )
        self.other_section = SeatSection.objects.create(
            concert=self.other_concert,
            name="General",
            price=Decimal("80.00"),
            color_hex="#10B981",
            display_order=1,
        )
        self.seats = [
            Seat.objects.create(
                concert=self.concert,
                section=self.section,
                row_label="A",
                seat_number=i,
            )
            for i in range(1, 9)
        ]
        self.other_seat = Seat.objects.create(
            concert=self.other_concert,
            section=self.other_section,
            row_label="A",
            seat_number=1,
        )
        self.user1 = Customer.objects.create(name="Alice", email="alice@example.com")
        self.user2 = Customer.objects.create(name="Bob", email="bob@example.com")

    def _hold(self, customer, seat_ids, idempotency_key=None, client=None):
        c = client or self.client
        headers = {"HTTP_X_SESSION_TOKEN": sign_customer_id(customer.id)}
        if idempotency_key:
            headers["HTTP_IDEMPOTENCY_KEY"] = idempotency_key
        return c.post(
            "/api/v1/bookings/hold/",
            {"concert_id": str(self.concert.id), "seat_ids": [str(s) for s in seat_ids]},
            format="json",
            **headers,
        )

    def _pay(self, customer, booking_id, idempotency_key=None, simulate_failure=False):
        headers = {"HTTP_X_SESSION_TOKEN": sign_customer_id(customer.id)}
        if idempotency_key:
            headers["HTTP_IDEMPOTENCY_KEY"] = idempotency_key
        return self.client.post(
            f"/api/v1/bookings/{booking_id}/pay/",
            {"simulate_failure": simulate_failure},
            format="json",
            **headers,
        )

    def test_1_successful_seat_hold(self):
        resp = self._hold(self.user1, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["status"], Booking.Status.PENDING_PAYMENT)
        self.assertEqual(Decimal(resp.data["total_amount"]), Decimal("200.00"))

        self.seats[0].refresh_from_db()
        self.assertEqual(self.seats[0].status, Seat.Status.HELD)
        self.assertEqual(self.seats[0].held_by_id, self.user1.id)
        self.assertTrue(
            BookingSeat.objects.filter(seat=self.seats[0], is_active=True).exists()
        )

    def test_2_real_threaded_same_seat_race(self):
        num_threads = 10
        users = [Customer.objects.create(name=f"Racer {i}") for i in range(num_threads)]
        barrier = threading.Barrier(num_threads)
        results = []
        lock = threading.Lock()
        target_seat_id = self.seats[0].id

        def worker(cust):
            connections.close_all()
            c = APIClient()
            barrier.wait()
            try:
                resp = self._hold(
                    cust, [target_seat_id], idempotency_key=str(uuid.uuid4()), client=c
                )
                code = resp.status_code
            finally:
                connections.close_all()
            with lock:
                results.append(code)

        threads = [threading.Thread(target=worker, args=(u,)) for u in users]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(results.count(201), 1)
        self.assertEqual(results.count(409), num_threads - 1)
        self.assertEqual(BookingSeat.objects.filter(seat_id=target_seat_id, is_active=True).count(), 1)

    def test_3_multiple_seat_all_or_nothing_and_validation(self):
        # Max 6 seats per hold
        resp_over = self._hold(
            self.user1, [s.id for s in self.seats[:7]], idempotency_key=str(uuid.uuid4())
        )
        self.assertEqual(resp_over.status_code, 400)

        # Reject duplicate seat IDs
        resp_dup = self._hold(
            self.user1, [self.seats[0].id, self.seats[0].id], idempotency_key=str(uuid.uuid4())
        )
        self.assertEqual(resp_dup.status_code, 400)

        # Reject wrong-concert seat ID
        resp_wrong = self._hold(
            self.user1, [self.other_seat.id], idempotency_key=str(uuid.uuid4())
        )
        self.assertEqual(resp_wrong.status_code, 400)

        # User 1 holds seat 0
        resp1 = self._hold(self.user1, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(resp1.status_code, 201)

        # User 2 tries [seat 0, seat 1] -> 409, seat 1 remains AVAILABLE
        resp2 = self._hold(
            self.user2, [self.seats[0].id, self.seats[1].id], idempotency_key=str(uuid.uuid4())
        )
        self.assertEqual(resp2.status_code, 409)
        self.seats[1].refresh_from_db()
        self.assertEqual(self.seats[1].status, Seat.Status.AVAILABLE)

    def test_4_hold_expiry_deactivates_booking_seat_and_never_releases_booked(self):
        # Confirm seat 2 as BOOKED first
        h_booked = self._hold(self.user1, [self.seats[2].id], idempotency_key=str(uuid.uuid4()))
        p_booked = self._pay(self.user1, h_booked.data["id"], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(p_booked.status_code, 200)

        # Hold seat 0 and expire it
        resp1 = self._hold(self.user1, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(resp1.status_code, 201)
        booking_id = resp1.data["id"]

        past = timezone.now() - timedelta(seconds=10)
        Seat.objects.filter(id=self.seats[0].id).update(hold_expires_at=past)
        Booking.objects.filter(id=booking_id).update(expires_at=past)

        # Lazy expiry during seat read
        seats_resp = self.client.get(f"/api/v1/concerts/{self.concert.id}/seats/")
        self.assertEqual(seats_resp.status_code, 200)

        self.seats[0].refresh_from_db()
        self.seats[2].refresh_from_db()
        self.assertEqual(self.seats[0].status, Seat.Status.AVAILABLE)
        self.assertEqual(self.seats[2].status, Seat.Status.BOOKED)
        self.assertFalse(
            BookingSeat.objects.get(booking_id=booking_id, seat=self.seats[0]).is_active
        )

        # User 2 can now hold seat 0 (creating a new active BookingSeat)
        resp2 = self._hold(self.user2, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(resp2.status_code, 201)

        # Cleanup command also respects BOOKED seats
        Seat.objects.filter(id=self.seats[0].id).update(hold_expires_at=past)
        Booking.objects.filter(id=resp2.data["id"]).update(expires_at=past)
        call_command("cleanup_expired_holds")
        self.seats[0].refresh_from_db()
        self.seats[2].refresh_from_db()
        self.assertEqual(self.seats[0].status, Seat.Status.AVAILABLE)
        self.assertEqual(self.seats[2].status, Seat.Status.BOOKED)

    def test_5_successful_simulated_payment(self):
        hold_resp = self._hold(
            self.user1, [self.seats[0].id, self.seats[1].id], idempotency_key=str(uuid.uuid4())
        )
        self.assertEqual(hold_resp.status_code, 201)
        booking_id = hold_resp.data["id"]

        pay_resp = self._pay(self.user1, booking_id, idempotency_key=str(uuid.uuid4()))
        self.assertEqual(pay_resp.status_code, 200)
        self.assertEqual(pay_resp.data["status"], Booking.Status.CONFIRMED)

        self.seats[0].refresh_from_db()
        self.seats[1].refresh_from_db()
        self.assertEqual(self.seats[0].status, Seat.Status.BOOKED)
        self.assertEqual(self.seats[1].status, Seat.Status.BOOKED)

    def test_6_payment_after_expiry_commits_cleanup_and_returns_410(self):
        hold_resp = self._hold(self.user1, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        booking_id = hold_resp.data["id"]

        past = timezone.now() - timedelta(seconds=5)
        Seat.objects.filter(id=self.seats[0].id).update(hold_expires_at=past)
        Booking.objects.filter(id=booking_id).update(expires_at=past)

        pay_resp = self._pay(self.user1, booking_id, idempotency_key=str(uuid.uuid4()))
        self.assertEqual(pay_resp.status_code, 410)

        self.seats[0].refresh_from_db()
        self.assertEqual(self.seats[0].status, Seat.Status.AVAILABLE)
        booking = Booking.objects.get(id=booking_id)
        self.assertEqual(booking.status, Booking.Status.EXPIRED)
        self.assertFalse(
            BookingSeat.objects.get(booking_id=booking_id, seat=self.seats[0]).is_active
        )
        self.assertEqual(Payment.objects.filter(booking_id=booking_id).count(), 0)

    def test_7_idempotency_replay_and_422_mismatch(self):
        idem_key = str(uuid.uuid4())
        resp1 = self._hold(self.user1, [self.seats[0].id], idempotency_key=idem_key)
        resp2 = self._hold(self.user1, [self.seats[0].id], idempotency_key=idem_key)
        self.assertEqual(resp1.status_code, 201)
        self.assertEqual(resp2.status_code, 201)
        self.assertEqual(resp1.data["id"], resp2.data["id"])

        # Same key, different payload -> 422
        resp_mismatch = self._hold(self.user1, [self.seats[1].id], idempotency_key=idem_key)
        self.assertEqual(resp_mismatch.status_code, 422)

        pay_key = str(uuid.uuid4())
        pay1 = self._pay(self.user1, resp1.data["id"], idempotency_key=pay_key)
        pay2 = self._pay(self.user1, resp1.data["id"], idempotency_key=pay_key)
        self.assertEqual(pay1.status_code, 200)
        self.assertEqual(pay2.status_code, 200)
        self.assertEqual(Payment.objects.filter(booking_id=resp1.data["id"]).count(), 1)

    def test_8_unique_active_booking_seat_constraint(self):
        hold1 = self._hold(self.user1, [self.seats[0].id], idempotency_key=str(uuid.uuid4()))
        self.assertEqual(hold1.status_code, 201)

        other_booking = Booking.objects.create(
            booking_reference="PS-TEST2",
            customer=self.user2,
            concert=self.concert,
            status=Booking.Status.PENDING_PAYMENT,
            total_amount=Decimal("200.00"),
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        with self.assertRaises(IntegrityError):
            BookingSeat.objects.create(
                booking=other_booking,
                seat=self.seats[0],
                price_at_booking=Decimal("200.00"),
                is_active=True,
            )

    def test_9_failed_payment_and_tampered_session_token(self):
        # Tampered session token -> 401
        bad_resp = self.client.post(
            "/api/v1/bookings/hold/",
            {"concert_id": str(self.concert.id), "seat_ids": [str(self.seats[3].id)]},
            format="json",
            HTTP_X_SESSION_TOKEN="invalid-token",
        )
        self.assertEqual(bad_resp.status_code, 401)

        hold_resp = self._hold(self.user1, [self.seats[3].id], idempotency_key=str(uuid.uuid4()))
        booking_id = hold_resp.data["id"]

        fail_resp = self._pay(
            self.user1, booking_id, idempotency_key=str(uuid.uuid4()), simulate_failure=True
        )
        self.assertEqual(fail_resp.status_code, 402)

        self.seats[3].refresh_from_db()
        self.assertEqual(self.seats[3].status, Seat.Status.HELD)

        ok_resp = self._pay(
            self.user1, booking_id, idempotency_key=str(uuid.uuid4()), simulate_failure=False
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.seats[3].refresh_from_db()
        self.assertEqual(self.seats[3].status, Seat.Status.BOOKED)
