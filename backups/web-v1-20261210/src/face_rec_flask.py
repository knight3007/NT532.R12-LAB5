"""Edge server nhan dien khuon mat (chay tren laptop).

Luong: Pi gui JPEG -> server nhan dien -> tra nhan ve Pi, dong thoi phat video co khung mat
va ket qua len web dashboard.

API:
    GET  /                 web dashboard (React, build trong web/dist)
    POST /api/recognize    body JPEG tho (Content-Type: image/jpeg) hoac multipart truong `image`
                           header tuy chon: X-Client-Id,
                           X-Prev-Timing (JSON thoi gian phia Pi cua frame truoc: capture_ms, encode_ms,
                           rtt_ms, network_ms, display_ms, total_ms)
                           -> JSON {id, status, name, confidence, faces[{name, confidence, bbox}], process_ms, timing}
    GET  /api/health       trang thai server va Pi
    GET  /api/history      lich su trong SQLite (?limit, offset, status, name)
    GET  /api/stats        thong ke thoi gian tung buoc va so luong theo trang thai (?limit)
    GET  /api/export.csv   toan bo lich su dang CSV
    GET  /api/model        thong tin model va ket qua danh gia trong Reports/
    GET  /api/events       Server-Sent Events: moi ket qua moi
    GET  /stream.mjpg      video MJPEG frame moi nhat co ve khung mat
    GET  /reports/<file>   anh do thi trong Reports/
    GET  /api/frames/<id>.jpg  anh (da ve khung) cua 1 lan nhan dien trong lich su
    POST /recog            API cu cho client.py (form `image` Base64) -> tra ve ten dang text

Chay: python src/face_rec_flask.py   (nghe 0.0.0.0:8000)
"""
import os

# oneDNN dung lai kernel cho moi kich thuoc anh vao; PNet cua MTCNN chay nhieu ti le khac nhau
# nen bi cham ~60 lan (do tren TF 2.22: ~5000 ms so voi ~40 ms). Phai dat truoc khi import tensorflow.
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import base64
import binascii
import json
import pickle
import queue
import socket
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import tensorflow as tf
from flask import Flask, Response, abort, jsonify, request, send_from_directory
from flask_cors import CORS

import align.detect_face
import facenet
from store import Store


PROJECT_DIR = Path(__file__).resolve().parents[1]
CLASSIFIER_PATH = PROJECT_DIR / "Models" / "facemodel_th1.01.pkl"
FACENET_MODEL_PATH = PROJECT_DIR / "Models" / "20180402-114759.pb"
MTCNN_MODEL_DIR = PROJECT_DIR / "src" / "align"
WEB_DIR = PROJECT_DIR / "web" / "dist"  # Ban build cua app React (cd web && npm run build)
REPORTS_DIR = PROJECT_DIR / "Reports"
DB_PATH = PROJECT_DIR / "data" / "lab5.db"
FRAMES_DIR = PROJECT_DIR / "data" / "frames"  # anh da ve khung cua tung lan nhan dien, ten = id

MIN_FACE_SIZE = 20
MTCNN_THRESHOLDS = [0.6, 0.7, 0.7]
MTCNN_SCALE_FACTOR = 0.709
INPUT_IMAGE_SIZE = 160
FACE_MARGIN = 32
RECOGNITION_THRESHOLD = 0.5
UNKNOWN = "Unknown"  # Thay mat nhung do tin cay <= nguong
NOT_DETECTED = "Not detected"  # MTCNN khong tim thay mat nao
CLIENT_ONLINE_S = 3.0  # Khong co frame moi trong khoang nay thi coi Pi offline

# ---------------------------------------------------------------- model

with CLASSIFIER_PATH.open("rb") as classifier_file:
    classifier, class_names = pickle.load(classifier_file)

print(f"Loaded classifier: {CLASSIFIER_PATH}")

graph = tf.Graph()

