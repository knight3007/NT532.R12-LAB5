# Cài và chạy Lab 5 trên Raspberry Pi 4

Pi chỉ chạy `pi_client.py` (chụp ảnh, gửi lên laptop, nhận kết quả, đo thời gian). Model chạy trên laptop.

Thay `<user>` bằng username đặt trong Raspberry Pi Imager và `<IP laptop>` bằng IPv4 của laptop (bước 1).

## 1. Laptop: bật server và mở cổng 8000

Chạy từ thư mục project:

```powershell
.venv\Scripts\python src/face_rec_flask.py
```

Wi-Fi trường thường bị Windows xếp là mạng **Public**, nên hộp thoại Allow mặc định không mở cổng cho mạng đó. Mở PowerShell **Run as Administrator** và chạy (luật áp cho mọi loại mạng, chỉ cổng 8000):

```powershell
New-NetFirewallRule -DisplayName "Lab5 Flask 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
```

Xem IP của laptop (dòng `IPv4 Address` của card Wi-Fi đang dùng; hoặc trường `addresses` ở `http://localhost:8000/api/health`, địa chỉ đầu tiên):

```powershell
ipconfig
```

## 2. Chép client lên Pi

Từ laptop, trong thư mục project:

```powershell
ssh <user>@knight3007.local "mkdir -p ~/lab5"
```

```powershell
scp pi_client.py <user>@knight3007.local:~/lab5/
```

## 3. Cài thư viện trên Pi

SSH vào Pi:

```powershell
ssh <user>@knight3007.local
```

Trên Pi:

```bash
sudo apt update
sudo apt install -y python3-picamera2 python3-opencv python3-requests
```

Dùng `python3` của hệ thống, không tạo venv: `picamera2` chỉ cài được qua `apt`. Bản Raspberry Pi OS desktop thường đã có sẵn `picamera2`.

## 4. Kiểm tra camera

```bash
rpicam-hello --list-cameras
```

Phải thấy 1 camera (ví dụ `imx219` hoặc `ov5647`). Nếu báo `No cameras available`: tắt Pi, cắm lại cáp camera (mặt tiếp xúc hướng đúng chiều), bật lại. Chụp thử:

```bash
rpicam-still -o ~/test.jpg
```

Trên Raspberry Pi OS cũ (Bullseye) lệnh tên là `libcamera-hello` và `libcamera-still`.

## 5. Kiểm tra Pi gọi được laptop

```bash
curl http://<IP laptop>:8000/api/health
```

Phải ra JSON có `"ok":true`. Nếu treo hoặc báo lỗi kết nối:
- Pi và laptop phải cùng một mạng Wi-Fi.
- Wi-Fi trường thường chặn các máy nói chuyện với nhau (client isolation). Khi đó cho cả Pi và laptop vào hotspot điện thoại.
- Kiểm tra lại tường lửa ở bước 1.

## 6. Chạy

```bash
cd ~/lab5
python3 pi_client.py --server http://<IP laptop>:8000
```

Mở `http://localhost:8000` trên laptop để xem video, kết quả và độ trễ. Nhấn `Ctrl+C` trên Pi để dừng; client in bảng thống kê thời gian từng giai đoạn.

Tùy chọn hay dùng:

| Tùy chọn | Ý nghĩa |
|---|---|
| `--show` | Mở cửa sổ camera có vẽ tên trên Pi (cần màn hình hoặc VNC) |
| `--token <khóa>` | Khóa gửi kèm header `X-Api-Key`, bắt buộc nếu server chạy với `LAB5_TOKEN` (mặc định lấy từ biến môi trường `LAB5_TOKEN`) |
| `--fps 5` | Giới hạn 5 frame/giây |
| `--count 100` | Dừng sau 100 lần thành công (đo câu 3) |
| `--width 1280 --height 720` | Đổi độ phân giải (chậm hơn) |
| `--quality 70` | Chất lượng JPEG thấp hơn, ảnh nhẹ hơn |

