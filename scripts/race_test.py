"""
Concurrent race test against the running Concert Seat Booking server.
50 users attempt to hold the exact same available seat simultaneously.

Expected result:
  - 201 Created: 1
  - 409 Conflict: 49
  - 500 Server Error: 0
"""
import os
import sys
import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")
NUM_USERS = 50


def main():
    concerts_resp = requests.get(f"{BASE_URL}/concerts/", timeout=10)
    concerts_resp.raise_for_status()
    concerts = concerts_resp.json().get("results", [])
    if not concerts:
        print("No concerts found. Run seed_concerts first.")
        sys.exit(1)

    concert_id = concerts[0]["id"]
    seats_resp = requests.get(f"{BASE_URL}/concerts/{concert_id}/seats/", timeout=10)
    seats_resp.raise_for_status()
    available = [s for s in seats_resp.json().get("seats", []) if s["status"] == "AVAILABLE"]
    if not available:
        print("No available seats found. Re-seed with: python manage.py seed_concerts --reset")
        sys.exit(1)

    target_seat = available[0]
    print(f"Racing {NUM_USERS} users for concert={concert_id} seat={target_seat['label']} ({target_seat['id']})")

    # Pre-create 50 signed sessions
    tokens = []
    for i in range(NUM_USERS):
        s_resp = requests.post(
            f"{BASE_URL}/auth/session/",
            json={"name": f"RaceUser-{i + 1}"},
            timeout=10,
        )
        s_resp.raise_for_status()
        tokens.append(s_resp.json()["session_token"])

    barrier = threading.Barrier(NUM_USERS)

    def attempt_hold(token):
        barrier.wait()
        resp = requests.post(
            f"{BASE_URL}/bookings/hold/",
            headers={
                "X-Session-Token": token,
                "Idempotency-Key": str(uuid.uuid4()),
            },
            json={"concert_id": concert_id, "seat_ids": [target_seat["id"]]},
            timeout=15,
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=NUM_USERS) as pool:
        statuses = list(pool.map(attempt_hold, tokens))

    counts = Counter(statuses)
    print("Status distribution:", dict(counts))

    ok_201 = counts.get(201, 0)
    conflict_409 = counts.get(409, 0)
    err_500 = sum(v for k, v in counts.items() if k >= 500)

    if ok_201 == 1 and conflict_409 == NUM_USERS - 1 and err_500 == 0:
        print("PASS: Exactly 1 winner (201), 49 conflicts (409), 0 server errors (500).")
        sys.exit(0)
    else:
        print(f"FAIL: Expected 1x 201, {NUM_USERS - 1}x 409, 0x 500.")
        sys.exit(1)


if __name__ == "__main__":
    main()
