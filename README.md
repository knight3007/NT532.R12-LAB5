# NT532.R12 – Lab 5: Nhận diện khuôn mặt trên Edge Server

Raspberry Pi 4 có Pi Camera chụp ảnh và gửi về Edge Server qua HTTP hoặc Kafka. Server tìm mặt bằng MTCNN, trích đặc trưng bằng FaceNet, phân loại bằng SVM, rồi trả tên người về cho Pi. Server lưu kết quả, đo độ trễ từng giai đoạn và có web dashboard để xem trực tiếp.

| Phần | Công nghệ |
|---|---|
| Tìm khuôn mặt | MTCNN (P-Net, R-Net, O-Net) |
| Trích đặc trưng | FaceNet Inception-ResNet-v1, pretrained `20180402-114759`, vector 512 chiều |
| Phân loại | SVM trên embedding. Độ tin cậy > 70% thì hiện tên, ngược lại là `Unknown` |
| Server | Python 3.13, TensorFlow 2.x (`tf.compat.v1`), Flask, SQLite |
| Dashboard | React 19 + Vite, recharts |
| Client | Raspberry Pi 4, Debian 13, Pi Camera v2 (IMX219), `picamera2` |

Độ chính xác trên tập test: **100%** (31 ảnh test, 599 ảnh train, 3 người). Chi tiết trong `Reports/`.

## Kiến trúc

```
┌────────────── Raspberry Pi 4 (client) ──────────────┐
│  Pi Camera v2 ──► pi_client.py                        │
│    chụp 640×480 ──► nén JPEG ──► POST /api/recognize  │
│    nhận JSON kết quả, đo capture/encode/rtt/network   │
└───────────────────────────┬──────────────────────────┘
                            │ HTTP, Wi-Fi (cổng 8000)
                            │ body: JPEG; header: X-Client-Id, X-Source,
                            │ X-Prev-Timing (số đo phía Pi của frame trước)
┌───────────────────────────▼──── Laptop: Edge Server (src/face_rec_flask.py) ─┐
│                                                                                │
│  decode JPEG ─► MTCNN (tìm mặt) ─► FaceNet (embedding 512) ─► SVM (tên, %)    │
│        │                                                         │             │
│        │            mặt lớn nhất quyết định kết quả của frame ◄──┘             │
│        ▼                                                                       │
│  vẽ khung + tên ─► trả JSON {status, name, confidence, faces, timing} về Pi    │
│        │                                                                       │
│        ├─► SQLite data/lab5.db + ảnh data/frames/<id>.jpg                      │
│        │   (chỉ lưu frame có mặt; frame "Not detected" chỉ hiện trực tiếp)    │
│        └─► Hub: /stream.mjpg (video) và /api/events (SSE)                      │
└───────────────────────────┬────────────────────────────────────────────────────┘
                            │ cùng origin, không CORS
┌───────────────────────────▼──── Web dashboard (web/, React) ──┐
│  Trực tiếp: video, kết quả hiện tại, nhịp kết nối với Pi       │
│  Độ trễ:    thống kê từng giai đoạn (trung bình, trung vị, p95)│
│  Lịch sử:   bảng kết quả, chi tiết từng frame, xuất CSV/HTML   │
└────────────────────────────────────────────────────────────────┘
```

Sơ đồ trên là luồng HTTP. Với Kafka (phần C/D): Pi (Producer) → `send_image` → broker → Edge Server (Consumer) → nhận diện → `receive_result` → Pi (Consumer) in kết quả. Server đồng thời ghi SQLite (cột `room_id`) và cập nhật web; `/api/recognize` vẫn chạy song song.

### Đo độ trễ (câu 3)

Mỗi frame được đo theo các giai đoạn sau:

| Giai đoạn | Nơi đo | Ý nghĩa |
|---|---|---|
| `capture_ms` | Pi | Chụp ảnh từ camera |
| `encode_ms` | Pi | Nén JPEG |
| `read_ms`, `decode_ms` | Server | Đọc request, giải nén ảnh |
| `detect_ms` | Server | MTCNN tìm mặt |
| `embed_ms` | Server | FaceNet trích đặc trưng |
| `classify_ms` | Server | SVM phân loại |
| `annotate_ms` | Server | Vẽ khung và tên lên ảnh |
| `server_ms` | Server | Toàn bộ thời gian xử lý, gồm cả ghi SQLite và lưu ảnh |
| `rtt_ms` | Pi | Từ lúc gửi ảnh đến lúc nhận xong kết quả |
| `network_ms` | Pi | `rtt_ms − server_ms`: mạng và HTTP hai chiều |
| `total_ms` | Pi | Tổng đầu-cuối: chụp + nén + vòng gửi→nhận + hiển thị |

Pi chỉ biết `rtt_ms` sau khi đã nhận kết quả. Vì vậy số đo phía Pi của một frame được gửi kèm request kế tiếp, trong header `X-Prev-Timing`, cùng `id` của frame đó. Server dùng `id` để ghi vào đúng dòng. Frame cuối cùng của mỗi lần chạy không có số đo phía Pi.