with graph.as_default():
    gpu_options = tf.compat.v1.GPUOptions(
        per_process_gpu_memory_fraction=0.6,
    )
    session_config = tf.compat.v1.ConfigProto(gpu_options=gpu_options)
    session = tf.compat.v1.Session(graph=graph, config=session_config)

    with session.as_default():
        facenet.load_model(str(FACENET_MODEL_PATH))

        images_placeholder = graph.get_tensor_by_name("input:0")
        embeddings = graph.get_tensor_by_name("embeddings:0")
        phase_train_placeholder = graph.get_tensor_by_name("phase_train:0")

        pnet, rnet, onet = align.detect_face.create_mtcnn(
            session, str(MTCNN_MODEL_DIR)
        )

        # Chay thu 1 lan: lan dau TF khoi tao kernel mat ~3 s, khong de frame dau tien cua Pi chiu
        session.run(embeddings, feed_dict={
            images_placeholder: np.zeros((1, INPUT_IMAGE_SIZE, INPUT_IMAGE_SIZE, 3), np.float32),
            phase_train_placeholder: False,
        })
        align.detect_face.detect_face(np.zeros((480, 640, 3), np.uint8), MIN_FACE_SIZE, pnet, rnet, onet,
                                      MTCNN_THRESHOLDS, MTCNN_SCALE_FACTOR)
        print("Model san sang")

# Flask chay da luong, nhung chi cho mot request dung session TF tai mot thoi diem
inference_lock = threading.Lock()


def ms_since(started):
    return round((time.perf_counter() - started) * 1000, 2)


def recognize(frame_rgb, timing=None):
    """Tim va nhan dien moi khuon mat trong anh RGB.

    Tra ve list {"name", "confidence", "bbox": [x1, y1, x2, y2]}, sap theo dien tich giam dan.
    Neu truyen dict `timing`, ghi them thoi gian tung buoc (ms): queue, detect, embed, classify.
    """
    timing = {} if timing is None else timing
    height, width = frame_rgb.shape[:2]
    half_margin = FACE_MARGIN // 2

    started = time.perf_counter()
    with inference_lock:
        timing["queue_ms"] = ms_since(started)  # Cho request khac dung xong model

        started = time.perf_counter()
        bounding_boxes, _ = align.detect_face.detect_face(
            frame_rgb, MIN_FACE_SIZE, pnet, rnet, onet,
            MTCNN_THRESHOLDS, MTCNN_SCALE_FACTOR,
        )

        boxes, crops = [], []
        for box in bounding_boxes:
            left, top, right, bottom = box[:4]
            x1 = int(max(left - half_margin, 0))
            y1 = int(max(top - half_margin, 0))
            x2 = int(min(right + half_margin, width))
            y2 = int(min(bottom + half_margin, height))
            if x2 <= x1 or y2 <= y1:
                continue
            face = cv2.resize(frame_rgb[y1:y2, x1:x2], (INPUT_IMAGE_SIZE, INPUT_IMAGE_SIZE),
                              interpolation=cv2.INTER_CUBIC)
            boxes.append([x1, y1, x2, y2])
            crops.append(facenet.prewhiten(face))
        timing["detect_ms"] = ms_since(started)  # MTCNN + cat, resize, chuan hoa mat

        timing["embed_ms"] = timing["classify_ms"] = 0.0
        if not crops:
            return []

        # Mot lan chay FaceNet cho tat ca khuon mat trong anh
        started = time.perf_counter()
        face_embeddings = session.run(
            embeddings,
            feed_dict={images_placeholder: np.stack(crops), phase_train_placeholder: False},
        )
        timing["embed_ms"] = ms_since(started)

    started = time.perf_counter()
    faces = []
    for bbox, probabilities in zip(boxes, classifier.predict_proba(face_embeddings)):
        best_index = int(np.argmax(probabilities))
        confidence = float(probabilities[best_index])
        name = class_names[best_index] if confidence > RECOGNITION_THRESHOLD else UNKNOWN
        faces.append({"name": name, "confidence": round(confidence, 4), "bbox": bbox})

    faces.sort(key=lambda f: (f["bbox"][2] - f["bbox"][0]) * (f["bbox"][3] - f["bbox"][1]), reverse=True)
    timing["classify_ms"] = ms_since(started)
    return faces


