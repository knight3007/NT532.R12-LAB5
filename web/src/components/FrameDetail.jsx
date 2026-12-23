import { useEffect, useRef, useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { STAGES, STATUS, dateTime, getJSON, ms, pct } from '../api.js'
import Waterfall, { CHAIN } from './Waterfall.jsx'

const AROUND = 30 // So frame hai ben frame dang xem tren bieu do duong

/** Hop thoai chi tiet 1 lan nhan dien: do tre tung buoc so voi trung binh va vi tri tren bieu do. */
export default function FrameDetail({ row, onClose, onPrev, onNext }) {
  const dialog = useRef(null)
  const [stats, setStats] = useState(null)
  const [missing, setMissing] = useState(null) // id frame khong co anh

  useEffect(() => {
    const d = dialog.current
    if (row && !d.open) d.showModal()
    if (!row && d.open) d.close()
  }, [row])

  useEffect(() => {
    if (row && !stats) getJSON('/api/stats?limit=1000').then(setStats).catch(() => setStats({ stages: {}, series: [] }))
  }, [row, stats])

  const hasPi = row?.rtt_ms != null
  const avg = stats?.stages ?? {}
  const bars = row ? CHAIN.filter((k) => row[k] != null || avg[k]).map((k) => ({
    key: k, label: STAGES[k].label, frame: row[k], mean: avg[k]?.mean ?? null, color: STAGES[k].color,
  })) : []
  const series = row && stats ? stats.series.filter((s) => Math.abs(s.id - row.id) <= AROUND) : []
  const inSeries = series.some((s) => s.id === row?.id)

  return (
    <dialog ref={dialog} className="detail" aria-labelledby="detail-title" onClose={onClose}
      onKeyDown={(e) => { if (e.key === 'ArrowLeft' && onPrev) onPrev(); if (e.key === 'ArrowRight' && onNext) onNext() }} onClick={(e) => { if (e.target === dialog.current) onClose() }}>
      {row && (
        <div className="detail-body">
          <div className="card-head">
            <div>
              <h2 id="detail-title" style={{ marginBottom: 4 }}>Frame #{row.id} · {dateTime(row.time)}</h2>
              <span className={`badge-s ${STATUS[row.status].tone}`}>{row.name}</span>
              <span className="muted" style={{ marginLeft: 8, fontSize: 13 }}>
                {row.n_faces ? `${pct(row.confidence)} · ` : ''}{row.n_faces} mặt · {row.width}×{row.height} · {row.image_kb} KB · {row.client}
              </span>
            </div>
            <div className="controls">
              <button onClick={onPrev} disabled={!onPrev} aria-label="Frame mới hơn (phím ←)">←</button>
              <button onClick={onNext} disabled={!onNext} aria-label="Frame cũ hơn (phím →)">→</button>
              <button onClick={onClose}>Đóng</button>
            </div>
          </div>

          {missing !== row.id ? (
            <div className="frame-img">
              <img key={row.id} src={`/api/frames/${row.id}.jpg`} alt={`Ảnh frame #${row.id}: ${row.name}`} onError={() => setMissing(row.id)} />
            </div>
          ) : <p className="note">Không có ảnh cho frame này (lưu trước khi server bắt đầu lưu ảnh).</p>}

          <div className="kpis">
            <div className="kpi accent"><b>{ms(row.rtt_ms)}<small>ms</small></b><span>Vòng gửi → nhận</span></div>
            <div className="kpi"><b>{ms(row.server_ms)}<small>ms</small></b><span>Xử lý server</span></div>
            <div className="kpi"><b>{ms(row.network_ms)}<small>ms</small></b><span>Mạng + Kafka</span></div>
            <div className="kpi"><b>{ms(row.total_ms)}<small>ms</small></b><span>Tổng đầu-cuối</span></div>
          </div>
          {!hasPi && <p className="note">Frame này chưa có thời gian phía Pi (Pi gửi kèm frame kế tiếp; frame cuối của một lần chạy sẽ không có). Chỉ có số liệu phía server.</p>}

          <h3>Phân bổ thời gian các giai đoạn</h3>
          <Waterfall values={row} label={`Phân bổ thời gian của frame #${row.id}`} />

          <h3>So với trung bình {stats ? `(${stats.window} frame gần nhất)` : ''}</h3>
          <div style={{ height: 34 * bars.length + 60 }}>
            <ResponsiveContainer>
              <BarChart data={bars} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 10 }} barGap={2}>
                <CartesianGrid stroke="#eef0f4" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11 }} unit=" ms" />
                <YAxis type="category" dataKey="label" width={130} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => (v == null ? '—' : `${ms(v)} ms`)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="frame" name={`Frame #${row.id}`} fill="#2f6fde" isAnimationActive={false} />
                <Bar dataKey="mean" name="Trung bình" fill="#c5cad4" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <h3>Vị trí trên biểu đồ độ trễ</h3>
          {inSeries ? (
            <div style={{ height: 220 }}>
              <ResponsiveContainer>
                <LineChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: -10 }}>
                  <CartesianGrid stroke="#eef0f4" />
                  <XAxis dataKey="id" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} unit=" ms" width={70} />
                  <Tooltip formatter={(v) => `${ms(v)} ms`} labelFormatter={(l) => `Frame #${l}`} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine x={row.id} stroke="#d64545" strokeDasharray="4 3" label={{ value: `#${row.id}`, fontSize: 11, fill: '#d64545', position: 'top' }} />
                  <Line dataKey="rtt_ms" name="Vòng gửi → nhận" stroke="#2f6fde" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  <Line dataKey="server_ms" name="Tổng server" stroke="#e8912d" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="note">{stats ? 'Frame này nằm ngoài 1000 frame gần nhất.' : 'Đang tải…'}</p>}

          {row.faces.length > 0 && (
            <>
              <h3>Các khuôn mặt</h3>
              <table>
                <thead><tr><th>#</th><th>Tên</th><th className="r">Độ tin cậy</th><th>Khung (x1, y1, x2, y2)</th></tr></thead>
                <tbody>
                  {row.faces.map((f, i) => (
                    <tr key={i}><td>{i + 1}</td><td>{f.name}</td><td className="r">{pct(f.confidence)}</td><td className="num">{f.bbox.join(', ')}</td></tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}
    </dialog>
  )
}
