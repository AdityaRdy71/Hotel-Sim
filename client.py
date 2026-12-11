import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = "https://ai-interview.azzurrohotels.com:3007/api/hotel/v1"


class HotelClient:
    def __init__(self):
        self.api_key = os.getenv("HOTEL_API_KEY")
        if not self.api_key:
            raise ValueError("Missing HOTEL_API_KEY in .env")
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        self._last_req = 0.0

    def _request(self, method: str, path: str, **kwargs):
        # Rate limit: stay safely under 5 requests/sec
        elapsed = time.time() - self._last_req
        if elapsed < 0.28:
            time.sleep(0.28 - elapsed)

        url = f"{BASE_URL}{path}"
        for attempt in range(3):
            self._last_req = time.time()
            try:
                resp = requests.request(
                    method, url, headers=self.headers, timeout=15, **kwargs
                )
                if resp.status_code == 429 or resp.status_code >= 500:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as e:
                if attempt == 2:
                    print(f"[API ERROR] {method} {path}: {e}")
                    return None
                time.sleep(1.0)
        return None

    def get_status(self):
        return self._request("GET", "/status")

    def get_rooms(self):
        return self._request("GET", "/rooms")

    def get_bookings(self):
        return self._request("GET", "/bookings")

    def get_events(self, after: int = 0):
        return self._request("GET", f"/events?after={after}")

    def assign(self, booking_id: str, room: int):
        return self._request("POST", "/assign", json={"booking_id": booking_id, "room": room})

    def clean(self, room: int):
        return self._request("POST", "/clean", json={"room": room})

    def repair(self, room: int):
        return self._request("POST", "/repair", json={"room": room})

    def reply(self, message_id: str, text: str, topics: list, escalate: bool):
        return self._request(
            "POST",
            "/reply",
            json={
                "message_id": message_id,
                "text": text,
                "topics": topics,
                "escalate": escalate,
            },
        )
    