def face_status(faces):
    """recognized: mat lon nhat la nguoi quen; unknown: co mat nhung khong chac; not_detected: khong co mat."""
    if not faces:
        return "not_detected"
    return "unknown" if faces[0]["name"] == UNKNOWN else "recognized"


def annotate(frame_bgr, faces):
    """Ve khung va ten len anh, tra ve JPEG."""
    scale = max(frame_bgr.shape[1] / 640, 1.0)  # Chu va net to theo anh, anh lon van doc duoc
    font, thick, pad = 0.6 * scale, max(int(2 * scale), 1), int(5 * scale)
    for face in faces:
        x1, y1, x2, y2 = face["bbox"]
        known = face["name"] != UNKNOWN
        color = (80, 200, 60) if known else (60, 60, 230)
        label = f"{face['name']} {face['confidence']:.0%}"
        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), color, thick)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font, thick)
        top = max(y1 - th - 2 * pad, 0)
        cv2.rectangle(frame_bgr, (x1, top), (x1 + tw + 2 * pad, top + th + 2 * pad), color, -1)
        cv2.putText(frame_bgr, label, (x1 + pad, top + th + pad), cv2.FONT_HERSHEY_SIMPLEX, font,
                    (255, 255, 255), thick)
    ok, jpeg = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return jpeg.tobytes() if ok else None


# ---------------------------------------------------------------- trang thai chung cho web

class Hub:
    """Giu frame moi nhat, phat ket qua cho cac trinh duyet dang mo."""

    def __init__(self):
        self.frame_cond = threading.Condition()
        self.jpeg = None
        self.seq = 0
        self.last_frame_at = 0.0
        self.frame_times = deque(maxlen=30)
        self.last_row = {}  # client -> id dong SQLite cua frame gan nhat, de dien timing phia Pi sau
        self.subscribers = set()
        self.sub_lock = threading.Lock()

    def fps(self):
        if len(self.frame_times) < 2:
            return 0.0
        span = self.frame_times[-1] - self.frame_times[0]
        return round((len(self.frame_times) - 1) / span, 1) if span > 0 else 0.0

    def client_online(self):
        return time.time() - self.last_frame_at < CLIENT_ONLINE_S

    def publish(self, jpeg, event):
        now = time.time()
        with self.frame_cond:
            self.seq += 1
            event["seq"] = self.seq
            if jpeg is not None:
                self.jpeg = jpeg
            self.last_frame_at = now
            self.frame_times.append(now)
            event["fps"] = self.fps()
            self.frame_cond.notify_all()

        with self.sub_lock:
            for q in list(self.subscribers):
                try:
                    q.put_nowait(event)
                except queue.Full:
                    pass  # Trinh duyet doc cham thi bo bot su kien, khong chan Pi
        return event

    def subscribe(self):
        q = queue.Queue(maxsize=50)
        with self.sub_lock:
            self.subscribers.add(q)
        return q

    def unsubscribe(self, q):
        with self.sub_lock:
            self.subscribers.discard(q)

    def wait_frame(self, last_seq, timeout):
        with self.frame_cond:
            self.frame_cond.wait_for(lambda: self.seq != last_seq and self.jpeg is not None, timeout)
            return self.seq, self.jpeg


hub = Hub()
store = Store(DB_PATH)

# ---------------------------------------------------------------- Flask

app = Flask(__name__, static_folder=None)
CORS(app)


def decode_jpeg(data):
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)


def json_header(name):
    try:
        value = json.loads(request.headers[name])
        return value if isinstance(value, dict) else None
    except (KeyError, ValueError):
        return None


