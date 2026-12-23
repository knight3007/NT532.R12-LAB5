import { useEffect, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { STAGES, TOTALS, getJSON, ms } from '../api.js'
import { useLive } from '../live.jsx'
import Waterfall from '../components/Waterfall.jsx'

const WINDOWS = [50, 300, 1000]
const LINES = [
  { key: 'rtt_ms', name: 'Vòng gửi → nhận', color: '#2f6fde' },
  { key: 'server_ms', name: 'Tổng server', color: '#e8912d' },
  { key: 'detect_ms', name: 'MTCNN', color: '#c9a227' },
  { key: 'embed_ms', name: 'FaceNet', color: '#d64545' },
  { key: 'network_ms', name: 'Mạng + Kafka', color: '#1f9d8f' },
]

function useStats(limit) {
  const { revision } = useLive()
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(null)
  // Tai lai toi da moi 2 giay khi co frame moi
  const bucket = Math.floor(revision / 2)
  useEffect(() => {
    getJSON(`/api/stats?limit=${limit}`).then((s) => { setStats(s); setError(null) }).catch((e) => setError(e.message))
  }, [limit, bucket])
  return { stats, error }
}

function StageTable({ stages }) {
  const rows = (keys) => keys.filter((k) => stages[k]).map((k) => {
    const s = stages[k]
    const meta = STAGES[k]
    const total = k in TOTALS
    return (
      <tr key={k} className={total ? 'total' : ''}>
        <td>{meta && <span className="swatch" style={{ background: meta.color }} />}{meta?.label ?? TOTALS[k]}</td>
        <td>{meta?.where ?? (k === 'server_ms' ? 'Server' : 'Pi')}</td>
        <td className="r">{s.n}</td>
        <td className="r">{ms(s.mean)}</td>
        <td className="r">{ms(s.median)}</td>
        <td className="r">{ms(s.p95)}</td>
        <td className="r">{ms(s.min)}</td>
        <td className="r">{ms(s.max)}</td>
      </tr>
    )
  })
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Giai đoạn</th><th>Ở đâu</th><th className="r">Số frame</th><th className="r">Trung bình (ms)</th><th className="r">Trung vị (ms)</th><th className="r">p95 (ms)</th><th className="r">Min (ms)</th><th className="r">Max (ms)</th></tr></thead>
        <tbody>
          {rows(['rtt_ms', 'total_ms'])}
          {rows(['capture_ms', 'encode_ms', 'network_ms', 'display_ms'])}
          {rows(['server_ms', 'read_ms', 'decode_ms', 'queue_ms', 'detect_ms', 'embed_ms', 'classify_ms', 'annotate_ms'])}
        </tbody>
      </table>
    </div>
  )
}

export default function LatencyPage() {
  const [limit, setLimit] = useState(300)
  const { stats, error } = useStats(limit)
  const s = stats?.stages ?? {}
  const series = (stats?.series ?? []).filter((r) => r.rtt_ms != null)

  return (
    <>
      <div className="kpis">
        <div className="kpi accent"><b>{ms(s.rtt_ms?.mean)}<small>ms</small></b><span>Vòng gửi → nhận, trung bình (câu 3)</span></div>
        <div className="kpi"><b>{ms(s.rtt_ms?.median)}<small>ms</small></b><span>Trung vị</span></div>
        <div className="kpi"><b>{ms(s.rtt_ms?.p95)}<small>ms</small></b><span>p95 (95% frame nhanh hơn)</span></div>
        <div className="kpi"><b>{ms(s.server_ms?.mean)}<small>ms</small></b><span>Xử lý server, trung bình</span></div>
        <div className="kpi"><b>{ms(s.network_ms?.mean)}<small>ms</small></b><span>Mạng + Kafka, trung bình</span></div>
        <div className="kpi"><b className="num">{s.rtt_ms?.n ?? 0}</b><span>Frame đủ số liệu / {stats?.window ?? 0} gần nhất</span></div>
      </div>

      <section className="card">
        <div className="card-head">
          <h2>Phân bổ thời gian các giai đoạn (trung bình mỗi frame)</h2>
          <div className="controls">
            <label className="muted" htmlFor="win">Số frame gần nhất</label>
            <select id="win" value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
              {WINDOWS.map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
            <a className="btn" href="/api/export.csv">Xuất CSV</a>
          </div>
        </div>
        {error && <p className="note">Lỗi tải số liệu: {error}</p>}
        <Waterfall values={Object.fromEntries(Object.entries(s).map(([k, v]) => [k, v.mean]))} />
      </section>

      <section className="card">
        <h2>Độ trễ theo từng frame</h2>
        <div style={{ height: 280 }}>
          <ResponsiveContainer>
            <LineChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: -10 }}>
              <CartesianGrid stroke="#eef0f4" />
              <XAxis dataKey="id" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} unit=" ms" width={70} />
              <Tooltip formatter={(v) => `${ms(v)} ms`} labelFormatter={(l) => `Frame #${l}`} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {LINES.map((l) => <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} strokeWidth={l.key === 'rtt_ms' ? 2.5 : 1.5} dot={false} isAnimationActive={false} />)}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card">
        <h2>Thống kê từng giai đoạn (ms)</h2>
        <StageTable stages={s} />
        <p className="note">Vòng gửi → nhận = Mạng + Kafka + Tổng xử lý server. Tổng đầu-cuối thêm thời gian chụp, nén và hiển thị trên Pi.</p>
      </section>
    </>
  )
}
