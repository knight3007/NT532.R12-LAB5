import { useState } from 'react'
import { STAGES, ms } from '../api.js'

// Cac buoc noi tiep nhau trong 1 vong, theo thu tu xay ra
export const CHAIN = ['capture_ms', 'encode_ms', 'network_ms', 'read_ms', 'decode_ms', 'queue_ms',
  'detect_ms', 'embed_ms', 'classify_ms', 'annotate_ms', 'display_ms']

/** Thanh phan bo thoi gian; re chuot hoac focus vao 1 doan de xem do la gi, bao nhieu ms, bao nhieu %. */
export default function Waterfall({ values, label = 'Phân bổ thời gian theo giai đoạn' }) {
  const [hover, setHover] = useState(null)
  const parts = CHAIN.filter((k) => values[k] != null).map((k) => ({ key: k, value: values[k], ...STAGES[k] }))
  const sum = parts.reduce((a, p) => a + p.value, 0)
  if (!sum) return <div className="empty">Chưa có frame nào có đủ thời gian phía Pi</div>

  const active = parts.find((p) => p.key === hover?.key)
  let left = 0
  return (
    <div className="waterfall-wrap" onMouseLeave={() => setHover(null)}>
      <div className="waterfall" role="list" aria-label={label}>
        {parts.map((p) => {
          const share = p.value / sum
          const seg = { key: p.key, left: left + share / 2 }
          left += share
          return (
            <div
              key={p.key}
              role="listitem"
              tabIndex={0}
              aria-label={`${p.label}: ${ms(p.value)} ms, ${(share * 100).toFixed(1)}%`}
              className={hover?.key === p.key ? 'on' : ''}
              style={{ width: `${share * 100}%`, background: p.color }}
              onMouseEnter={() => setHover(seg)}
              onFocus={() => setHover(seg)}
              onBlur={() => setHover(null)}
            />
          )
        })}
      </div>
      {active && (
        <div className="wf-tip" style={{ left: `clamp(120px, ${hover.left * 100}%, calc(100% - 120px))` }} role="status">
          <b><span className="swatch" style={{ background: active.color }} />{active.label}</b>
          <span className="wf-num">{ms(active.value)} ms · {((active.value / sum) * 100).toFixed(1)}%</span>
          <span>{active.desc}</span>
          <span className="muted">Ở: {active.where}</span>
        </div>
      )}
    </div>
  )
}
