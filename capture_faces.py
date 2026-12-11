"""Chup anh khuon mat tu webcam: moi khi goc mat doi du nhieu thi luu 1 frame.

Cai dat: pip install "opencv-python<5"   (OpenCV 5 da bo CascadeClassifier)

Chay tu thu muc goc project:
    Tap train: python capture_faces.py --name DoThaiHau --count 200
    Tap test:  python capture_faces.py --name DoThaiHau --count 20 --out Dataset/test_image
Nhan q de dung som.
"""
import argparse
import os
import time

import cv2
import numpy as np

MIN_FACE = (80, 80)
SIG_SIZE = (32, 32)

FRONTAL = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
PROFILE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")


def parse_args():
    ap = argparse.ArgumentParser(description="Chup anh khuon mat tu webcam")
    ap.add_argument("--name", default="person", help="ten nguoi, cung la ten thu muc con")
    ap.add_argument("--count", type=int, default=200, help="tong so anh can co trong thu muc")
    ap.add_argument("--out", default="Dataset/raw_image", help="thu muc cha (test: Dataset/test_image)")
    ap.add_argument("--cam", type=int, default=0, help="chi so camera")
    ap.add_argument("--diff", type=float, default=18.0, help="nguong khac biet goc mat (thap = chup nhieu hon)")
    ap.add_argument("--gap", type=float, default=0.15, help="so giay toi thieu giua 2 anh")
    return ap.parse_args()


def detect(cascade, gray):
    return cascade.detectMultiScale(gray, 1.2, 5, minSize=MIN_FACE)


def find_face(gray):
    """Tra ve (x, y, w, h) cua mat lon nhat: nhin thang, nghieng trai hoac nghieng phai."""
    width = gray.shape[1]
    faces = list(detect(FRONTAL, gray)) + list(detect(PROFILE, gray))
    # Profile cascade chi bat mot phia, lat anh de bat phia con lai
    for x, y, w, h in detect(PROFILE, cv2.flip(gray, 1)):
        faces.append((width - x - w, y, w, h))
    return max(faces, key=lambda f: f[2] * f[3]) if faces else None


def signature(gray, box):
    """Anh mat thu nho 32x32 da can bang sang: doi goc do thi signature doi theo."""
    x, y, w, h = box
    crop = cv2.resize(gray[y:y + h, x:x + w], SIG_SIZE)
    return cv2.equalizeHist(crop).astype(np.float32)


def main():
    args = parse_args()
    out_dir = os.path.join(args.out, args.name)
    os.makedirs(out_dir, exist_ok=True)

    cap = cv2.VideoCapture(args.cam, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise SystemExit(f"Khong mo duoc camera {args.cam}")

    saved = len(os.listdir(out_dir))  # Chay lai thi chup tiep, khong ghi de
    last_sig, last_time = None, 0.0
    print(f"Luu vao {out_dir}. Xoay dau tu tu: trai, phai, len, xuong, nghieng. Nhan q de dung.")

    try:
        while saved < args.count:
            ok, frame = cap.read()
            if not ok:
                print("Mat ket noi camera")
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            box = find_face(gray)
            view = frame.copy()

            if box is not None:
                sig = signature(gray, box)
                change = 999.0 if last_sig is None else float(np.mean(np.abs(sig - last_sig)))
                if change > args.diff and time.time() - last_time > args.gap:
                    cv2.imwrite(os.path.join(out_dir, f"{args.name}_{saved:04d}.jpg"), frame)
                    saved += 1
                    last_sig, last_time = sig, time.time()

                x, y, w, h = box
                cv2.rectangle(view, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(view, f"change {change:.0f}/{args.diff:.0f}", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

            cv2.putText(view, f"{saved}/{args.count}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
            cv2.imshow("Face capture", view)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    print(f"Xong: {saved} anh trong {out_dir}")


if __name__ == "__main__":
    main()
