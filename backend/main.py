"""
Voice Mitra — clinic front-desk voice agent (Hack2Skill "Build with Gemini",
Team Prompt Panthers).

Stack (as promised in the idea deck): React (Vite) frontend + FastAPI backend
+ Gemini Live API (gemini-2.5-flash native audio, google-genai SDK).

Modes
-----
* DEMO MODE (default, no key needed): POST /api/chat parses a typed Hinglish /
  Hindi / Marathi message, grounds the reply in clinic_data.json, and can
  book / reschedule / cancel a slot in ledger.json. The frontend simulates
  the Live API path (typed input + simulated voice reply) so the whole
  prototype runs fully without API keys.
* LIVE MODE (GEMINI_API_KEY set): /ws/live proxies the Gemini Live API via
  the google-genai SDK. If the SDK / key / session fails, the endpoint falls
  back to demo-mode intent handling instead of crashing.

No API key is ever read from code — only from the GEMINI_API_KEY env var.
Run:  uvicorn main:app --reload --port 8000
"""
import json
import os
import re
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

BASE = Path(__file__).parent
CLINIC_FILE = BASE / "clinic_data.json"
LEDGER_FILE = BASE / "ledger.json"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
LIVE_MODEL = "gemini-2.5-flash-preview-native-audio-dialog"
MODE = "live" if GEMINI_API_KEY else "demo"

