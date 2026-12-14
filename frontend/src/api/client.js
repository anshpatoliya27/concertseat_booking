const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

const CUSTOMER_STORAGE_KEY = "pulse_stage_session_v2";

export class ApiError extends Error {
  constructor(message, status, data = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export function generateIdempotencyKey() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function getStoredCustomer() {
  try {
    const raw = localStorage.getItem(CUSTOMER_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setStoredCustomer(customer) {
  if (!customer) {
    localStorage.removeItem(CUSTOMER_STORAGE_KEY);
    return;
  }
  localStorage.setItem(CUSTOMER_STORAGE_KEY, JSON.stringify(customer));
}

async function request(path, options = {}) {
  const stored = getStoredCustomer();
  const headers = {
    "Content-Type": "application/json",
    ...(stored?.session_token ? { "X-Session-Token": stored.session_token } : {}),
    ...(options.headers || {}),
  };

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      "Network error: unable to reach booking server. Please check your connection.",
      0
    );
  }

  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    const message = data.detail || `Request failed with status ${response.status}`;
    throw new ApiError(message, response.status, data);
  }

  return data;
}

export const api = {
  initSession(payload = {}) {
    return request("/auth/session/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getConcerts() {
    return request("/concerts/");
  },

  getConcert(concertId) {
    return request(`/concerts/${concertId}/`);
  },

  getConcertSeats(concertId) {
    return request(`/concerts/${concertId}/seats/`);
  },

  holdSeats({ concertId, seatIds, idempotencyKey }) {
    return request("/bookings/hold/", {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey || generateIdempotencyKey(),
      },
      body: JSON.stringify({
        concert_id: concertId,
        seat_ids: seatIds,
      }),
    });
  },

  releaseBooking(bookingId) {
    return request(`/bookings/${bookingId}/release/`, {
      method: "POST",
      body: JSON.stringify({}),
    });
  },

  payBooking({ bookingId, idempotencyKey, simulateFailure = false }) {
    return request(`/bookings/${bookingId}/pay/`, {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey || generateIdempotencyKey(),
      },
      body: JSON.stringify({ simulate_failure: simulateFailure }),
    });
  },

  getBookings() {
    return request("/bookings/");
  },

  getBooking(bookingId) {
    return request(`/bookings/${bookingId}/`);
  },
};
