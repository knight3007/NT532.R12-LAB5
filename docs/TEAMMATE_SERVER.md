# Chạy Edge Server trên máy Windows của bạn

Chạy lệnh PowerShell từ thư mục `NT532.R12-LAB5`, trừ khi có ghi khác. Thay `<IP Hậu>`, `<IP bạn>`, `<tên>` bằng giá trị thực; bỏ dấu ngoặc nhọn.

## 1. Vai trò và sơ đồ

Máy Hậu chạy Kafka broker bằng Docker và Raspberry Pi client. Máy bạn chạy Edge Server, mô hình nhận diện, SQLite và web dashboard.

```text
Pi (máy Hậu) -> Kafka (máy Hậu, cổng 9092) -> Edge Server (máy bạn)
                                                 |
                                                 +-> SQLite + web (cổng 8000)
```

Edge Server đọc `send_image`, nhận diện khuôn mặt, ghi kết quả vào `receive_result`. Mọi người mở `http://<IP bạn>:8000`.

## 2. Điều kiện

- Máy bạn cùng Wi-Fi với máy Hậu; hỏi Hậu địa chỉ IP broker.
- Python 3.13: TensorFlow chưa có wheel cho 3.14.
- Node.js; khoảng 5 GB dung lượng trống; RAM khuyến nghị từ 8 GB.

## 3. Lấy mã nguồn

```powershell
git clone https://github.com/knight3007/NT532.R12-LAB5
cd NT532.R12-LAB5
git switch kafka
```

`Models/` đã có trong repo: file `.pb` khoảng 92 MB và `facemodel_th1.01.pkl`. `Dataset/` và `data/` không có trong repo; đây là bình thường.

## 4. Cài Python

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

`requirements.txt` cần có `kafka-python`, `scipy`, `six`; giữ `opencv-python<5`.

## 5. Build web

```powershell
cd web
npm install
npm run build
cd ..
```

Lệnh build tạo `web/dist`; thư mục này không có sẵn trong repo.

## 6. Kiểm tra broker

```powershell
.venv\Scripts\python scripts\kafka_smoke.py --kafka <IP Hậu>:9092
```

Hoặc kiểm tra cổng:

```powershell
Test-NetConnection <IP Hậu> -Port 9092
```

## 7. Chạy server

```powershell
$env:LAB5_KAFKA="<IP Hậu>:9092"
.venv\Scripts\python src\face_rec_flask.py
```

Chờ log `Model san sang`, rồi `Kafka consumer da ket noi`. Giữ dòng `TF_ENABLE_ONEDNN_OPTS=0` ở đầu file; bỏ dòng này làm PNet chậm khoảng 60 lần.

## 8. Mở cổng 8000

Mở PowerShell bằng **Run as Administrator**, chuyển đến thư mục repo rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\open_firewall.ps1 -PiIp LocalSubnet
```

`-PiIp LocalSubnet` cho các máy cùng mạng con truy cập cổng 8000. Script mặc định chỉ cho một IP Pi. Xem IP máy bạn bằng `ipconfig` (địa chỉ IPv4 của Wi-Fi).

## 9. Kiểm tra chạy đúng

Giữ server chạy. Mở PowerShell thứ hai trong thư mục repo:

```powershell
.venv\Scripts\python pi_client.py --transport kafka --kafka <IP Hậu>:9092 --source webcam --room A101 --client-id <tên> --count 10
```

Mở `http://localhost:8000`. Trang **Lịch sử** phải có dòng mới với Room ID `A101` và tên nhận diện.

## 10. Lỗi thường gặp

| Lỗi | Kiểm tra |
|---|---|
| Không kết nối được broker | Kiểm tra IP Hậu, tường lửa máy Hậu đã mở cổng 9092 và hai máy cùng Wi-Fi. IP Hậu có thể đổi do DHCP; hỏi lại Hậu. |
| Không cài được TensorFlow | Kiểm tra phiên bản Python; dùng 3.13. |
| Web trắng | Chạy lại `npm run build` trong `web/`. |
| Không có dữ liệu cũ | `data/` bị gitignore; máy mới chưa có lịch sử là bình thường. |
| Server chậm | Kiểm tra dòng `TF_ENABLE_ONEDNN_OPTS=0` ở đầu `src/face_rec_flask.py`. |

## 11. Quy ước

Không commit `data/`, ảnh mặt hoặc `logs/`. Nếu sửa mã nguồn, báo Hậu và làm trên nhánh riêng.