## Chạy client Kafka trên Pi

Laptop chạy broker Docker, Edge Server và web; Pi chỉ là client. Trên laptop, chép thêm file Kafka vào cùng thư mục với `pi_client.py` trên Pi:

```powershell
scp pi/kafka_io.py <user>@knight3007.local:~/lab5/
```

Trên Pi, cài thư viện và chạy (thay `<IP>` bằng IP LAN máy broker, `<ten>` bằng tên client):

```bash
python3 -m pip install --user --break-system-packages kafka-python
cd ~/lab5
python3 pi_client.py --transport kafka --kafka <IP>:9092 --room A101 --client-id <ten> --source picamera
```

`--source` có thể là `webcam` hoặc đường dẫn thư mục ảnh.

**Camera USB** (không phải Pi Camera): dùng `--source webcam`. `rpicam-hello` và `vcgencmd get_camera` chỉ thấy camera cắm cổng CSI, nên báo `no cameras available` là bình thường. Nếu Pi chưa có OpenCV và không dùng `sudo`, cài vào venv rồi chạy client bằng `.venv/bin/python`:

```bash
cd ~/lab5
python3 -m venv --system-site-packages .venv
.venv/bin/pip install "opencv-python-headless<5" kafka-python
```

Đặt camera sao cho thấy cả khuôn mặt từ trán tới cằm, không để đèn nằm sau đầu. Mặt bị cắt hoặc ngược sáng dễ bị nhận nhầm tên.

Mở cổng TCP 9092 trên tường lửa **máy broker** bằng PowerShell **Run as Administrator**:

```powershell
New-NetFirewallRule -DisplayName "Lab5 Kafka 9092" -Direction Inbound -Protocol TCP -LocalPort 9092 -Action Allow
```

Nếu đã có rule trên mà Pi vẫn bị timeout: Windows có thể đang giữ rule **Block** cho Docker (sinh ra khi bấm Cancel ở hộp thoại Allow), và Block luôn thắng Allow. Tắt rule đó (PowerShell **Run as Administrator**):

```powershell
Get-NetFirewallRule -DisplayName "com.docker.backend.exe" | Where-Object Action -eq Block | Disable-NetFirewallRule
```

Nếu vẫn không kết nối được, kiểm tra IP LAN máy broker và hai máy cùng mạng. Xem [README.md](README.md) để tạo topic, kiểm tra broker và bật Kafka trên Edge Server.

## 7. Lấy log về laptop

Mỗi lần chạy, Pi ghi `~/lab5/logs/<ngày-giờ>.jsonl`: mỗi dòng `recog` là một lần nhận diện kèm thời gian từng giai đoạn, dòng `summary` cuối là thống kê. Chép về laptop:

```powershell
scp -r <user>@knight3007.local:~/lab5/logs ./logs-pi
```

Toàn bộ lịch sử trên laptop nằm trong `data/lab5.db`. Có thể xuất CSV ở tab Độ trễ hoặc tại `http://localhost:8000/api/export.csv`.

## Khóa API (tùy chọn)

Mặc định server nhận ảnh từ bất kỳ máy nào trong cùng mạng. Muốn chỉ Pi của mình gửi được ảnh, đặt khóa khi chạy server trên laptop:

```powershell
$env:LAB5_TOKEN = "khoa-bi-mat-cua-nhom"; .venv\Scripts\python src/face_rec_flask.py
```

rồi chạy client trên Pi với cùng khóa:

```bash
python3 ~/lab5/pi_client.py --server http://<IP laptop>:8000 --token khoa-bi-mat-cua-nhom
```

Sai hoặc thiếu khóa, server trả `401` và client in `Loi: 401 Client Error`. Khóa chỉ bảo vệ việc gửi ảnh (`/api/recognize`, `/recog`). Web dashboard và lịch sử vẫn xem được từ mọi máy trong mạng.
