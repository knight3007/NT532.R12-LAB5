"""Client chay tren Raspberry Pi: chup anh tu Pi Camera, gui len Edge Server, nhan nhan ve.

Cau 3: moi lan nhan dien thanh cong ghi 1 dong JSONL vao logs/<YYYYMMDD-HHMMSS>.jsonl
voi thoi gian tung giai doan (ms):

    capture   lay frame tu camera
    encode    nen JPEG
    rtt       tu luc Pi gui anh den luc nhan xong ket qua   <- thoi gian de bai yeu cau
      server    tong thoi gian xu ly trong server, gom:
                read, decode, queue, detect (MTCNN), embed (FaceNet), classify (SVM), annotate
      network   rtt - server: truyen anh di, truyen ket qua ve, overhead HTTP
    display   in / ve ket qua len man hinh
    total     tu luc bat dau chup den luc hien xong ket qua

Moi phien con co dong `run` (cau hinh luc bat dau), `fault` (loi) va `summary` (thong ke cuoi phien).

Cai tren Pi (Raspberry Pi OS):
    sudo apt install -y python3-picamera2 python3-opencv python3-requests

Chay:
    python3 pi_client.py --server http://<IP laptop>:8000
    python3 pi_client.py --transport kafka --kafka <IP laptop>:9092 --room <Room ID>
Thu tren laptop khong can Pi:
    python pi_client.py --source webcam
    python pi_client.py --source Dataset/test_image --fps 2 --count 30
Nhan Ctrl+C de dung va in thong ke.
"""
import argparse
import itertools
import json
import os
import socket
import statistics
import time
from datetime import datetime
from pathlib import Path

import cv2
import requests

SERVER_STAGES = ("read_ms", "decode_ms", "queue_ms", "detect_ms", "embed_ms", "classify_ms",
                 "annotate_ms", "server_ms")
CLIENT_STAGES = ("capture_ms", "encode_ms", "rtt_ms", "network_ms", "display_ms", "total_ms")


def parse_args():
    ap = argparse.ArgumentParser(description="Client nhan dien khuon mat cho Raspberry Pi")
    ap.add_argument("--server", default="http://127.0.0.1:8000", help="dia chi Edge Server")
    ap.add_argument("--transport", choices=("http", "kafka"), default="http", help="giao thuc gui anh")
    ap.add_argument("--kafka", default=os.environ.get("LAB5_KAFKA", "192.168.1.10:9092"),
                    help="dia chi Kafka broker")
    ap.add_argument("--room", default="", help="Room ID")
    ap.add_argument("--client-id", default=socket.gethostname(), help="ma client")
    ap.add_argument("--source", default="picamera",
                    help="picamera | webcam | thu muc anh (de thu khong can Pi)")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--quality", type=int, default=80, help="chat luong JPEG (1-100)")
    ap.add_argument("--fps", type=float, default=0, help="gioi han so frame/giay, 0 = nhanh nhat co the")
    ap.add_argument("--count", type=int, default=0, help="dung sau N lan thanh cong, 0 = chay mai")
    ap.add_argument("--timeout", type=float, default=5.0, help="giay cho server tra loi")
    ap.add_argument("--log-dir", default="logs", help="thu muc ghi file JSONL")
    ap.add_argument("--show", action="store_true", help="mo cua so xem anh kem ket qua (can man hinh)")
    ap.add_argument("--token", default=os.environ.get("LAB5_TOKEN", ""),
                    help="khoa X-Api-Key neu server dat LAB5_TOKEN (mac dinh lay tu bien moi truong)")
    return ap.parse_args()


def ms_since(started):
    return round((time.perf_counter() - started) * 1000, 2)


# ---------------------------------------------------------------- nguon anh

def picamera_frames(width, height):
    from picamera2 import Picamera2

    cam = Picamera2()
    # "RGB888" cua picamera2 xep byte theo thu tu BGR, dung thang duoc voi OpenCV
    cam.configure(cam.create_video_configuration(main={"format": "RGB888", "size": (width, height)}))
    cam.start()
    time.sleep(1)  # Cho camera tu chinh sang
    try:
        while True:
            yield cam.capture_array()
    finally:
        cam.stop()


def on_raspberry_pi():
    try:
        return "Raspberry Pi" in Path("/proc/device-tree/model").read_text(errors="ignore")
    except OSError:
        return False


def webcam_frames(width, height):
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if not cap.isOpened():
        raise SystemExit("Khong mo duoc webcam")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                raise SystemExit("Mat ket noi webcam")
            yield frame
    finally:
        cap.release()


def folder_frames(folder):
    paths = sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not paths:
        raise SystemExit(f"Khong co anh trong {folder}")
    for path in itertools.cycle(paths):
        frame = cv2.imread(str(path))
        if frame is not None:
            yield frame


def open_source(args):
    if args.source == "picamera":
        return picamera_frames(args.width, args.height)
    if args.source == "webcam":
        return webcam_frames(args.width, args.height)
    return folder_frames(args.source)


