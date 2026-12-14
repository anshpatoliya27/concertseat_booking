import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, generateIdempotencyKey } from "../api/client";
import { useSession } from "../context/SessionContext";

export default function ConcertDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { customer } = useSession();

  const [concert, setConcert] = useState(null);
  const [sections, setSections] = useState([]);
  const [seats, setSeats] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const holdIdempotencyRef = useRef(null);

  const loadData = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError("");
      try {
        const [concertData, seatsData] = await Promise.all([
          api.getConcert(id),
          api.getConcertSeats(id),
        ]);
        setConcert(concertData);
        setSections(seatsData.sections || []);
        setSeats(seatsData.seats || []);

        // Deselect any seat that is no longer available on the server
        const availableSet = new Set(
          (seatsData.seats || [])
            .filter((s) => s.status === "AVAILABLE")
            .map((s) => s.id)
        );
        setSelectedIds((prev) => prev.filter((sid) => availableSet.has(sid)));
      } catch (err) {
        setError(err.message || "Failed to load concert seat map.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [id]
  );

  useEffect(() => {
    loadData(false);
  }, [loadData, customer?.customer_id]);

  // Reset idempotency key whenever the seat selection changes
  useEffect(() => {
    holdIdempotencyRef.current = null;
  }, [selectedIds]);

  const groupedSeats = useMemo(() => {
    return sections.map((sec) => {
      const secSeats = seats.filter((s) => s.section_id === sec.id);
      const rowsMap = new Map();
      for (const seat of secSeats) {
        if (!rowsMap.has(seat.row_label)) rowsMap.set(seat.row_label, []);
        rowsMap.get(seat.row_label).push(seat);
      }
      return {
        ...sec,
        rows: Array.from(rowsMap.entries()),
      };
    });
  }, [sections, seats]);

  const selectedSeats = useMemo(
    () => seats.filter((s) => selectedIds.includes(s.id)),
    [seats, selectedIds]
  );

  const totalPrice = useMemo(
    () => selectedSeats.reduce((sum, s) => sum + Number(s.price), 0),
    [selectedSeats]
  );

  function toggleSeat(seat) {
    if (seat.status !== "AVAILABLE") return;
    setError("");
    setSelectedIds((prev) => {
      if (prev.includes(seat.id)) {
        return prev.filter((item) => item !== seat.id);
      }
      if (prev.length >= 6) {
        setError("You can select at most 6 seats per hold.");
        return prev;
      }
      return [...prev, seat.id];
    });
  }

  async function handleHoldSeats() {
    if (selectedIds.length === 0 || submitting) return;
    setSubmitting(true);
    setError("");

    if (!holdIdempotencyRef.current) {
      holdIdempotencyRef.current = generateIdempotencyKey();
    }

    try {
      const booking = await api.holdSeats({
        concertId: id,
        seatIds: selectedIds,
        idempotencyKey: holdIdempotencyRef.current,
      });
      navigate(`/checkout/${booking.id}`, { state: { booking } });
    } catch (err) {
      holdIdempotencyRef.current = null;
      setError(err.message || "Could not hold selected seats.");
      if (err.status === 409) {
        await loadData(true);
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="container" style={{ padding: "48px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
        Loading venue seating map...
      </div>
    );
  }

  if (!concert) {
    return (
      <div className="container" style={{ padding: "48px 20px" }}>
        <div className="alert alert-error">{error || "Concert not found."}</div>
        <Link to="/" className="btn btn-secondary">Back to Concerts</Link>
      </div>
    );
  }

  return (
    <div className="container">
      <div style={{ paddingTop: 24 }}>
        <Link to="/" style={{ color: "var(--text-secondary)", fontSize: "0.9rem" }}>
          ← Back to Concerts
        </Link>
      </div>

      <div className="panel" style={{ marginTop: 16 }}>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 16, alignItems: "center" }}>
          <div>
            <div className="concert-artist">{concert.artist}</div>
            <h1 style={{ fontSize: "clamp(1.6rem, 3vw, 2.3rem)", margin: "4px 0 6px" }}>
              {concert.title}
            </h1>
            <p style={{ color: "var(--text-secondary)" }}>
              {concert.venue_name} • {concert.city} •{" "}
              {new Date(concert.event_date).toLocaleString(undefined, {
                dateStyle: "medium",
                timeStyle: "short",
              })}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => loadData(true)}
            disabled={refreshing}
          >
            {refreshing ? "Refreshing..." : "Refresh Availability"}
          </button>
        </div>
        {concert.description && (
          <p style={{ color: "var(--text-secondary)", marginTop: 14, maxWidth: 820 }}>
            {concert.description}
          </p>
        )}
      </div>

      <div className="detail-layout">
        <div className="panel">
          <div className="stage-banner">STAGE / MAIN PERFORMANCE ARENA</div>

          <div className="seat-legend">
            <div className="legend-item">
              <span className="legend-dot" style={{ background: "var(--seat-available)" }} />
              <span>Available</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: "var(--seat-selected)" }} />
              <span>Selected by You</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: "var(--seat-held)" }} />
              <span>Held (5-min Lock)</span>
            </div>
            <div className="legend-item">
              <span className="legend-dot" style={{ background: "var(--seat-booked)" }} />
              <span>Booked</span>
            </div>
          </div>

          {error && <div className="alert alert-error">{error}</div>}

          {groupedSeats.map((section) => (
            <div key={section.id} className="section-block">
              <div className="section-header">
                <div className="section-badge">
                  <span
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: "50%",
                      background: section.color_hex,
                    }}
                  />
                  <span>{section.name} Section</span>
                </div>
                <span style={{ color: "var(--text-secondary)", fontWeight: 600 }}>
                  ${Number(section.price).toFixed(2)} / seat
                </span>
              </div>

              {section.rows.map(([rowLabel, rowSeats]) => (
                <div key={rowLabel} className="seat-row">
                  <span className="row-label">{rowLabel}</span>
                  {rowSeats.map((seat) => {
                    const isSelected = selectedIds.includes(seat.id);
                    const cls = isSelected
                      ? "selected"
                      : seat.status === "AVAILABLE"
                      ? "available"
                      : seat.status === "HELD"
                      ? "held"
                      : "booked";
                    const title = `${seat.label} (${seat.section_name} - $${seat.price}) • ${
                      isSelected
                        ? "Selected"
                        : seat.is_held_by_me
                        ? "Held by your session"
                        : seat.status
                    }`;
                    return (
                      <button
                        key={seat.id}
                        type="button"
                        className={`seat-btn ${cls}`}
                        disabled={seat.status !== "AVAILABLE"}
                        onClick={() => toggleSeat(seat)}
                        title={title}
                      >
                        {seat.seat_number}
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          ))}
        </div>

        <aside className="panel" style={{ position: "sticky", top: 90 }}>
          <h3 style={{ marginBottom: 14 }}>Your Selection</h3>
          {selectedSeats.length === 0 ? (
            <p style={{ color: "var(--text-secondary)", fontSize: "0.92rem", marginBottom: 20 }}>
              Click green seats on the map to select them. Selected seats will be held exclusively for 5 minutes while you complete checkout.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 20 }}>
              {selectedSeats.map((seat) => (
                <div
                  key={seat.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "10px 12px",
                    borderRadius: 8,
                    background: "rgba(255,255,255,0.04)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 700 }}>Seat {seat.label}</div>
                    <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                      {seat.section_name}
                    </div>
                  </div>
                  <div style={{ fontWeight: 600 }}>${Number(seat.price).toFixed(2)}</div>
                </div>
              ))}
            </div>
          )}

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              padding: "14px 0",
              borderTop: "1px solid var(--border-subtle)",
              borderBottom: "1px solid var(--border-subtle)",
              marginBottom: 18,
            }}
          >
            <span style={{ color: "var(--text-secondary)" }}>
              Total ({selectedSeats.length} {selectedSeats.length === 1 ? "seat" : "seats"})
            </span>
            <span style={{ fontSize: "1.2rem", fontWeight: 700 }}>
              ${totalPrice.toFixed(2)}
            </span>
          </div>

          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "100%" }}
            disabled={selectedIds.length === 0 || submitting}
            onClick={handleHoldSeats}
          >
            {submitting ? "Locking Seats..." : "Hold Selected Seats (5 Min)"}
          </button>
        </aside>
      </div>
    </div>
  );
}
