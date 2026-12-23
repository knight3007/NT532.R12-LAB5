export async function getJSON(url) {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`)
  return res.json()
}

export const pct = (x) => (x == null ? '—' : `${(x * 100).toFixed(1)}%`)
export const ms = (x) => (x == null ? '—' : x < 10 ? x.toFixed(1) : Math.round(x).toString())
export const clock = (t) => new Date(t * 1000).toLocaleTimeString('vi-VN', { hour12: false })
export const dateTime = (t) => new Date(t * 1000).toLocaleString('vi-VN', { hour12: false })

export const STATUS = {
  recognized: { label: 'Nhận ra', tone: 'ok' },
  unknown: { label: 'Unknown', tone: 'warn' },
  not_detected: { label: 'Not detected', tone: 'bad' },
}

// Ten tieng Viet cua tung giai doan thoi gian; thu tu = thu tu xay ra
export const STAGES = {
  capture_ms: { label: 'Chụp ảnh', where: 'Pi', desc: 'Pi lấy 1 frame từ Pi Camera', color: '#8a94a8' },
  encode_ms: { label: 'Nén JPEG', where: 'Pi', desc: 'Pi nén frame thành JPEG để gửi đi', color: '#b3a4d8' },
  network_ms: { label: 'Mạng + Kafka', where: 'Mạng', desc: 'Gửi ảnh lên laptop, gửi kết quả về Pi và overhead Kafka (= vòng gửi→nhận − xử lý server)', color: '#2f6fde' },
  read_ms: { label: 'Đọc request', where: 'Server', desc: 'Flask đọc phần thân request (ảnh JPEG)', color: '#9cc3a9' },
  decode_ms: { label: 'Giải mã JPEG', where: 'Server', desc: 'Giải nén JPEG thành ảnh, đổi BGR sang RGB', color: '#5fae7a' },
  queue_ms: { label: 'Chờ model', where: 'Server', desc: 'Chờ request khác dùng xong model', color: '#c9cfd9' },
  detect_ms: { label: 'MTCNN tìm mặt', where: 'Server', desc: 'MTCNN tìm khuôn mặt, cắt và chuẩn hóa về 160×160', color: '#e8912d' },
  embed_ms: { label: 'FaceNet embedding', where: 'Server', desc: 'FaceNet biến mỗi khuôn mặt thành vector 512 số', color: '#d64545' },
  classify_ms: { label: 'SVM phân loại', where: 'Server', desc: 'SVM đoán tên và độ tin cậy', color: '#7a4fd6' },
  annotate_ms: { label: 'Vẽ khung + nén', where: 'Server', desc: 'Vẽ khung, tên lên ảnh và nén JPEG cho video trên web', color: '#1f9d8f' },
  display_ms: { label: 'Hiển thị', where: 'Pi', desc: 'Pi in hoặc vẽ kết quả lên màn hình', color: '#6b7385' },
}

export const TOTALS = {
  rtt_ms: 'Vòng gửi → nhận (câu 3)',
  server_ms: 'Tổng xử lý server',
  total_ms: 'Tổng đầu-cuối trên Pi',
}