# ---------------------------------------------------------------- log JSONL

class EventLog:
    """Ghi su kien dang JSONL: {"seq", "time", "kind", "level", "text", ...truong them}."""

    def __init__(self, log_dir):
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        self.path = Path(log_dir) / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
        self.file = self.path.open("a", encoding="utf-8")
        self.seq = 0

    def write(self, kind, text, level="info", **fields):
        self.seq += 1
        record = {"seq": self.seq, "time": time.time(), "kind": kind, "level": level, "text": text, **fields}
        self.file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.file.flush()  # Mat dien giua chung van con log
        return record

    def close(self):
        self.file.close()


# ---------------------------------------------------------------- goi server va do thoi gian

def recognize_remote(session, server, jpeg, prev_timing=None, timeout=5.0, token="", source="",
                     client_id="", room_id=""):
    """Gui 1 anh JPEG len server va cho ket qua.

    Tra ve (ket_qua_json, rtt_ms). rtt_ms tinh tu luc bat dau gui anh den luc nhan va doc xong
    ket qua, gom mang di + xu ly tren server + mang ve.
    """
    headers = {"Content-Type": "image/jpeg", "X-Client-Id": client_id, "X-Room-Id": room_id}
    if source:
        # Nguon anh: picamera / usbcam = Pi that; webcam / folder = gia lap tren may khac
        headers["X-Source"] = source
    if token:
        headers["X-Api-Key"] = token
    if prev_timing:
        # Thoi gian phia Pi cua frame truoc, kem id cua frame do de server ghi dung dong,
        # ke ca khi giua chung co frame bi loi
        payload = {k: prev_timing[k] for k in CLIENT_STAGES}
        payload["id"] = prev_timing.get("server_id")  # None: frame truoc khong duoc server luu
        headers["X-Prev-Timing"] = json.dumps(payload)

    started = time.perf_counter()
    response = session.post(f"{server}/api/recognize", data=jpeg, headers=headers, timeout=timeout)
    response.raise_for_status()
    result = response.json()
    return result, ms_since(started)


def recognize_kafka(client, jpeg, seq, room_id, source, prev_timing, timeout):
    """Gui anh qua Kafka va do thoi gian vong di ve."""
    started = time.perf_counter()
    result = client.request(jpeg, seq, room_id, source, prev_timing, timeout)
    if result.get("status") == "error":
        raise RuntimeError(result.get("error", "Kafka xu ly loi"))
    return result, ms_since(started)


def measure_once(frames, session, args, prev_timing=None, show=None, seq=None):
    """Chup, gui, nhan va hien 1 frame. Tra ve (ket_qua, timing, thong_tin_frame).

    Nem requests.RequestException neu gui loi.
    """
    total_started = time.perf_counter()
    timing = {}

    started = time.perf_counter()
    frame = next(frames)
    timing["capture_ms"] = ms_since(started)

    started = time.perf_counter()
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, args.quality])
    if not ok:
        raise ValueError("Khong nen duoc JPEG")
    jpeg = buf.tobytes()
    timing["encode_ms"] = ms_since(started)

    source = args.source if args.source in ("picamera", "webcam") else "folder"
    if source == "webcam" and on_raspberry_pi():
        source = "usbcam"  # camera USB tren Pi that; server coi "webcam" la client gia lap
    if args.transport == "kafka":
        payload = None
        if prev_timing:
            payload = {k: prev_timing[k] for k in CLIENT_STAGES}
            payload["id"] = prev_timing.get("server_id")
        result, timing["rtt_ms"] = recognize_kafka(session, jpeg, seq, args.room, source, payload, args.timeout)
    else:
        result, timing["rtt_ms"] = recognize_remote(session, args.server, jpeg, prev_timing, args.timeout,
                                                   args.token, source, args.client_id, args.room)
    timing["server_id"] = result.get("id")
    server = result.get("timing", {})
    timing["server"] = server
    timing["network_ms"] = round(timing["rtt_ms"] - server.get("server_ms", 0.0), 2)

    started = time.perf_counter()
    if show:
        show(frame, result)
    timing["display_ms"] = ms_since(started)
    timing["total_ms"] = ms_since(total_started)

    info = {"width": frame.shape[1], "height": frame.shape[0], "jpeg_kb": round(len(jpeg) / 1024, 1),
            "quality": args.quality}
    return result, timing, info


def describe(result, timing, info):
    """Mot dong de doc, giong cot `text` trong log."""
    s = timing["server"]
    conf = f"{result['confidence']:.1%}" if result["faces"] else "-"
    return (f"{result['name']} {conf} | tong {timing['total_ms']:.0f} ms = camera {timing['capture_ms']:.0f}"
            f" + jpeg {timing['encode_ms']:.0f} + vong {timing['rtt_ms']:.0f}"
            f" [server {s.get('server_ms', 0):.0f}: mtcnn {s.get('detect_ms', 0):.0f}, facenet {s.get('embed_ms', 0):.0f},"
            f" svm {s.get('classify_ms', 0):.1f}; mang {timing['network_ms']:.0f}]"
            f" + hien {timing['display_ms']:.0f} | {info['jpeg_kb']:.0f} KB")