@app.route("/api/recognize", methods=["POST"])
def api_recognize():
    """Nhan dien 1 anh. `timing` trong response la thoi gian tung buoc tren server (ms):
    read (doc body), decode (JPEG -> anh), queue, detect, embed, classify, annotate (ve + phat web),
    server_ms la tong tu luc Flask goi ham den luc tao xong response.
    """
    request_started = time.perf_counter()
    received_at = time.time()
    timing = {}

    started = time.perf_counter()
    if "image" in request.files:
        data = request.files["image"].read()
    else:
        data = request.get_data()
    timing["read_ms"] = ms_since(started)

    started = time.perf_counter()
    frame_bgr = decode_jpeg(data)
    if frame_bgr is None:
        return jsonify({"error": "Khong doc duoc anh JPEG"}), 400
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    timing["decode_ms"] = ms_since(started)

    faces = recognize(frame_rgb, timing)
    process_ms = round(timing["detect_ms"] + timing["embed_ms"] + timing["classify_ms"], 1)

    best = faces[0] if faces else {"name": NOT_DETECTED, "confidence": 0.0}
    client = request.headers.get("X-Client-Id", request.remote_addr)
    event = {
        "time": received_at,
        "client": client,
        # Client chay ngay tren laptop (gia lap bang anh/webcam), khong phai Pi that
        "local": request.remote_addr in LOCAL_ADDRESSES,
        "status": face_status(faces),
        "name": best["name"],
        "confidence": best["confidence"],
        "faces": faces,
        "process_ms": process_ms,
        "image_kb": round(len(data) / 1024, 1),
        "size": [frame_bgr.shape[1], frame_bgr.shape[0]],
        "timing": timing,
    }

    started = time.perf_counter()
    jpeg = annotate(frame_bgr, faces)
    timing["annotate_ms"] = ms_since(started)
    timing["server_ms"] = ms_since(request_started)

    # Pi chi biet thoi gian vong cua frame truoc khi da nhan ket qua, nen gui kem frame nay
    prev_timing, prev_id = json_header("X-Prev-Timing"), hub.last_row.get(client)
    if prev_timing and prev_id:
        store.set_client_timing(prev_id, prev_timing)
        event["prev"] = {"id": prev_id, **prev_timing}
    event["id"] = store.add(event)
    hub.last_row[client] = event["id"]
    if jpeg:
        FRAMES_DIR.mkdir(parents=True, exist_ok=True)
        (FRAMES_DIR / f"{event['id']}.jpg").write_bytes(jpeg)
    hub.publish(jpeg, event)  # Sau khi du timing, de web nhan ban day du

    return jsonify({k: event[k] for k in ("id", "status", "name", "confidence", "faces", "process_ms", "timing")})


def lan_addresses():
    """IPv4 cua laptop de Pi goi toi. Dau tien la IP cua card mang dang ra Internet/LAN
    (card ao cua VMware, VirtualBox, WSL cung co IP 192.168.x/172.x nen khong dung duoc thu tu)."""
    primary = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # UDP connect khong gui goi nao, chi de OS chon card mang
            primary = s.getsockname()[0]
    except OSError:
        pass
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        infos = []
    others = sorted({i[4][0] for i in infos} - {primary} - {"127.0.0.1"})
    return ([primary] if primary else []) + others


LOCAL_ADDRESSES = {"127.0.0.1", "::1", *lan_addresses()}


@app.route("/api/health")
def api_health():
    return jsonify({
        "ok": True,
        "addresses": lan_addresses(),
        "classes": list(class_names),
        "threshold": RECOGNITION_THRESHOLD,
        "client_online": hub.client_online(),
        "last_frame_age_s": round(time.time() - hub.last_frame_at, 1) if hub.last_frame_at else None,
        "fps": hub.fps() if hub.client_online() else 0.0,
    })


