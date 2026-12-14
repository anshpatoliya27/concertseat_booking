import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";

export default function ConcertListPage() {
  const [concerts, setConcerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getConcerts()
      .then((data) => {
        if (active) setConcerts(data.results || []);
      })
      .catch((err) => {
        if (active) setError(err.message || "Failed to load concerts.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="container" style={{ paddingTop: 36 }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: "2rem", marginBottom: 6 }}>Upcoming Concerts</h1>
        <p style={{ color: "var(--text-secondary)" }}>
          Select a show to view real-time seat availability and hold seats for 5 minutes.
        </p>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="panel" style={{ textAlign: "center", padding: 48, color: "var(--text-secondary)" }}>
          Loading upcoming concerts...
        </div>
      ) : concerts.length === 0 ? (
        <div className="panel" style={{ textAlign: "center", padding: 48 }}>
          <h3 style={{ marginBottom: 8 }}>No concerts available</h3>
          <p style={{ color: "var(--text-secondary)" }}>
            Run the seed command to populate demo concerts.
          </p>
        </div>
      ) : (
        <div className="concert-grid">
          {concerts.map((concert) => (
            <Link key={concert.id} to={`/concerts/${concert.id}`} className="concert-card">
              <div className="concert-poster-wrap">
                <img
                  src={concert.poster_url}
                  alt={concert.title}
                  className="concert-poster"
                  loading="lazy"
                />
                <span className="concert-city-badge">{concert.city}</span>
              </div>
              <div className="concert-card-body">
                <div className="concert-artist">{concert.artist}</div>
                <h2 className="concert-title">{concert.title}</h2>
                <div className="concert-meta">
                  <div>{concert.venue_name}</div>
                  <div>
                    {new Date(concert.event_date).toLocaleDateString(undefined, {
                      weekday: "short",
                      month: "short",
                      day: "numeric",
                      year: "numeric",
                    })}
                  </div>
                </div>
                <div className="concert-footer">
                  <div>
                    <span className="price-label">Starting from</span>
                    <span className="price-tag">${Number(concert.starting_price || 0).toFixed(0)}</span>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <span className="price-label">Seats left</span>
                    <span style={{ fontWeight: 600, fontSize: "0.92rem", color: "#15803d" }}>
                      {concert.available_seats_count} / {concert.total_seats_count}
                    </span>
                  </div>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