def stage_stats(values):
    values = sorted(values)
    p95 = values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]
    return {"n": len(values), "mean": round(statistics.mean(values), 2), "median": round(statistics.median(values), 2),
            "p95": round(p95, 2), "min": round(values[0], 2), "max": round(values[-1], 2)}


def summarize(timings):
    """Thong ke tung giai doan tren cac lan thanh cong."""
    stats = {}
    for key in CLIENT_STAGES:
        stats[key] = stage_stats([t[key] for t in timings])
    for key in SERVER_STAGES:
        values = [t["server"][key] for t in timings if key in t["server"]]
        if values:
            stats[f"server.{key}"] = stage_stats(values)
    return stats


def print_summary(stats):
    print(f"\n{'giai doan':<22}{'n':>5}{'tb':>9}{'trung vi':>10}{'p95':>9}{'min':>9}{'max':>9}  (ms)")
    for key, s in stats.items():
        print(f"{key:<22}{s['n']:>5}{s['mean']:>9.1f}{s['median']:>10.1f}{s['p95']:>9.1f}{s['min']:>9.1f}{s['max']:>9.1f}")


def make_display():
    def show(frame, result):
        for face in result["faces"]:
            x1, y1, x2, y2 = face["bbox"]
            color = (60, 60, 230) if face["name"] == "Unknown" else (80, 200, 60)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, f"{face['name']} {face['confidence']:.0%}", (x1, max(y1 - 8, 15)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.imshow("Pi client", frame)
        cv2.waitKey(1)
    return show


def main():
    args = parse_args()
    args.server = args.server.rstrip("/")
    if args.transport == "kafka":
        if (Path(__file__).parent / "kafka_io.py").exists():
            from kafka_io import KafkaClient
        else:
            from src.kafka_io import KafkaClient
        try:
            session = KafkaClient(args.kafka, args.client_id)
        except RuntimeError as e:
            raise SystemExit(str(e)) from e
        health = {"classes": []}
    else:
        session = requests.Session()  # Giu ket noi TCP giua cac frame, do bot thoi gian bat tay
        try:
            health = session.get(f"{args.server}/api/health", timeout=args.timeout).json()
        except requests.RequestException as e:
            raise SystemExit(f"Khong ket noi duoc server {args.server}: {e}")
        print(f"Server OK, lop: {', '.join(health['classes'])}")

    log = EventLog(args.log_dir)
    endpoint = args.kafka if args.transport == "kafka" else args.server
    log.write("run", f"bat dau phien, server {endpoint}, nguon {args.source}",
              config={k: v for k, v in vars(args).items()}, client=args.client_id,
              classes=health["classes"])
    print(f"Ghi log: {log.path}")

    timings, prev_timing, faults = [], None, 0
    statuses = {}  # So lan recognized / unknown / not_detected
    min_gap = 1 / args.fps if args.fps > 0 else 0
    frames = open_source(args)
    show = make_display() if args.show else None
    frame_seq = itertools.count(1)

    try:
        while not args.count or len(timings) < args.count:
            loop_started = time.perf_counter()
            try:
                result, timing, info = measure_once(frames, session, args, prev_timing, show,
                                                    next(frame_seq))
            except (requests.RequestException, TimeoutError, RuntimeError, ValueError) as e:
                faults += 1
                log.write("fault", f"gui anh loi: {e}", level="warn")
                print(f"Loi: {e}")
                time.sleep(1)
                continue

            prev_timing = timing
            timings.append(timing)
            text = describe(result, timing, info)
            statuses[result["status"]] = statuses.get(result["status"], 0) + 1
            level = "info" if result["status"] == "recognized" else "warn"
            log.write("recog", text, level=level,
                      result={k: result[k] for k in ("status", "name", "confidence", "faces")},
                      server_id=result.get("id"), frame=info, timing=timing)
            print(f"[{len(timings)}] {text}")

            wait = min_gap - (time.perf_counter() - loop_started)
            if wait > 0:
                time.sleep(wait)
    except KeyboardInterrupt:
        pass
    finally:
        if timings:
            stats = summarize(timings)
            counts = ", ".join(f"{k} {v}" for k, v in sorted(statuses.items()))
            log.write("summary", f"{len(timings)} lan thanh cong ({counts}), {faults} loi, "
                                 f"vong trung binh {stats['rtt_ms']['mean']:.1f} ms",
                      ok=len(timings), faults=faults, statuses=statuses, stats=stats)
            print_summary(stats)
            print(f"Ket qua: {counts}")
        log.close()
        session.close()
        if args.show:
            cv2.destroyAllWindows()
        print(f"Log: {log.path}")


if __name__ == "__main__":
    main()
