import { createContext, useContext, useEffect, useState } from "react";
import { api, getStoredCustomer, setStoredCustomer } from "../api/client";

const SessionContext = createContext(null);

export function SessionProvider({ children }) {
  const [customer, setCustomer] = useState(() => getStoredCustomer());
  const [initializing, setInitializing] = useState(true);
  const [sessionError, setSessionError] = useState("");

  useEffect(() => {
    let active = true;
    async function ensureSession() {
      try {
        const stored = getStoredCustomer();
        const data = await api.initSession(
          stored?.session_token
            ? { session_token: stored.session_token, name: stored.name, email: stored.email }
            : { name: "Guest Fan" }
        );
        if (active) {
          setStoredCustomer(data);
          setCustomer(data);
          setSessionError("");
        }
      } catch (err) {
        if (active) {
          setSessionError(err.message || "Failed to initialize session.");
        }
      } finally {
        if (active) setInitializing(false);
      }
    }
    ensureSession();
    return () => {
      active = false;
    };
  }, []);

  async function switchOrUpdateSession({ name, email, createNew = false }) {
    const payload = createNew
      ? { name: name || "Guest Fan", email: email || undefined }
      : {
          session_token: customer?.session_token,
          name: name || customer?.name || "Guest Fan",
          email: email || undefined,
        };
    const data = await api.initSession(payload);
    setStoredCustomer(data);
    setCustomer(data);
    return data;
  }

  return (
    <SessionContext.Provider
      value={{ customer, initializing, sessionError, switchOrUpdateSession }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useSession() {
  return useContext(SessionContext);
}
