import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { useSession } from "../context/SessionContext";

export default function Navbar() {
  const { customer, switchOrUpdateSession } = useSession();
  const [modalOpen, setModalOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  function openModal() {
    setName(customer?.name || "");
    setEmail(customer?.email || "");
    setError("");
    setModalOpen(true);
  }

  async function handleSubmit(e, createNew = false) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await switchOrUpdateSession({ name, email, createNew });
      setModalOpen(false);
    } catch (err) {
      setError(err.message || "Could not update session.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <header className="navbar">
        <div className="container navbar-inner">
          <Link to="/" className="brand">
            <span className="brand-mark">PS</span>
            <span className="brand-title">PULSE STAGE</span>
          </Link>

          <nav className="nav-links">
            <NavLink
              to="/"
              end
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              Concerts
            </NavLink>
            <NavLink
              to="/bookings"
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              My Bookings
            </NavLink>
          </nav>

          <button type="button" className="session-pill" onClick={openModal}>
            <span className="session-dot" />
            <span>{customer ? customer.name : "Connecting..."}</span>
          </button>
        </div>
      </header>

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginBottom: 6 }}>Demo Customer Session</h3>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.86rem", marginBottom: 16 }}>
              Your session ID ({customer?.customer_id?.slice(0, 8)}...) tracks your seat holds and booking history. Switch to a new user to test multi-user seat contention.
            </p>
            {error && <div className="alert alert-error">{error}</div>}
            <form onSubmit={(e) => handleSubmit(e, false)}>
              <div className="form-group">
                <label htmlFor="session-name">Display Name</label>
                <input
                  id="session-name"
                  className="form-input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Alex Rivera"
                />
              </div>
              <div className="form-group">
                <label htmlFor="session-email">Email (optional)</label>
                <input
                  id="session-email"
                  type="email"
                  className="form-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="alex@example.com"
                />
              </div>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 18 }}>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? "Saving..." : "Update Session"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={saving}
                  onClick={(e) => handleSubmit(e, true)}
                >
                  New Demo User
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setModalOpen(false)}
                >
                  Close
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
