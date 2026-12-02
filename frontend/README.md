# Voice Mitra — Frontend (React + Vite)

Patient call screen + staff dashboard for the clinic voice agent.

## Run

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (proxies /api to backend :8000)
npm run build      # production build -> dist/
```

Backend must be running first: see `../backend/README.md`.

Set `VITE_API_URL` in a `.env` file only if the backend is not on the
same origin / dev proxy (e.g. a deployed Render URL).

## What is here

- **Patient Call:** mic button (Web Speech API where supported, typed
  Hinglish otherwise), live transcript bubbles, latency chip (ms/turn),
  slot-confirm card with Confirm Slot, Interrupt button, Handoff button,
  quick-prompt chips for the demo.
- **Staff Dashboard:** live bookings (today's count, active bookings),
  cancel, handoffs with full transcript, tickets.
- **Demo Mode:** clearly labelled in the header. Typed Hinglish + browser
  speech synthesis reply, same booking/ledger/handoff flow as live.
  Live Gemini audio needs `GEMINI_API_KEY` on the backend.
