import { useEffect, useState } from 'react'
import { BEAT_WINDOW_MS, useLive } from '../live.jsx'

const W = 320
const H = 64
const BASE = H * 0.62

/** Nhip ket noi voi Pi: moi frame toi la 1 xung tren dai 20 s gan nhat, chay tu phai sang trai. */
export default function Heartbeat() {
  const { beats, lastAt, piOnline } = useLive()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => { // Chi the nay ve lai 4 lan/giay, cac tab khac khong bi anh huong
    const t = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(t)
  }, [])
  const x = (t) => W - ((now - t) / BEAT_WINDOW_MS) * W
  const visible = beats.filter((t) => now - t <= BEAT_WINDOW_MS)

  // Duong nen phang, moi xung la 1 dinh nhon kieu dien tam do
  let d = `M0 ${BASE}`
  for (const t of visible) {
    const cx = x(t)
    d += ` L${cx - 6} ${BASE} L${cx - 3} ${BASE + 5} L${cx} ${H * 0.08} L${cx + 3} ${H * 0.92} L${cx + 6} ${BASE}`
  }
  d += ` L${W} ${BASE}`

  const gaps = visible.slice(1).map((t, i) => t - visible[i])
  const mean = gaps.length ? gaps.reduce((a, b) => a + b, 0) / gaps.length : null
  const jitter = gaps.length > 1 ? Math.sqrt(gaps.reduce((a, g) => a + (g - mean) ** 2, 0) / gaps.length) : null
  const since = lastAt ? (now - lastAt) / 1000 : null

  return (
    <section className="card">
      <h2>Nhịp kết nối với Pi</h2>
      <svg className={`ecg ${piOnline ? '' : 'off'}`} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none"
        role="img" aria-label={`${visible.length} frame trong 20 giây gần nhất`}>
        <path d={d} fill="none" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="ecg-axis"><span>−20 s</span><span>bây giờ</span></div>
      <dl className="beat-stats">
        <div><dt>Frame cuối</dt><dd>{since == null ? '—' : `${since.toFixed(1)} s trước`}</dd></div>
        <div><dt>Chu kỳ TB</dt><dd>{mean == null ? '—' : `${Math.round(mean)} ms`}</dd></div>
        <div><dt>Tần số</dt><dd>{mean == null ? '—' : `${(1000 / mean).toFixed(2)} Hz`}</dd></div>
        <div><dt>Dao động</dt><dd>{jitter == null ? '—' : `±${Math.round(jitter)} ms`}</dd></div>
      </dl>
    </section>
  )
}
