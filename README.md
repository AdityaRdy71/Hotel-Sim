# Hotel Simulation Bot

Automated Python bot built to manage a simulated hotel day via REST API, combining deterministic room/resource scheduling with Gemini-powered natural language understanding.

## Architecture
- `client.py` — API wrapper with authentication and built-in rate limiting.
- `ai_brain.py` — Gemini (`gemini-3.5-flash-lite`) integration for parsing booking comments (floor/size constraints) and guest messages (topic classification, safety/refund escalation, and repair triggers), with retry logic and keyword fallbacks.
- `bot.py` — Main event loop handling `/events` polling, hourly `/bookings` syncs, room scoring and self-healing retries, cleaner dispatch (max 2), repair queuing (max 1), and dynamic room blocking.
- `manual.py` — CLI remote control (`rooms`, `bookings`, `assign`, `clean`, `repair`, `block`, `unblock`) for zero-downtime mid-day notice handling via `blocked_rooms.txt`.

## Setup & Run
1. Install dependencies:
   ```bash
   pip install requests pydantic python-dotenv google-genai
