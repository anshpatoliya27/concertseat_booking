import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, generateIdempotencyKey } from "../api/client";
import CountdownTimer from "../components/CountdownTimer";

export default function CheckoutPage() {
  const { bookingId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [booking, setBooking] = useState(location.state?.booking || null);
  const [serverNow, setServerNow] = useState(location.state?.booking?.server_now || null);
  const [loading, setLoading] = useState(!location.state?.booking);
  const [processing, setProcessing] = useState(false);
  const [releasing, setReleasing] = useState(false);
  const [error, setError] = useState("");
  const [expired, setExpired] = useState(false);
  const paymentKeyRef = useRef(null);

  const fetchBooking = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.getBooking(bookingId);
      setBooking(data);
      setServerNow(data.server_now);
      if (data.status === "CONFIRMED") {
        navigate(`/bookings/${data.id}/confirmation`, { replace: true, state: { booking: data } });
      } else if (data.status === "EXPIRED" || data.status === "CANCELLED") {
        setExpired(true);
      }
    } catch (err) {
      setError(err.message || "Failed to load checkout details.");
    } finally {
      setLoading(false);
    }
  }, [bookingId, navigate]);

  useEffect(() => {
    if (!booking) {
      fetchBooking();
    } else if (booking.status === "EXPIRED" || booking.status === "CANCELLED") {
      setExpired(true);
    }
  }, [booking, fetchBooking]);

  const handleTimerExpire = useCallback(() => {
    setExpired(true);
    setError("Your 5-minute seat hold has expired. Unpaid seats have been released.");
  }, []);

  async function handlePay(simulateFailure = false) {
    if (processing || expired) return;
    setProcessing(true);
    setError("");

    if (!paymentKeyRef.current) {
      paymentKeyRef.current = generateIdempotencyKey();
    }

    try {
      const confirmed = await api.payBooking({
        bookingId,
        idempotencyKey: paymentKeyRef.current,
        simulateFailure,
      });
      navigate(`/bookings/${bookingId}/confirmation`, {
        replace: true,
        state: { booking: confirmed },
      });
    } catch (err) {
      // Clear idempotency key so a subsequent user click gets a fresh attempt
      paymentKeyRef.current = null;
      if (err.status === 410 || err.data?.code === "HOLD_EXPIRED") {
        setExpired(true);
      }
      setError(err.message || "Payment could not be completed.");
    } finally {
      setProcessing(false);
    }
  }

  async function handleRelease() {
    if (releasing) return;
    setReleasing(true);
    try {
      await api.releaseBooking(bookingId);
      navigate(`/concerts/${booking.concert_id}`);
    } catch (err) {
      setError(err.message || "Could not release seats.");
      setReleasing(false);
    }
  }

  if (loading) {
    return (
      <div className="container" style={{ padding: "48px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
        Loading checkout...
      </div>
    );
  }

  if (!booking) {
    return (
      <div className="container" style={{ padding: "48px 20px" }}>
        <div className="alert alert-error">{error || "Booking not found."}</div>
        <Link to="/" className="btn btn-secondary">Back to Concerts</Link>
      </div>
    );
  }

  return (
    <div className="container" style={{ maxWidth: 760, padding: "36px 20px 64px" }}>
      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
          <div>
            <span style={{ color: "var(--text-secondary)", fontSize: "0.84rem" }}>
              Booking Reference
            </span>
            <h1 style={{ fontSize: "1.8rem" }}>{booking.booking_reference}</h1>
          </div>
          <span className={`status-pill status-${booking.status.toLowerCase()}`}>
            {booking.status.replace("_", " ")}
          </span>
        </div>

        <CountdownTimer
          expiresAt={booking.expires_at}
          serverNow={serverNow}
          onExpire={handleTimerExpire}
        />

        {error && <div className="alert alert-error">{error}</div>}

        <div style={{ marginBottom: 22 }}>
          <div className="concert-artist">{booking.concert_artist}</div>
          <h2 style={{ fontSize: "1.25rem", margin: "4px 0" }}>{booking.concert_title}</h2>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.92rem" }}>
            {booking.concert_venue} • {booking.concert_city}
          </p>
        </div>

        <h3 style={{ fontSize: "1rem", marginBottom: 10 }}>Held Seats</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 20 }}>
          {booking.seats?.map((s) => (
            <div
              key={s.seat_id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                padding: "10px 14px",
                borderRadius: 8,
                background: "rgba(255,255,255,0.04)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <span>
                <strong>Seat {s.label}</strong> • {s.section_name}
              </span>
              <span>${Number(s.price_at_booking).toFixed(2)}</span>
            </div>
          ))}
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            padding: "16px 0",
            borderTop: "1px solid var(--border-subtle)",
            borderBottom: "1px solid var(--border-subtle)",
            marginBottom: 22,
          }}
        >
          <span style={{ fontSize: "1.05rem", color: "var(--text-secondary)" }}>Total Due</span>
          <span style={{ fontSize: "1.4rem", fontWeight: 700 }}>
            ${Number(booking.total_amount).toFixed(2)}
          </span>
        </div>

        {expired ? (
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <Link to={`/concerts/${booking.concert_id}`} className="btn btn-primary">
              Select Seats Again
            </Link>
            <Link to="/bookings" className="btn btn-secondary">
              View My Bookings
            </Link>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={processing || releasing}
              onClick={() => handlePay(false)}
            >
              {processing ? "Processing Simulated Payment..." : `Pay $${Number(booking.total_amount).toFixed(2)} (Simulated)`}
            </button>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ flex: 1 }}
                disabled={processing || releasing}
                onClick={() => handlePay(true)}
              >
                Simulate Payment Failure
              </button>
              <button
                type="button"
                className="btn btn-danger"
                style={{ flex: 1 }}
                disabled={processing || releasing}
                onClick={handleRelease}
              >
                {releasing ? "Releasing..." : "Cancel & Release Seats"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
