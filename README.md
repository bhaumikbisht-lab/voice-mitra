# Voice Mitra — clinic front-desk voice agent

Hack2Skill **"Build with Gemini"** · Team **Prompt Panthers** (leader: Bhaumik Bisht)
Problem statement: **Customer & Frontline Voice Agents**

**Live demo:** https://voice-mitra-live.netlify.app
**GitHub:** https://github.com/bhaumikbisht-lab/voice-mitra
**Backend:** https://voice-mitra-backend.onrender.com (Render, Free plan)

Patients speak Hindi / Marathi / Hinglish; the agent understands intent as
they speak, checks clinic knowledge (doctors, timings, fees), books a real
appointment slot in the ledger, and confirms it by voice. It handles
mid-sentence interruptions, shows live response latency, and hands off to
the human receptionist with a full transcript whenever judgment is needed.

Built exactly as the idea deck promises
(`../voice-mitra-deck/Voice-Mitra-Build-with-Gemini-Idea-Submission.pdf`):
React (Vite) frontend + FastAPI backend + Gemini Live API
(gemini-2.5-flash native audio, `google-genai` SDK, WebSocket audio streaming).
Clinic knowledge + action ledger are JSON stores (`backend/clinic_data.json`,
`backend/ledger.json`).

## Run locally

```bash
# Backend (terminal 1)
cd voice-mitra/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
# -> http://localhost:8000/health  (mode: "demo" without a key)

# Frontend (terminal 2)
cd voice-mitra/frontend
npm install
npm run dev
# -> http://localhost:5173
```

**Demo Mode (default, no key needed):** type Hinglish in the Patient Call
screen — the full booking / ledger / handoff flow works end-to-end.
**Live Mode:** copy `backend/.env.example` to `backend/.env`, set
`GEMINI_API_KEY`, restart the backend. `/health` then reports `"mode": "live"`.

## 60-second demo script

1. **0:00 — Open Patient Call** (`http://localhost:5173`). Header shows
   `● Demo Mode` and the latency chip appears after the first reply.
2. **0:05 — Type / speak:** `Kal subah Dr. Sharma se appointment chahiye`
   → agent replies in Hinglish: `Dr. Sharma … 10:00 baje available hain,
   fee ₹300 hai. Book kar dun?` A slot card appears.
3. **0:20 — Interruption:** press **⏸ Interrupt** mid-reply, then type
   `Dr. Patil ki fee kitni hai?` → grounded answer `₹250` from clinic data.
4. **0:35 — Book:** type `Kal Dr. Sharma 10:30 baje book karo`, then press
   **✓ Confirm Slot** → `✅ Booked — BK-XXXXXX` appears.
5. **0:50 — Verify:** switch to **Staff Dashboard** — the booking is listed,
   today's count went up, latency is shown.
6. **0:55 — Handoff:** back on Patient Call, press **🙋 Handoff to Human**
   → receptionist gets the full transcript (visible on the dashboard).

## Project layout

```
voice-mitra/
├── backend/        FastAPI — main.py, requirements.txt, clinic_data.json,
│                   ledger.json, .env.example, README.md
├── frontend/       Vite + React — src/App.jsx (call screen + dashboard),
│                   src/App.css, vite.config.js, README.md
└── README.md       this file
```

## Still missing / not done

- Real Gemini Live **audio** (voice-in / voice-out) needs a `GEMINI_API_KEY`
  and browser mic permission; demo mode uses typed input + browser speech
  synthesis instead. The `/ws/live` proxy is implemented and falls back to
  demo handling if the Live session fails.
- Deployed: frontend on Netlify (https://voice-mitra-live.netlify.app), backend on Render (https://voice-mitra-backend.onrender.com). Render Free plan sleeps after inactivity — the first call can take up to ~50 s to wake.
- No Postgres — JSON ledger is the hackathon prototype store, as the deck says.
- Idea-form submission on Hack2Skill (deck v2 re-upload + Submit) is a
  separate step from this prototype and is still pending.
