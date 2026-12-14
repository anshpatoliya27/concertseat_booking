import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useSession } from "../context/SessionContext";

export default function MyBookingsPage() {
  const { customer } = useSession();
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expandedId, setExpandedId] = useState(null);

  useEffect(() => {
    if (!customer?.customer_id) return;
    let active = true;
    setLoading(true);
    api
      .getBookings()
      .then((data) => {
        if (active) {
          setBookings(data.results || []);
          setError("");
        }
      })
      .catch((err) => {
        if (active) setError(err.message || "Failed to load booking history.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [customer?.customer_id]);

  return (
    <div className="container" style={{ maxWidth: 920, padding: "36px 20px 64px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24, flexWrap: "wrap", gap: 12 }}>
        <div>
          <h1 style={{ fontSize: "2rem" }}>My Bookings</h1>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.94rem" }}>
            Booking history for {customer?.name || "your session"}
          </p>
        </div>
        <Link to="/" className="btn btn-secondary">
          Explore Concerts
        </Link>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="panel" style={{ textAlign: "center", padding: 40, color: "var(--text-secondary)" }}>
          Loading your booking history...
        </div>
      ) : bookings.length === 0 ? (
        <div className="panel" style={{ textAlign: "center", padding: 48 }}>
          <h3 style={{ marginBottom: 8 }}>No bookings yet</h3>
          <p style={{ color: "var(--text-secondary)", marginBottom: 20 }}>
            Select a concert and hold your seats to see them appear here.
          </p>
          <Link to="/" className="btn btn-primary">
            Browse Concerts
          </Link>
        </div>
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {bookings.map((b) => {
            const isExpanded = expandedId === b.id;
            return (
              <div key={b.id} className="panel">
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: 12,
                  }}
                >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
                      <strong style={{ fontSize: "1.1rem" }}>{b.booking_reference}</strong>
                      <span className={`status-pill status-${b.status.toLowerCase()}`}>
                        {b.status.replace("_", " ")}
                      </span>
                    </div>
                    <div style={{ fontWeight: 600 }}>{b.concert_title} — {b.concert_artist}</div>
                    <div style={{ fontSize: "0.86rem", color: "var(--text-secondary)" }}>
                      {b.concert_venue} ({b.concert_city}) • {b.seats?.length || 0} seat(s) • $
                      {Number(b.total_amount).toFixed(2)}
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                    {b.status === "PENDING_PAYMENT" && (
                      <Link to={`/checkout/${b.id}`} className="btn btn-primary">
                        Complete Payment
                      </Link>
                    )}
                    {b.status === "CONFIRMED" && (
                      <Link to={`/bookings/${b.id}/confirmation`} className="btn btn-secondary">
                        Ticket
                      </Link>
                    )}
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setExpandedId(isExpanded ? null : b.id)}
                    >
                      {isExpanded ? "Hide Details" : "Details"}
                    </button>
                  </div>
                </div>

                {isExpanded && (
                  <div
                    style={{
                      marginTop: 16,
                      paddingTop: 14,
                      borderTop: "1px solid var(--border-subtle)",
                      fontSize: "0.9rem",
                    }}
                  >
                    <div style={{ color: "var(--text-secondary)", marginBottom: 8 }}>
                      Created: {new Date(b.created_at).toLocaleString()}
                      {b.confirmed_at && ` • Confirmed: ${new Date(b.confirmed_at).toLocaleString()}`}
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                      {b.seats?.map((s) => (
                        <span
                          key={s.seat_id}
                          style={{
                            padding: "5px 10px",
                            borderRadius: 6,
                            background: "rgba(255,255,255,0.06)",
                            border: "1px solid var(--border-subtle)",
                          }}
                        >
                          {s.label} ({s.section_name}) — ${Number(s.price_at_booking).toFixed(2)}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