@app.route("/api/history")
def api_history():
    limit = min(max(request.args.get("limit", default=50, type=int), 1), 500)
    offset = max(request.args.get("offset", default=0, type=int), 0)
    return jsonify(store.history(limit, offset, request.args.get("status") or None,
                                 request.args.get("name") or None))


@app.route("/api/stats")
def api_stats():
    limit = min(max(request.args.get("limit", default=300, type=int), 1), 5000)
    return jsonify(store.stats(limit))


@app.route("/api/export.csv")
def api_export():
    return Response(store.export_csv(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=lab5-recognitions.csv"})


@app.route("/api/model")
def api_model():
    """Thong tin model va ket qua danh gia do src/plot_eval.py, src/plot_training.py ghi ra."""
    metrics = {}
    for name in ("eval_metrics.json", "training_metrics.json"):
        path = REPORTS_DIR / name
        if path.exists():
            metrics[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    charts = sorted(p.name for p in REPORTS_DIR.glob("*.png")) if REPORTS_DIR.exists() else []
    return jsonify({
        "classes": list(class_names),
        "threshold": RECOGNITION_THRESHOLD,
        "classifier": CLASSIFIER_PATH.name,
        "facenet": FACENET_MODEL_PATH.name,
        "mtcnn": {"min_face": MIN_FACE_SIZE, "thresholds": MTCNN_THRESHOLDS, "scale_factor": MTCNN_SCALE_FACTOR},
        "input_size": INPUT_IMAGE_SIZE,
        "margin": FACE_MARGIN,
        "charts": charts,
        **metrics,
    })


@app.route("/api/frames/<int:row_id>.jpg")
def frame_image(row_id):
    return send_from_directory(FRAMES_DIR, f"{row_id}.jpg", max_age=86400)


@app.route("/reports/<path:filename>")
def reports(filename):
    return send_from_directory(REPORTS_DIR, filename)


@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def web(path):
    """Phuc vu app React; duong dan la (vd /history) tra ve index.html de React Router xu ly."""
    if path.startswith("api/"):
        abort(404)
    if not (WEB_DIR / "index.html").exists():
        return ("Chua build web: cd web && npm install && npm run build", 503)
    if path and (WEB_DIR / path).is_file():
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/api/events")
def api_events():
    def stream():
        q = hub.subscribe()
        try:
            yield "retry: 2000\n\n"
            while True:
                try:
                    event = q.get(timeout=15)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            hub.unsubscribe(q)

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.route("/stream.mjpg")
def stream_mjpg():
    def frames():
        # Trinh duyet chi ve 1 phan khi thay boundary cua phan ke tiep, nen gui boundary
        # ngay sau moi anh; neu khong video luon tre 1 frame
        yield b"--frame\r\n"
        last_seq = -1
        while True:
            seq, jpeg = hub.wait_frame(last_seq, timeout=10)
            if jpeg is None or seq == last_seq:
                continue
            last_seq = seq
            yield (b"Content-Type: image/jpeg\r\nContent-Length: " + str(len(jpeg)).encode()
                   + b"\r\n\r\n" + jpeg + b"\r\n--frame\r\n")

    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame",
                    headers={"Cache-Control": "no-store"})


@app.route("/recog", methods=["POST"])
def upload_img_file():
    """API cu: form `image` la anh ma hoa Base64, tra ve ten cua khuon mat lon nhat."""
    encoded_image = request.form.get("image")
    if not encoded_image:
        return "Thieu truong image", 400

    try:
        decoded_image = base64.b64decode(encoded_image, validate=True)
    except (binascii.Error, ValueError):
        return "Du lieu Base64 khong hop le", 400

    frame_bgr = decode_jpeg(decoded_image)
    if frame_bgr is None:
        return "Khong doc duoc anh", 400

    faces = recognize(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    for face in faces:
        print(f"Name: {face['name']}, Probability: {face['confidence']:.3f}")
    return faces[0]["name"] if faces else NOT_DETECTED


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False, threaded=True)
