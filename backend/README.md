# Voice Mitra — Backend (FastAPI)

Clinic front-desk voice agent bridge. Serves clinic knowledge + booking ledger
(JSON stores, Postgres at scale) and the Gemini Live API proxy.

## Run

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API at http://localhost:8000 — docs at http://localhost:8000/docs

## Modes

- **Demo mode (default):** no key needed. `POST /api/chat` parses Hinglish /
  Hindi / Marathi, grounds replies in `clinic_data.json`, books real slots
  in `ledger.json`.
- **Live mode:** set `GEMINI_API_KEY` in a `.env` (copy `.env.example`).
  `GET /health` then reports `"mode": "live"`. `/ws/live` opens a Gemini
  Live session via the `google-genai` SDK; any failure falls back to demo.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | ok / mode / gemini_configured |
| GET | `/api/doctors` | doctors + clinic timings/fees |
| GET | `/api/slots?doctor=dr-sharma&date=YYYY-MM-DD` | free 30-min slots |
| POST | `/api/book` | book a slot → writes `ledger.json` |
| POST | `/api/reschedule` | move a booking |
| POST | `/api/cancel` | cancel a booking |
| POST | `/api/ticket` | raise a support ticket |
| GET | `/api/bookings` | bookings + tickets + handoffs, today's count |
| POST | `/api/handoff` | hand off to receptionist with transcript |
| POST | `/api/chat` | demo intent handling (reply + action + latency_ms) |
| WS | `/ws/live` | Gemini Live proxy (text/audio frames) |

## Data

- `clinic_data.json` — Sharda Clinic, Nanded: 4 doctors, fees, timings
  10:00–13:00 & 17:00–20:00, 30-min slots, Sunday closed.
- `ledger.json` — bookings, tickets, handoffs. Reset by writing
  `{"bookings":[],"tickets":[],"handoffs":[]}` into it.
