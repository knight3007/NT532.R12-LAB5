import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { getJSON } from './api.js'

const LiveContext = createContext(null)
const KEEP = 60 // So su kien gan nhat giu trong bo nho cho tab Truc tiep
const ONLINE_MS = 3000

/** Giu ket noi SSE /api/events cho ca app, de doi tab khong mat du lieu. */
export function LiveProvider({ children }) {
  const [events, setEvents] = useState([])
  const [serverUp, setServerUp] = useState(false)
  const [health, setHealth] = useState(null)
  const [now, setNow] = useState(() => Date.now())
  const lastAt = useRef(0)
  const [revision, setRevision] = useState(0) // Tang moi khi co su kien, de tab khac tu tai lai

  useEffect(() => {
    const es = new EventSource('/api/events')
    es.onopen = () => setServerUp(true)
    es.onerror = () => setServerUp(false)
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data)
      lastAt.current = Date.now()
      setEvents((list) => {
        // Pi gui timing cua frame truoc kem frame nay: gan vao dung su kien truoc
        const updated = ev.prev
          ? list.map((e) => (e.id === ev.prev.id ? { ...e, pi: ev.prev } : e))
          : list
        return [ev, ...updated].slice(0, KEEP)
      })
      setRevision((r) => r + 1)
    }
    return () => es.close()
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
    latest: events[0] ?? null,
    lastComplete: events.find((e) => e.pi) ?? null,
    serverUp: serverUp || health?.ok === true,
    piOnline,
    fps: piOnline ? events[0]?.fps ?? 0 : 0,
    health,
    revision,
  }
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>
}

export const useLive = () => useContext(LiveContext)
