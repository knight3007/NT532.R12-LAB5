import { useState } from 'react'
import { STATUS, clock, pct } from '../api.js'
import { useLive } from '../live.jsx'
import Heartbeat from '../components/Heartbeat.jsx'

const HINT = {
  recognized: (e) => `Độ tin cậy ${pct(e.confidence)} · ngưỡng 70%`,
  unknown: (e) => `Thấy mặt nhưng không chắc là ai (${pct(e.confidence)} ≤ 70%)`,
  not_detected: () => 'Không phát hiện khuôn mặt trong ảnh',
}

function Video({ latest, lastSaved, stale }) {
  const [started, setStarted] = useState(false)
  if (latest && !stale && !started) setStarted(true) // Chi mo MJPEG khi Pi dang gui frame
  return (
    <section className={`card video ${stale ? 'is-stale' : ''}`}>
      {started && !stale && <img src="/stream.mjpg" alt="Video trực tiếp từ Pi Camera kèm khung khuôn mặt" />}
      {stale && lastSaved && <img src={`/api/frames/${lastSaved.id}.jpg`} alt={`Ảnh lưu gần nhất, frame #${lastSaved.id}`} />}
      {!latest && <div className="wait">Đang chờ Raspberry Pi gửi ảnh…<br />Chạy pi_client.py trên Pi (xem PI_SETUP.md)</div>}
      {stale && <div className="offline">Mất kết nối · ảnh cuối</div>}
      {latest && <div className="badge">{latest.id ? `#${latest.id} · ` : ''}{latest.size[0]}×{latest.size[1]} · {latest.image_kb} KB</div>}
    </section>
  )
}

function Result({ ev, stale }) {
  if (!ev) return <section className="card"><h2>Kết quả hiện tại</h2><div className="result-name">—</div><div className="result-sub">Chưa có dữ liệu</div></section>
  const bad = ev.status !== 'recognized'
  return (
    <section className={`card ${stale ? 'is-stale' : ''}`} aria-live="polite">
      <h2>{stale ? 'Kết quả gần nhất' : 'Kết quả hiện tại'}{stale && <span className="stale-tag">Dữ liệu cũ</span>}</h2>
      <div className={`result-name ${bad ? 'bad' : ''}`}>{ev.name}</div>
      <div className="result-sub">{HINT[ev.status](ev)}</div>
      <div className={`bar ${bad ? 'bad' : ''}`}><span style={{ width: pct(ev.confidence) }} /></div>
      <div className="updated">Cập nhật lúc {clock(ev.time)}{ev.id ? ` · frame #${ev.id}` : ''}</div>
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
      {events.length === 0 ? <div className="empty">Chưa thấy khuôn mặt nào</div> : (
        <ul className="recent">
          {events.map((e) => (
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
  const { latest, events, detected, piOnline } = useLive()
  const stale = Boolean(latest) && !piOnline
  return (
    <div className="grid-live">
      <div className="stack">
        <Video latest={latest} lastSaved={events.find((e) => e.id)} stale={stale} />
      </div>
      <div className="stack">
        <Result ev={latest} stale={stale} />
        {latest?.kafka && (
          <section className={`card ${stale ? 'is-stale' : ''}`}>
            <h2>Truyền qua Kafka</h2>
            <dl className="beat-stats" style={{ opacity: stale ? .55 : 1 }}>
              <div><dt>Broker</dt><dd>{latest.kafka.broker}</dd></div>
              <div><dt>Pi → Server</dt><dd>{latest.kafka.send_topic}</dd></div>
              <div><dt>Server → Pi</dt><dd>{latest.kafka.result_topic}</dd></div>
              <div><dt>Message</dt><dd>#{latest.kafka.seq}</dd></div>
              <div><dt>Room ID</dt><dd>{latest.room_id || '—'}</dd></div>
            </dl>
          </section>
        )}
        <Heartbeat />
        <Recent events={detected} />
      </div>
    </div>
  )
}
