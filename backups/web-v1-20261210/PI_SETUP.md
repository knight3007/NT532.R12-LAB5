# Cài và chạy Lab 5 trên Raspberry Pi 4

Pi chỉ chạy `pi_client.py` (chụp ảnh, gửi lên laptop, nhận kết quả, đo thời gian). Model chạy trên laptop.

Thay `<user>` bằng username đặt trong Raspberry Pi Imager và `<IP laptop>` bằng IPv4 của laptop (bước 1).

## 1. Laptop: bật server và mở cổng 8000

Chạy từ thư mục project:

```powershell
.venv\Scripts\python src/face_rec_flask.py
```

Lần đầu Windows hỏi có cho Python nhận kết nối không: chọn **Allow** cho cả mạng Private. Nếu đã lỡ bấm Cancel, mở PowerShell **Run as Administrator** và chạy:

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
| `--fps 5` | Giới hạn 5 frame/giây |
| `--count 100` | Dừng sau 100 lần thành công (đo câu 3) |
| `--width 1280 --height 720` | Đổi độ phân giải (chậm hơn) |
| `--quality 70` | Chất lượng JPEG thấp hơn, ảnh nhẹ hơn |

## 7. Lấy log về laptop

Mỗi lần chạy, Pi ghi `~/lab5/logs/<ngày-giờ>.jsonl`: mỗi dòng `recog` là một lần nhận diện kèm thời gian từng giai đoạn, dòng `summary` cuối là thống kê. Chép về laptop:

```powershell
scp -r <user>@knight3007.local:~/lab5/logs ./logs-pi
```

Toàn bộ lịch sử trên laptop nằm trong `data/lab5.db`. Có thể xuất CSV ở tab Độ trễ hoặc tại `http://localhost:8000/api/export.csv`.