Ví dụ một frame trên Pi thật (ảnh 640×480, 1 mặt): tổng 182 ms = chụp 2.6 + nén 9.1 + vòng 170.3 ms. Trong 170.3 ms vòng, server mất 113.3 ms (MTCNN 75.6, FaceNet 34.6) và mạng mất 57.1 ms.

## Cây thư mục

```
.
├── README.md
├── PI_SETUP.md                 # Cài đặt và chạy client trên Raspberry Pi
├── docker-compose.yml          # Kafka broker 1 node, KRaft
├── requirements.txt            # Thư viện Python cho server
├── capture_faces.py            # Chụp ảnh khuôn mặt từ webcam để làm dataset
├── pi_client.py                # Client: Pi Camera / webcam / thư mục ảnh -> server, đo độ trễ
├── client.py                   # Client cũ gửi ảnh Base64 tới POST /recog
│
├── src/                        # Edge Server và pipeline huấn luyện
│   ├── face_rec_flask.py       # Server Flask: nhận diện, API, MJPEG, SSE, xuất CSV/HTML
│   ├── kafka_io.py             # Consumer ảnh và producer kết quả Kafka
│   ├── store.py                # Lưu kết quả vào SQLite, thống kê độ trễ
│   ├── align_dataset_mtcnn.py  # Cắt và căn mặt bằng MTCNN (160×160)
│   ├── classifier.py           # Huấn luyện / đánh giá SVM trên embedding FaceNet
│   ├── plot_eval.py            # Biểu đồ đánh giá: confusion matrix, PCA, learning curve
│   ├── plot_training.py        # Đường loss/accuracy theo epoch (minh họa)
│   ├── facenet.py              # Thư viện FaceNet (từ davidsandberg/facenet)
│   ├── align/                  # MTCNN: detect_face.py và trọng số det1-3.npy
│   ├── models/                 # Định nghĩa mạng FaceNet gốc (không dùng khi chạy)
│   └── generative/             # Mã gốc của facenet (không dùng)
│
├── Models/
│   ├── 20180402-114759.pb      # FaceNet đã đóng băng (frozen graph)
│   ├── facemodel_th1.01.pkl    # SVM server đang dùng
│   └── facemodel.pkl           # SVM huấn luyện mặc định
│
├── Reports/                    # Kết quả đánh giá model
│   ├── confusion_matrix.png, embedding_pca.png, learning_curve.png,
│   │   confidence_hist.png, training_curves.png
│   ├── eval_metrics.json, training_metrics.json
│   └── embeddings.npz          # Bộ nhớ đệm embedding
│
├── web/                        # Dashboard React (Vite)
│   ├── src/
│   │   ├── App.jsx             # Khung trang, thanh trạng thái, các tab
│   │   ├── live.jsx            # Kết nối SSE dùng chung cho mọi tab
│   │   ├── api.js              # Gọi API, định dạng số, tên giai đoạn
│   │   ├── pages/              # Live.jsx, Latency.jsx, History.jsx
│   │   └── components/         # FrameDetail, Heartbeat, Waterfall
│   └── package.json
│
├── pi/                         # Lấy từ Raspberry Pi
│   ├── pi_client.py            # Bản đang chạy trên Pi
│   ├── kafka_io.py             # Client Kafka cần chép cùng pi_client.py lên Pi
│   ├── config.txt              # /boot/firmware/config.txt (camera_auto_detect=0, dtoverlay=imx219)
│   └── logs/                   # Log JSONL các lần chạy trên Pi
│
├── logs-pi/                    # Log JSONL của các lần chạy thử đầu tiên trên Pi
├── history/                    # File xuất lịch sử nhận diện (CSV, HTML)
├── scripts/
│   ├── kafka_smoke.py          # Gửi/nhận một thông điệp để kiểm tra broker
│   └── open_firewall.ps1       # Mở cổng 8000 trên tường lửa Windows, chỉ cho IP của Pi
├── docs/
│   └── TEAMMATE_SERVER.md      # Hướng dẫn chạy Edge Server trên máy thành viên
└── backups/                    # Bản lưu web và server trước khi chỉnh giao diện
```

Không có trong repo: `Dataset/` (ảnh khuôn mặt), `data/` (SQLite và ảnh frame), checkpoint FaceNet `.ckpt`, `.venv/`, `web/node_modules/`, `web/dist/`.

## Chạy

### 1. Server (laptop, Windows)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt scipy six
cd web; npm install; npm run build; cd ..
.venv\Scripts\python src/face_rec_flask.py
```

Server nghe ở `0.0.0.0:8000`. Mở dashboard tại `http://localhost:8000`.

- Cần Python 3.13: TensorFlow chưa có bản cho 3.14.
- Windows có thể chặn cổng 8000 khi Wi-Fi là mạng Public. Chạy `scripts/open_firewall.ps1 -PiIp <IP Pi>` bằng PowerShell quyền Administrator.

### 2. Client (Raspberry Pi)

