import { useState } from 'react'
import { STATUS, clock, pct } from '../api.js'
import { useLive } from '../live.jsx'

const HINT = {
  recognized: (e) => `Độ tin cậy ${pct(e.confidence)} · ngưỡng 50%`,
  unknown: (e) => `Thấy mặt nhưng không chắc là ai (${pct(e.confidence)} ≤ 50%)`,
  not_detected: () => 'Không phát hiện khuôn mặt trong ảnh',
}

function Video({ latest }) {
  const [started, setStarted] = useState(false)
  if (latest && !started) setStarted(true) // Chi mo MJPEG khi da co frame
  return (
    <section className="card video">
      {started && <img src="/stream.mjpg" alt="Video trực tiếp từ Pi Camera kèm khung khuôn mặt" />}
      {!started && <div className="wait">Đang chờ Raspberry Pi gửi ảnh…<br />Chạy pi_client.py trên Pi (xem PI_SETUP.md)</div>}
      {latest && <div className="badge">#{latest.id} · {latest.size[0]}×{latest.size[1]} · {latest.image_kb} KB</div>}
    </section>
  )
}

function Result({ ev }) {
  if (!ev) return <section className="card"><h2>Kết quả hiện tại</h2><div className="result-name">—</div><div className="result-sub">Chưa có dữ liệu</div></section>
  const bad = ev.status !== 'recognized'
  return (
    <section className="card" aria-live="polite">
      <h2>Kết quả hiện tại</h2>
      <div className={`result-name ${bad ? 'bad' : ''}`}>{ev.name}</div>
      <div className="result-sub">{HINT[ev.status](ev)}</div>
      <div className={`bar ${bad ? 'bad' : ''}`}><span style={{ width: pct(ev.confidence) }} /></div>
      {ev.faces.length > 1 && (
        <ul className="recent" style={{ marginTop: 12 }}>
          {ev.faces.map((f, i) => <li key={i}><span>Mặt {i + 1}</span><span>{f.name}</span><span>{pct(f.confidence)}</span></li>)}
        </ul>
      )}
    </section>
  )
}

function Recent({ events }) {
  return (
    <section className="card">
      <h2>Vừa nhận diện</h2>
      {events.length === 0 ? <div className="empty">Chưa có dữ liệu</div> : (
        <ul className="recent">
          {events.slice(0, 8).map((e) => (
            <li key={e.id}>
              <span className="muted">{clock(e.time)}</span>
              <span><span className={`badge-s ${STATUS[e.status].tone}`}>{e.name}</span></span>
              <span>{e.faces.length ? pct(e.confidence) : '—'}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function LivePage() {
  const { latest, events } = useLive()
  return (
    <div className="grid-live">
      <div className="stack">
        <Video latest={latest} />
      </div>
      <div className="stack">
        <Result ev={latest} />
        <Recent events={events} />
      </div>
    </div>
  )
}
