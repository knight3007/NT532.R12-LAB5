import { useEffect, useState } from 'react'
import { STATUS, getJSON, ms, pct } from '../api.js'
import { useLive } from '../live.jsx'
import FrameDetail from '../components/FrameDetail.jsx'

const PAGE = 25
const timestamp = (t) => {
  const d = new Date(t * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())} ${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`
}

export default function HistoryPage() {
  const { revision, health } = useLive()
  const [status, setStatus] = useState('')
  const [name, setName] = useState('')
  const [room, setRoom] = useState('')
  const [page, setPage] = useState(0)
  const [data, setData] = useState({ total: 0, rows: [] })
  const [error, setError] = useState(null)
  const [openId, setOpenId] = useState(null)

  // Trang dau tu cap nhat khi co frame moi (toi da moi 3 frame); trang sau giu nguyen de doc
  const live = page === 0 ? Math.floor(revision / 3) : 0
  useEffect(() => {
    const q = new URLSearchParams({ limit: PAGE, offset: page * PAGE })
    if (status) q.set('status', status)
    if (name) q.set('name', name)
    if (room) q.set('room', room)
    getJSON(`/api/history?${q}`).then((d) => { setData(d); setError(null) }).catch((e) => setError(e.message))
  }, [status, name, room, page, live])

  const names = [...(health?.classes ?? []), 'Unknown', 'Not detected']
  const pages = Math.max(1, Math.ceil(data.total / PAGE))
  const reset = (fn) => (e) => { fn(e.target.value); setPage(0) }
  // Giu ban sao dong dang mo, de bang tu cap nhat khong lam mat hop thoai
  const [openRow, setOpenRow] = useState(null)
  const idx = data.rows.findIndex((r) => r.id === openId)
  const open = (r) => { setOpenId(r.id); setOpenRow(r) }

  return (
    <section className="card">
      <div className="card-head">
        <h2>Lịch sử nhận diện ({data.total} lần)</h2>
        <div className="controls">
          <select aria-label="Lọc theo trạng thái" value={status} onChange={reset(setStatus)}>
            <option value="">Mọi trạng thái</option>
            {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
          <select aria-label="Lọc theo người" value={name} onChange={reset(setName)}>
            <option value="">Mọi người</option>
            {names.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
          <input aria-label="Lọc theo Room ID" placeholder="Room ID" value={room} onChange={reset(setRoom)} />
          <a className="btn" href="/api/export.csv">Xuất CSV</a>
          <a className="btn" href={`/api/export.html?${new URLSearchParams({ status, name, room })}`}>Xuất HTML</a>
        </div>
      </div>
      {error && <p className="note">Lỗi tải lịch sử: {error}</p>}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>Thời gian</th><th>Client</th><th>Room ID</th><th>Kết quả</th><th className="r">Độ tin cậy</th><th className="r">Số mặt</th>
              <th className="r">MTCNN (ms)</th><th className="r">FaceNet (ms)</th><th className="r">Server (ms)</th><th className="r">Vòng (ms)</th><th className="r">Tổng (ms)</th><th className="r">Ảnh</th>
            </tr>
          </thead>
          <tbody>
            {data.rows.length === 0 && <tr><td colSpan={13} className="empty">Không có bản ghi nào</td></tr>}
            {data.rows.map((r) => (
              <tr key={r.id} className="clickable" tabIndex={0} title="Xem chi tiết độ trễ"
                onClick={() => open(r)} onKeyDown={(e) => { if (e.key === 'Enter') open(r) }}>
                <td>{r.id}</td>
                <td>{timestamp(r.time)}</td>
                <td className="muted">{r.client}</td>
                <td className="muted">{r.room_id || '—'}</td>
                <td><span className={`badge-s ${STATUS[r.status].tone}`}>{r.name}</span></td>
                <td className="r">{r.n_faces ? pct(r.confidence) : '—'}</td>
                <td className="r">{r.n_faces}</td>
                <td className="r">{ms(r.detect_ms)}</td>
                <td className="r">{ms(r.embed_ms)}</td>
                <td className="r">{ms(r.server_ms)}</td>
                <td className="r">{ms(r.rtt_ms)}</td>
                <td className="r">{ms(r.total_ms)}</td>
                <td className="r">{r.image_kb} KB</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pager">
        <button onClick={() => setPage((p) => p - 1)} disabled={page === 0}>← Mới hơn</button>
        <span className="num">Trang {page + 1} / {pages}</span>
        <button onClick={() => setPage((p) => p + 1)} disabled={page + 1 >= pages}>Cũ hơn →</button>
      </div>
      <FrameDetail
        row={openRow}
        onClose={() => { setOpenId(null); setOpenRow(null) }}
        onPrev={idx > 0 ? () => open(data.rows[idx - 1]) : null}
        onNext={idx >= 0 && idx < data.rows.length - 1 ? () => open(data.rows[idx + 1]) : null}
      />
    </section>
  )
}