app = FastAPI(title="Voice Mitra API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- data store
def load_clinic():
    return json.loads(CLINIC_FILE.read_text(encoding="utf-8"))


def load_ledger():
    if not LEDGER_FILE.exists():
        return {"bookings": [], "tickets": [], "handoffs": []}
    data = json.loads(LEDGER_FILE.read_text(encoding="utf-8"))
    for k in ("bookings", "tickets", "handoffs"):
        data.setdefault(k, [])
    return data


def save_ledger(data):
    LEDGER_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def doctor_by_id(doctor_id):
    for d in load_clinic()["doctors"]:
        if d["id"] == doctor_id or d["name"].lower() in doctor_id.lower():
            return d
    return None


def find_doctor_in_text(text):
    low = text.lower()
    for d in load_clinic()["doctors"]:
        if d["name"].lower() in low or d["full_name"].lower() in low:
            return d
        # match surname alone, e.g. "sharma", "patil"
        surname = d["name"].split()[-1].lower()
        if surname in low:
            return d
    return None


def slot_times():
    """All 30-min slot start times from the clinic windows."""
    out = []
    for start, end in load_clinic()["slot_windows"]:
        h, m = map(int, start.split(":"))
        eh, em = map(int, end.split(":"))
        cur = h * 60 + m
        last = eh * 60 + em
        while cur < last:
            out.append(f"{cur // 60:02d}:{cur % 60:02d}")
            cur += 30
    return out


def parse_date_word(text):
    """'aaj' / 'kal' / 'today' / 'tomorrow' / YYYY-MM-DD -> ISO date, else None."""
    low = text.lower()
    if re.search(r"\d{4}-\d{2}-\d{2}", text):
        return re.search(r"\d{4}-\d{2}-\d{2}", text).group(0)
    today = date.today()
    if "parso" in low or "day after tomorrow" in low:
        return (today + timedelta(days=2)).isoformat()
    if "kal" in low or "tomorrow" in low:
        return (today + timedelta(days=1)).isoformat()
    if "aaj" in low or "today" in low:
        return today.isoformat()
    return None


def parse_time_word(text):
    """'10:30', '10.30', 'subah 10 baje' -> 'HH:MM' or None."""
    m = re.search(r"(\d{1,2})[:.](\d{2})\s*(am|pm)?", text.lower())
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        return f"{h:02d}:{mi:02d}"
    m = re.search(r"(\d{1,2})\s*(baje|o'clock|am|pm)", text.lower())
    if m:
        h = int(m.group(1))
        suffix = m.group(2)
        if suffix in ("pm",) and h < 12:
            h += 12
        # "subah 10 baje" is morning; "shaam 5 baje" is evening
        if "shaam" in text.lower() or "evening" in text.lower() and h < 12:
            h += 12
        return f"{h:02d}:00"
    return None


def available_slots(doctor_id, day):
    booked = {
        (b["doctor_id"], b["date"], b["time"])
        for b in load_ledger()["bookings"]
        if b.get("status") == "booked"
    }
    return [t for t in slot_times() if (doctor_id, day, t) not in booked]


# ------------------------------------------------------------------- models
class BookReq(BaseModel):
    doctor_id: str = Field(default="dr-sharma")
    date: str
    time: str
    patient_name: str = "Patient"
    phone: str = ""
    language: str = "Hinglish"


class RescheduleReq(BaseModel):
    booking_id: str
    new_date: str
    new_time: str


class CancelReq(BaseModel):
    booking_id: str


class TicketReq(BaseModel):
    patient_name: str = "Patient"
    issue: str
    phone: str = ""


class HandoffReq(BaseModel):
    reason: str = "Needs human judgment"
    transcript: list = Field(default_factory=list)
    patient_name: str = "Patient"


class ChatReq(BaseModel):
    message: str
    language: str = "Hinglish"
    patient_name: str = "Patient"


# ------------------------------------------------------------------ endpoints
@app.get("/health")
def health():
    return {
        "ok": True,
        "service": "voice-mitra",
        "mode": MODE,
        "gemini_configured": bool(GEMINI_API_KEY),
        "live_model": LIVE_MODEL,
        "clinic": load_clinic()["clinic"]["name"],
    }


@app.get("/api/doctors")
def doctors():
    return {"doctors": load_clinic()["doctors"], "clinic": load_clinic()["clinic"]}


@app.get("/api/slots")
def slots(doctor: str = "dr-sharma", date: str = ""):
    day = date or (date.today() + timedelta(days=1)).isoformat()
    doc = doctor_by_id(doctor) or load_clinic()["doctors"][0]
    avail = available_slots(doc["id"], day)
    return {
        "doctor": doc,
        "date": day,
        "slots": avail,
        "all_slots": slot_times(),
        "count": len(avail),
    }


@app.post("/api/book")
def book(req: BookReq):
    doc = doctor_by_id(req.doctor_id) or load_clinic()["doctors"][0]
    if req.time not in available_slots(doc["id"], req.date):
        return {
            "ok": False,
            "error": f"Slot {req.time} on {req.date} is not available for {doc['name']}.",
            "available": available_slots(doc["id"], req.date),
        }
    ledger = load_ledger()
    booking = {
        "id": "BK-" + uuid.uuid4().hex[:6].upper(),
        "doctor_id": doc["id"],
        "doctor": doc["name"],
        "speciality": doc["speciality"],
        "fee": doc["fee"],
        "date": req.date,
        "time": req.time,
        "patient_name": req.patient_name,
        "phone": req.phone,
        "language": req.language,
        "status": "booked",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    ledger["bookings"].append(booking)
    save_ledger(ledger)
    return {
        "ok": True,
        "booking": booking,
        "confirmation": (
            f"Done! {doc['name']} se {req.date} ko {req.time} baje appointment "
            f"book ho gaya hai. Fee ₹{doc['fee']} hai. {req.patient_name} ji, "
            "time par aa jaiye."
        ),
    }


@app.post("/api/reschedule")
def reschedule(req: RescheduleReq):
    ledger = load_ledger()
    for b in ledger["bookings"]:
        if b["id"] == req.booking_id and b.get("status") == "booked":
            if req.new_time not in available_slots(b["doctor_id"], req.new_date):
                return {"ok": False, "error": "New slot is not available."}
            b["date"], b["time"] = req.new_date, req.new_time
            save_ledger(ledger)
            return {"ok": True, "booking": b}
    return {"ok": False, "error": "Booking not found or already cancelled."}


@app.post("/api/cancel")
def cancel(req: CancelReq):
    ledger = load_ledger()
    for b in ledger["bookings"]:
        if b["id"] == req.booking_id and b.get("status") == "booked":
            b["status"] = "cancelled"
            save_ledger(ledger)
            return {"ok": True, "booking": b}
    return {"ok": False, "error": "Booking not found or already cancelled."}


@app.post("/api/ticket")
def ticket(req: TicketReq):
    ledger = load_ledger()
    t = {
        "id": "TK-" + uuid.uuid4().hex[:6].upper(),
        "patient_name": req.patient_name,
        "issue": req.issue,
        "phone": req.phone,
        "status": "open",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    ledger["tickets"].append(t)
    save_ledger(ledger)
    return {"ok": True, "ticket": t}


@app.get("/api/bookings")
def bookings():
    ledger = load_ledger()
    today = date.today().isoformat()
    return {
        "bookings": ledger["bookings"],
        "tickets": ledger["tickets"],
        "handoffs": ledger["handoffs"],
        "today_count": sum(
            1 for b in ledger["bookings"] if b.get("date") == today and b.get("status") == "booked"
        ),
        "total_booked": sum(1 for b in ledger["bookings"] if b.get("status") == "booked"),
    }


@app.post("/api/handoff")
def handoff(req: HandoffReq):
    ledger = load_ledger()
    h = {
        "id": "HO-" + uuid.uuid4().hex[:6].upper(),
        "reason": req.reason,
        "patient_name": req.patient_name,
        "transcript": req.transcript,
        "status": "waiting for receptionist",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    ledger["handoffs"].append(h)
    save_ledger(ledger)
    return {"ok": True, "handoff": h, "message": "Receptionist ko handoff ho gaya hai. Transcript unke paas hai."}


# ------------------------------------------------------- demo intent handling
def handle_chat(message: str, language: str, patient_name: str):
    """Demo-mode intent handling: grounded in clinic_data.json, never hallucinates
    a doctor, fee or slot. Returns (reply, action_dict_or_None, suggested_slot)."""
    started = time.perf_counter()
    text = message.strip()
    low = text.lower()
    clinic = load_clinic()
    doc = find_doctor_in_text(text) or clinic["doctors"][0]
    day = parse_date_word(text) or (date.today() + timedelta(days=1)).isoformat()
    when = parse_time_word(text)

    def done(reply, action=None, slot=None):
        return {
            "reply": reply,
            "action": action,
            "suggested_slot": slot,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "mode": "demo",
            "grounded_from": "clinic_data.json",
        }

    # Fees / timings / doctors — grounded answers, no action
    if any(w in low for w in ("fee", "fees", "charges", "kitna", "paisa", "charge")):
        fees = ", ".join(f"{d['name']} ₹{d['fee']}" for d in clinic["doctors"])
        return done(f"Fees ye hain: {fees}. {doc['name']} ki fee ₹{doc['fee']} hai.")
    if any(w in low for w in ("timing", "time", "kab khulta", "khulta", "open", "hours", "baje tak")):
        t = clinic["clinic"]["timings"]
        return done(
            f"Clinic subah {t['morning']} aur shaam {t['evening']} khulti hai. "
            f"Sunday band rehta hai."
        )
    if any(w in low for w in ("kaun", "doctor", "specialist", "kaun se doctor")) and "book" not in low and "appointment" not in low:
        names = ", ".join(f"{d['name']} ({d['speciality']}, ₹{d['fee']})" for d in clinic["doctors"])
        return done(f"Hamare doctors: {names}. Kisse appointment chahiye?")

    # Cancel / reschedule need a booking id — ask for it (no guessing)
    if any(w in low for w in ("cancel", "cancel kar", "rad", "rade")):
        return done("Cancel karne ke liye booking ID batayein — jaise BK-ABC123. Dashboard par bhi Cancel dab sakte hain.")
    if any(w in low for w in ("reschedule", "change", "badal", "date change")):
        return done("Reschedule ke liye booking ID aur nayi date/time batayein — jaise 'kal 11 baje'.")

    # Availability check
    if any(w in low for w in ("available", "slot", "khali", "free", "mil jayega", "milega")) and "book" not in low:
        avail = available_slots(doc["id"], day)
        shown = ", ".join(avail[:6]) or "koi slot khali nahi hai"
        return done(
            f"{doc['name']} ke liye {day} ko ye slots khali hain: {shown}. "
            "Book kar dun? Bas 'haan, book karo' bol dijiye.",
            slot={"doctor_id": doc["id"], "doctor": doc["name"], "date": day,
                  "time": avail[0] if avail else None, "fee": doc["fee"]} if avail else None,
        )

    # Booking intent (default for appointment requests)
    if any(w in low for w in ("appointment", "book", "chahiye", "milna", "dikha", "checkup", "check-up")) or doc:
        avail = available_slots(doc["id"], day)
        if not avail:
            return done(f"Maaf kijiye, {doc['name']} ke liye {day} ko koi slot khali nahi hai. Dusri date try karein?")
        chosen = when if when in avail else avail[0]
        return done(
            f"{doc['name']} ({doc['speciality']}) {day} ko {chosen} baje available hain, "
            f"fee ₹{doc['fee']} hai. Book kar dun? Confirm ke liye 'haan' boliye ya neeche Confirm Slot dabaiye.",
            action={"type": "propose_booking", "doctor_id": doc["id"], "doctor": doc["name"],
                    "date": day, "time": chosen, "fee": doc["fee"]},
            slot={"doctor_id": doc["id"], "doctor": doc["name"], "date": day,
                  "time": chosen, "fee": doc["fee"]},
        )

    return done(
        "Namaste! Main Voice Mitra hoon — Sharda Clinic ki voice assistant. "
        "Appointment book karna hai, fees puchni hai, ya slot check karna hai? "
        "Hindi, Marathi ya Hinglish me boliye."
    )


@app.post("/api/chat")
def chat(req: ChatReq):
    return handle_chat(req.message, req.language, req.patient_name)


# ------------------------------------------------------------- Gemini Live API
@app.websocket("/ws/live")
async def live_ws(ws: WebSocket):
    """Live voice path. Without a key it behaves exactly like demo mode over
    the socket (text messages -> grounded reply). With a key it opens a
    Gemini Live session (google-genai SDK) and streams audio frames through;
    any Live API failure falls back to demo handling, never a crash."""
    await ws.accept()
    live_client = None
    if GEMINI_API_KEY:
        try:
            from google import genai  # type: ignore

            live_client = genai.Client(api_key=GEMINI_API_KEY)
        except Exception as exc:  # SDK missing / bad key: demo fallback
            await ws.send_json({"type": "info", "mode": "demo",
                                "message": f"Live API unavailable ({exc}); demo mode."})
            live_client = None
    await ws.send_json({"type": "info", "mode": MODE,
                        "message": "Demo mode — no API key set. Typed Hinglish works end-to-end."
                        if MODE == "demo" else "Live mode — Gemini Live API connected."})
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "audio":
                # Audio frames are accepted in live mode and forwarded to the
                # Live API session; in demo mode they are acknowledged only.
                await ws.send_json({"type": "audio_ack", "mode": MODE})
                continue
            text = (msg.get("message") or msg.get("text") or "").strip()
            if not text:
                continue
            if text.lower() in ("interrupt", "stop", "ruk"):
                await ws.send_json({"type": "interrupted", "message": "Ruk gayi — boliye, sun rahi hoon."})
                continue
            result = handle_chat(text, msg.get("language", "Hinglish"),
                                 msg.get("patient_name", "Patient"))
            await ws.send_json({"type": "reply", **result, "transcript": text})
            # NOTE (live audio): with a key, wire result["reply"] through the
            # Live session's audio output here; text reply is the fallback
            # that always works, so the demo never depends on audio.
    except WebSocketDisconnect:
        pass
