import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { getJSON } from './api.js'

const LiveContext = createContext(null)
const RECENT = 8 // So lan co mat hien o 'Vua nhan dien'
const KEEP = 60 // So su kien gan nhat giu trong bo nho cho tab Truc tiep
const ONLINE_MS = 3000
const BEAT_WINDOW_MS = 20000 // Do dai dai nhip ket noi tren tab Truc tiep

/** Giu ket noi SSE /api/events cho ca app, de doi tab khong mat du lieu. */
export function LiveProvider({ children }) {
  const [events, setEvents] = useState([])
  // Chi cac frame co mat (recognized/unknown), giu rieng de frame khong co mat khong day mat
  const [detected, setDetected] = useState([])
  const [serverUp, setServerUp] = useState(false)
  const [health, setHealth] = useState(null)
  const [now, setNow] = useState(() => Date.now())
  const lastAt = useRef(0)
  const [beats, setBeats] = useState([]) // Thoi diem trinh duyet nhan tung frame (ms)
  const [revision, setRevision] = useState(0) // Tang moi khi co su kien, de tab khac tu tai lai

  useEffect(() => {
    const es = new EventSource('/api/events')
    es.onopen = () => setServerUp(true)
    es.onerror = () => setServerUp(false)
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data)
      const at = Date.now()
      lastAt.current = at
      setBeats((b) => [...b.filter((t) => at - t <= BEAT_WINDOW_MS), at])
      setEvents((list) => {
        // Pi gui timing cua frame truoc kem frame nay: gan vao dung su kien truoc
        const updated = ev.prev
          ? list.map((e) => (e.id === ev.prev.id ? { ...e, pi: ev.prev } : e))
          : list
        return [ev, ...updated].slice(0, KEEP)
      })
      if (ev.status !== 'not_detected') setDetected((list) => [ev, ...list].slice(0, RECENT))
      setRevision((r) => r + 1)
    }
    return () => es.close()
  }, [])

  // Nap vai ket qua gan nhat tu DB, de mo trang khi Pi offline van thay du lieu cu
  useEffect(() => {
    getJSON('/api/history?limit=8').then(({ rows }) => {
      const old = rows.map((r) => ({ ...r, size: [r.width, r.height], stored: true }))
      setEvents((list) => {
        const seen = new Set(list.map((e) => e.id))
        return [...list, ...old.filter((e) => !seen.has(e.id))].slice(0, KEEP)
      })
    }).catch(() => {})
    Promise.all(['recognized', 'unknown'].map((s) => getJSON(`/api/history?limit=${RECENT}&status=${s}`)))
      .then((pages) => {
        const old = pages.flatMap((p) => p.rows).map((r) => ({ ...r, stored: true }))
        setDetected((list) => {
          const seen = new Set(list.map((e) => e.id))
          return [...list, ...old.filter((e) => !seen.has(e.id))].sort((a, b) => b.id - a.id).slice(0, RECENT)
        })
      }).catch(() => {})
  }, [])

  useEffect(() => {
    const load = () => getJSON('/api/health').then(setHealth).catch(() => setHealth(null))
    load()
    const slow = setInterval(load, 5000)
    const tick = setInterval(() => setNow(Date.now()), 1000)
    return () => { clearInterval(slow); clearInterval(tick) }
  }, [])

  const piOnline = now - lastAt.current < ONLINE_MS
  const value = {
    events,
    detected,
    latest: events[0] ?? null,
    lastComplete: events.find((e) => e.pi) ?? null,
    serverUp: serverUp || health?.ok === true,
    piOnline,
    fps: piOnline ? events[0]?.fps ?? 0 : 0,
    health,
    revision,
    beats,
    lastAt: lastAt.current,
  }
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>
}

export { BEAT_WINDOW_MS }
export const useLive = () => useContext(LiveContext)
