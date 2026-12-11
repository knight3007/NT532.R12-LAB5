import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { useLive } from './live.jsx'
import LivePage from './pages/Live.jsx'
import LatencyPage from './pages/Latency.jsx'
import HistoryPage from './pages/History.jsx'

const TABS = [
  { to: '/', label: 'Trực tiếp', end: true },
  { to: '/latency', label: 'Độ trễ' },
  { to: '/history', label: 'Lịch sử' },
]

function StatusBar() {
  const { serverUp, piOnline, fps, latest } = useLive()
  // Server bao client nao chay ngay tren laptop: luc do khong phai Pi that
  const label = !piOnline ? 'Pi offline'
    : latest?.local ? `Client giả lập trên laptop (${latest.client})` : `Pi online (${latest?.client})`
  return (
    <div className="status">
      <span className="pill"><span className={`dot ${serverUp ? 'on' : ''}`} />Server</span>
      <span className="pill"><span className={`dot ${piOnline ? (latest?.local ? 'sim' : 'on') : ''}`} />{label}</span>
      <span className="pill num">{fps} FPS</span>
    </div>
  )
}

export default function App() {
  return (
    <>
      <header className="topbar">
        <div className="brand">
          <strong>Hệ thống nhận diện khuôn mặt</strong>
        </div>
        <StatusBar />
        <nav className="tabs" aria-label="Chức năng">
          {TABS.map((t) => (
            <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => (isActive ? 'tab active' : 'tab')}>
              {t.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<LivePage />} />
          <Route path="/latency" element={<LatencyPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  )
}
