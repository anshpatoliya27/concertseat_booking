import { useEffect, useRef, useState } from "react";

export default function CountdownTimer({ expiresAt, serverNow, onExpire }) {
  const offsetRef = useRef(0);
  const expiredNotifiedRef = useRef(false);
  const [remainingSeconds, setRemainingSeconds] = useState(0);

  useEffect(() => {
    expiredNotifiedRef.current = false;
    const serverMs = serverNow ? new Date(serverNow).getTime() : Date.now();
    offsetRef.current = serverMs - Date.now();

    function tick() {
      const targetMs = new Date(expiresAt).getTime();
      const nowAdjusted = Date.now() + offsetRef.current;
      const diff = Math.max(0, Math.floor((targetMs - nowAdjusted) / 1000));
      setRemainingSeconds(diff);
      if (diff <= 0 && !expiredNotifiedRef.current) {
        expiredNotifiedRef.current = true;
        if (onExpire) onExpire();
      }
    }

    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [expiresAt, serverNow, onExpire]);

  const mins = String(Math.floor(remainingSeconds / 60)).padStart(2, "0");
  const secs = String(remainingSeconds % 60).padStart(2, "0");
  const isUrgent = remainingSeconds <= 60;

  return (
    <div className={`timer-box ${isUrgent ? "urgent" : ""}`}>
      <div>
        <div style={{ fontWeight: 600, fontSize: "0.92rem" }}>
          {remainingSeconds > 0 ? "Seat Hold Time Remaining" : "Seat Hold Expired"}
        </div>
        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
          Synchronized with server expiry
        </div>
      </div>
      <div className="timer-value">
        {mins}:{secs}
      </div>
    </div>
  );
}