Xem [PI_SETUP.md](PI_SETUP.md). Chạy nhanh:

```bash
python3 pi_client.py --server http://<IP laptop>:8000 --fps 2
```

Thử không cần Pi, chạy trên laptop:

```powershell
.venv\Scripts\python pi_client.py --server http://127.0.0.1:8000 --source webcam
.venv\Scripts\python pi_client.py --server http://127.0.0.1:8000 --source <thư mục ảnh>
```

### 3. Huấn luyện lại (khi thêm người)

```powershell
python capture_faces.py --name <Ten> --count 200
python src/align_dataset_mtcnn.py Dataset/raw_image Dataset/processed_image --image_size 160 --margin 32 --random_order
python src/classifier.py TRAIN Dataset/processed_image Models/20180402-114759.pb Models/facemodel.pkl --batch_size 1000
python src/plot_eval.py
```

Server đọc `Models/facemodel_th1.01.pkl`. Huấn luyện ra file khác thì sửa `CLASSIFIER_PATH` trong `src/face_rec_flask.py`.

## Chạy bản Kafka

Broker Docker, Edge Server và web chạy trên cùng một máy; Pi chỉ là client. Nếu muốn tách Edge Server sang máy khác, xem [docs/TEAMMATE_SERVER.md](docs/TEAMMATE_SERVER.md). Thay `<IP>` bằng IP LAN của máy broker; broker chạy KRaft 1 node, không cần ZooKeeper.

Trên máy broker, trong thư mục project (PowerShell):

```powershell
$env:LAB5_HOST_IP="<IP>"
docker compose up -d
docker exec kafka bash -c "cd /opt/bitnami/kafka/bin && kafka-topics.sh --create --if-not-exists --bootstrap-server <IP>:9092 --replication-factor 1 --partitions 1 --topic send_image"
docker exec kafka bash -c "cd /opt/bitnami/kafka/bin && kafka-topics.sh --create --if-not-exists --bootstrap-server <IP>:9092 --replication-factor 1 --partitions 1 --topic receive_result"
python scripts/kafka_smoke.py --kafka <IP>:9092
```

Mở PowerShell **Run as Administrator** trên máy broker để cho máy khác vào cổng 9092:

```powershell
New-NetFirewallRule -DisplayName "Lab5 Kafka 9092" -Direction Inbound -Protocol TCP -LocalPort 9092 -Action Allow
```

Trên máy Edge Server (PowerShell):

```powershell
$env:LAB5_KAFKA="<IP>:9092"
python src/face_rec_flask.py
```

Chờ log `Kafka consumer da ket noi`. Không đặt `LAB5_KAFKA` thì server chỉ chạy HTTP như trước. Client trên Pi: cài `kafka-python`, chép `pi/kafka_io.py` cạnh `pi_client.py` (xem [PI_SETUP.md](PI_SETUP.md)), rồi chạy:

```bash
python3 pi_client.py --transport kafka --kafka <IP>:9092 --room A101 --client-id <ten> --source picamera
```

`--source` nhận `picamera`, `webcam` hoặc đường dẫn thư mục ảnh. `send_image`: value là JPEG, key là `client_id`, headers gồm `seq`, `room_id`, `source`, `prev_timing` (nếu có). `receive_result`: value là JSON `{id,status,name,confidence,faces,process_ms,timing,client_id,seq,room_id}`. Trang **Lịch sử** có cột và ô lọc Room ID; Timestamp dạng `HH:MM:SS dd/mm/YYYY`.

## API chính

| Phương thức | Đường dẫn | Mô tả |
|---|---|---|
| POST | `/api/recognize` | Gửi ảnh JPEG, nhận `{id, status, name, confidence, faces, process_ms, timing, room_id}` |
| GET | `/api/health` | Trạng thái server, Pi online, FPS |
| GET | `/api/history` | Lịch sử (`limit`, `offset`, `status`, `name`, `room`) |
| GET | `/api/stats` | Thống kê độ trễ từng giai đoạn |
| GET | `/api/export.csv`, `/api/export.html` | Xuất lịch sử, lưu bản vào `history/`; HTML nhận `?room=`, CSV xuất toàn bộ |
| GET | `/api/events` | SSE: kết quả mới theo thời gian thực |
| GET | `/stream.mjpg` | Video MJPEG có vẽ khung mặt |

`status` có 3 giá trị:
- `recognized`: nhận ra người, độ tin cậy > 70%.
- `unknown`: thấy mặt nhưng không chắc là ai.
- `not_detected`: không có mặt trong ảnh.

Ảnh có nhiều mặt thì mặt lớn nhất quyết định kết quả. Các mặt còn lại vẫn có trong `faces`.

Biến môi trường tùy chọn:
- `LAB5_TOKEN`: bắt buộc header `X-Api-Key` khi gửi ảnh.
- `LAB5_FRAMES_KEEP`: số ảnh frame giữ lại, mặc định 5000.
- `LAB5_KAFKA`: địa chỉ broker `host:9092` để bật Kafka song song với HTTP.
