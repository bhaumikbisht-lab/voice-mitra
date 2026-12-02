import { useEffect, useRef, useState } from 'react'

const API = import.meta.env.VITE_API_URL || ''
const QUICK = [
  'Kal subah Dr. Sharma se appointment chahiye',
  'Dr. Patil ki fee kitni hai?',
  'Kal Dr. Deshmukh ke slots available hain?',
  'Clinic kab khulta hai?',
]

async function api(path, opts) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  return res.json()
}

export default function App() {
  const [view, setView] = useState('patient') // patient | staff
  const [mode, setMode] = useState('demo')
  const [listening, setListening] = useState(false)
  const [input, setInput] = useState('')
  const [name, setName] = useState('Rahul')
  const [messages, setMessages] = useState([
    { from: 'agent', text: 'Namaste! Main Voice Mitra hoon — Sharda Clinic ki voice assistant. Hindi, Marathi ya Hinglish me boliye. Appointment book karna hai?' },
  ])
  const [latency, setLatency] = useState(null)
  const [proposal, setProposal] = useState(null)
  const [booked, setBooked] = useState(null)
  const [doctors, setDoctors] = useState([])
  const [bookings, setBookings] = useState([])
  const [tickets, setTickets] = useState([])
  const [handoffs, setHandoffs] = useState([])
  const [todayCount, setTodayCount] = useState(0)
  const [notice, setNotice] = useState('')
  const recogRef = useRef(null)
  const endRef = useRef(null)

  const refresh = async () => {
    try {
      const d = await api('/api/doctors')
      setDoctors(d.doctors || [])
      const b = await api('/api/bookings')
      setBookings(b.bookings || [])
      setTickets(b.tickets || [])
      setHandoffs(b.handoffs || [])
      setTodayCount(b.today_count || 0)
    } catch { /* backend not running yet — UI still renders */ }
  }

  useEffect(() => {
    api('/health').then((h) => setMode(h.mode || 'demo')).catch(() => setMode('demo'))
    refresh()
  }, [])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  const speak = (text) => {
    // Demo-mode voice reply: browser speech synthesis. In live mode the
    // Gemini Live API returns real audio; this is the no-key fallback.
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel()
      const u = new SpeechSynthesisUtterance(text)
      u.lang = 'hi-IN'
      window.speechSynthesis.speak(u)
    }
  }

  const send = async (text) => {
    const msg = (text ?? input).trim()
    if (!msg) return
    setInput('')
    setMessages((m) => [...m, { from: 'user', text: msg }])
    const t0 = performance.now()
    try {
      const r = await api('/api/chat', {
        method: 'POST',
        body: JSON.stringify({ message: msg, language: 'Hinglish', patient_name: name }),
      })
      setLatency(r.latency_ms ?? Math.round(performance.now() - t0))
      setMessages((m) => [...m, { from: 'agent', text: r.reply }])
      setProposal(r.suggested_slot || r.action || null)
      speak(r.reply)
    } catch {
      setMessages((m) => [...m, { from: 'agent', text: 'Backend se connect nahi ho raha — pehle backend chalaiye (uvicorn main:app --port 8000).' }])
    }
  }

  const startMic = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SR) {
      setNotice('Is browser me mic speech recognition nahi hai — neeche type karke boliye (Demo Mode).')
      return
    }
    if (listening) { recogRef.current?.stop(); setListening(false); return }
    const rec = new SR()
    rec.lang = 'hi-IN'
    rec.interimResults = false
    rec.onresult = (e) => send(e.results[0][0].transcript)
    rec.onend = () => setListening(false)
    rec.onerror = () => setListening(false)
    recogRef.current = rec
    rec.start()
    setListening(true)
  }

  const interrupt = () => {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel()
    recogRef.current?.stop()
    setListening(false)
    setMessages((m) => [...m, { from: 'user', text: '— ruko, interrupt —' }, { from: 'agent', text: 'Ruk gayi — boliye, sun rahi hoon.' }])
  }

  const confirmSlot = async () => {
    if (!proposal) return
    const r = await api('/api/book', {
      method: 'POST',
      body: JSON.stringify({
        doctor_id: proposal.doctor_id, date: proposal.date, time: proposal.time,
        patient_name: name, language: 'Hinglish',
      }),
    })
    if (r.ok) {
      setBooked(r.booking)
      setProposal(null)
      setMessages((m) => [...m, { from: 'agent', text: r.confirmation }])
      speak(r.confirmation)
      refresh()
    } else {
      setNotice(r.error || 'Slot book nahi hua.')
    }
  }

  const handoff = async () => {
    const r = await api('/api/handoff', {
      method: 'POST',
      body: JSON.stringify({ reason: 'Patient asked for human / needs judgment', patient_name: name, transcript: messages }),
    })
    if (r.ok) {
      setMessages((m) => [...m, { from: 'agent', text: 'Receptionist ko handoff ho gaya hai — poora transcript unke paas hai. Aap line par rahiye.' }])
      refresh()
    }
  }

  const cancelBooking = async (id) => {
    await api('/api/cancel', { method: 'POST', body: JSON.stringify({ booking_id: id }) })
    refresh()
  }

  return (
    <div className="shell">
      <header>
        <div>
          <h1>🎙️ Voice Mitra</h1>
          <p>Clinic front-desk voice agent — Sharda Clinic, Nanded · Team Prompt Panthers</p>
        </div>
        <div className="chips">
          <span className={`chip ${mode === 'live' ? 'live' : 'demo'}`}>{mode === 'live' ? '● Live — Gemini Live API' : '● Demo Mode — no API key needed'}</span>
          {latency != null && <span className="chip">⚡ {latency} ms / turn</span>}
        </div>
      </header>

      <nav>
        <button className={view === 'patient' ? 'active' : ''} onClick={() => setView('patient')}>📞 Patient Call</button>
        <button className={view === 'staff' ? 'active' : ''} onClick={() => { setView('staff'); refresh() }}>🖥️ Staff Dashboard</button>
      </nav>

      {notice && <div className="notice" onClick={() => setNotice('')}>{notice} ✕</div>}

      {view === 'patient' ? (
        <main className="patient">
          <section className="call">
            <div className="status">
              <span className={listening ? 'dot live-dot' : 'dot'} />
              {listening ? 'Listening…' : 'Ready — mic dabaiye ya type kijiye'}
              {latency != null && <span className="lat">last reply: {latency} ms</span>}
            </div>

            <div className="transcript">
              {messages.map((m, i) => (
                <div key={i} className={`bubble ${m.from}`}>{m.text}</div>
              ))}
              <div ref={endRef} />
            </div>

            {proposal && proposal.time && (
              <div className="slot-card">
                <strong>{proposal.doctor} · {proposal.date} · {proposal.time}</strong>
                <span>Fee ₹{proposal.fee}</span>
                <button onClick={confirmSlot}>✓ Confirm Slot</button>
                <button className="ghost" onClick={() => setProposal(null)}>Cancel</button>
              </div>
            )}
            {booked && (
              <div className="booked">✅ Booked — {booked.id} · {booked.doctor} · {booked.date} {booked.time} · ₹{booked.fee}</div>
            )}

            <div className="controls">
              <button className="mic" onClick={startMic}>{listening ? '■ Stop' : '🎤 Boliye'}</button>
              <button onClick={interrupt}>⏸ Interrupt</button>
              <button className="warn" onClick={handoff}>🙋 Handoff to Human</button>
            </div>

            <div className="composer">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && send()}
                placeholder="Type in Hinglish — e.g. Kal subah Dr. Sharma se appointment chahiye"
              />
              <button onClick={() => send()}>Send</button>
            </div>

            <div className="quick">
              {QUICK.map((q) => <button key={q} onClick={() => send(q)}>{q}</button>)}
            </div>

            <label className="namelabel">Patient name:
              <input value={name} onChange={(e) => setName(e.target.value)} />
            </label>
          </section>

          <aside className="side">
            <h3>Doctors — grounded from clinic knowledge</h3>
            {doctors.map((d) => (
              <div key={d.id} className="doc">
                <strong>{d.name}</strong> — {d.speciality}<br />
                ₹{d.fee} · {d.days.join(', ')}
              </div>
            ))}
            <p className="hint">Timings: 10:00–13:00 &amp; 17:00–20:00 · Sunday closed.<br />
            Demo mode me typed Hinglish + browser voice reply chalta hai. Live audio ke liye GEMINI_API_KEY chahiye.</p>
          </aside>
        </main>
      ) : (
        <main className="staff">
          <div className="stats">
            <div><b>{todayCount}</b><span>bookings today</span></div>
            <div><b>{bookings.filter((b) => b.status === 'booked').length}</b><span>active bookings</span></div>
            <div><b>{handoffs.length}</b><span>handoffs waiting</span></div>
            <div><b>{tickets.length}</b><span>open tickets</span></div>
            <div><b>{latency ?? '—'}</b><span>last latency (ms)</span></div>
          </div>

          <h3>Today's bookings</h3>
          {bookings.length === 0 && <p className="hint">Abhi koi booking nahi hai — Patient Call se ek book karke dekhiye.</p>}
          <table>
            <thead><tr><th>ID</th><th>Patient</th><th>Doctor</th><th>Date</th><th>Time</th><th>Fee</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {bookings.map((b) => (
                <tr key={b.id}>
                  <td>{b.id}</td><td>{b.patient_name}</td><td>{b.doctor}</td>
                  <td>{b.date}</td><td>{b.time}</td><td>₹{b.fee}</td><td>{b.status}</td>
                  <td>{b.status === 'booked' && <button className="ghost" onClick={() => cancelBooking(b.id)}>Cancel</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Handoffs</h3>
          {handoffs.map((h) => (
            <div key={h.id} className="doc"><strong>{h.id}</strong> — {h.patient_name} · {h.reason} · {h.status}
              <details><summary>Transcript</summary><pre>{JSON.stringify(h.transcript, null, 2)}</pre></details>
            </div>
          ))}
          {handoffs.length === 0 && <p className="hint">Koi handoff nahi hai.</p>}

          <h3>Tickets</h3>
          {tickets.map((t) => (
            <div key={t.id} className="doc"><strong>{t.id}</strong> — {t.patient_name}: {t.issue} ({t.status})</div>
          ))}
          {tickets.length === 0 && <p className="hint">Koi ticket nahi hai.</p>}
          <button onClick={refresh}>↻ Refresh dashboard</button>
        </main>
      )}

      <footer>Voice Mitra · Hack2Skill Build with Gemini · Prompt Panthers · Demo mode simulates the Live API path — no keys needed.</footer>
    </div>
  )
}
