import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api/client";

export default function BookingConfirmationPage() {
  const { bookingId } = useParams();
  const location = useLocation();
  const [booking, setBooking] = useState(location.state?.booking || null);
  const [loading, setLoading] = useState(!location.state?.booking);
  const [error, setError] = useState("");

  useEffect(() => {
    if (booking) return;
    let active = true;
    api
      .getBooking(bookingId)
      .then((data) => {
        if (active) setBooking(data);
      })
      .catch((err) => {
        if (active) setError(err.message || "Unable to load booking confirmation.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [booking, bookingId]);

  if (loading) {
    return (
      <div className="container" style={{ padding: "48px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
        Loading confirmation...
      </div>
    );
  }

  if (error || !booking) {
    return (
      <div className="container" style={{ padding: "48px 20px" }}>
        <div className="alert alert-error">{error || "Booking not found."}</div>
        <Link to="/bookings" className="btn btn-secondary">My Bookings</Link>
      </div>
    );
  }

  const latestPayment = booking.payments?.[0];

  return (
    <div className="container" style={{ maxWidth: 740, padding: "40px 20px 64px" }}>
      <div className="panel" style={{ borderColor: "rgba(16, 185, 129, 0.45)" }}>
        <div className="alert alert-success" style={{ marginBottom: 22 }}>
          Booking Confirmed! Your seats are permanently reserved.
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 12, marginBottom: 20 }}>
          <div>
            <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
              Booking Reference
            </div>
            <h1 style={{ fontSize: "2rem" }}>{booking.booking_reference}</h1>
          </div>
          <span className="status-pill status-confirmed">{booking.status}</span>
        </div>

        <div style={{ marginBottom: 20 }}>
          <div className="concert-artist">{booking.concert_artist}</div>
          <h2 style={{ fontSize: "1.3rem", margin: "4px 0" }}>{booking.concert_title}</h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {booking.concert_venue} • {booking.concert_city} •{" "}
            {new Date(booking.concert_date).toLocaleString(undefined, {
              dateStyle: "medium",
              timeStyle: "short",
            })}
          </p>
        </div>

        <div style={{ display: "grid", gap: 10, marginBottom: 22 }}>
          {booking.seats?.map((seat) => (
            <div
              key={seat.seat_id}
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
                <strong>Seat {seat.label}</strong> ({seat.section_name})
              </span>
              <span>${Number(seat.price_at_booking).toFixed(2)}</span>
            </div>
          ))}
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 12,
            padding: "16px 0",
            borderTop: "1px solid var(--border-subtle)",
            borderBottom: "1px solid var(--border-subtle)",
            marginBottom: 24,
          }}
        >
          <div>
            <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>Payment Status</div>
            <div style={{ fontWeight: 700, color: "#6ee7b7" }}>
              {latestPayment?.status || "SUCCEEDED"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>Transaction Ref</div>
            <div style={{ fontWeight: 600 }}>{latestPayment?.provider_ref || "SIMULATED"}</div>
          </div>
          <div>
            <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>Total Paid</div>
            <div style={{ fontWeight: 700, fontSize: "1.15rem" }}>
              ${Number(booking.total_amount).toFixed(2)}
            </div>
          </div>
        </div>

        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          <Link to="/bookings" className="btn btn-primary">
            View My Bookings
          </Link>
          <Link to="/" className="btn btn-secondary">
            Browse More Concerts
          </Link>
        </div>
      </div>
    </div>
  );
}
