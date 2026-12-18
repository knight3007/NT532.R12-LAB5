"""Luu ket qua nhan dien vao SQLite (data/lab5.db) va tinh thong ke thoi gian.

Moi lan nhan dien la 1 dong trong bang `recognitions`: ket qua, thoi gian tung buoc tren server,
va thoi gian phia Pi (capture, encode, rtt, ...). Phan phia Pi duoc dien sau, khi Pi gui frame ke tiep
kem header X-Prev-Timing.
"""
import csv
import io
import json
import sqlite3
import statistics
import threading
import time
from pathlib import Path

SERVER_STAGES = ("read_ms", "decode_ms", "queue_ms", "detect_ms", "embed_ms", "classify_ms",
                 "annotate_ms", "server_ms")
CLIENT_STAGES = ("capture_ms", "encode_ms", "rtt_ms", "network_ms", "display_ms", "total_ms")
COLUMNS = ("id", "time", "client", "room_id", "status", "name", "confidence", "n_faces", "faces", "width", "height",
           "image_kb", *SERVER_STAGES, *CLIENT_STAGES)

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS recognitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    time REAL NOT NULL,
    client TEXT,
    room_id TEXT,
    status TEXT NOT NULL,
    name TEXT NOT NULL,
    confidence REAL,
    n_faces INTEGER,
    faces TEXT,
    width INTEGER,
    height INTEGER,
    image_kb REAL,
    {", ".join(f"{c} REAL" for c in SERVER_STAGES + CLIENT_STAGES)}
);
CREATE INDEX IF NOT EXISTS idx_recog_time ON recognitions(time);
"""


def stage_stats(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    p95 = values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]
    return {"n": len(values), "mean": round(statistics.mean(values), 2),
            "median": round(statistics.median(values), 2), "p95": round(p95, 2),
            "min": round(values[0], 2), "max": round(values[-1], 2)}


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        # WAL + synchronous=NORMAL: moi commit khong cho fsync, ghi 1 dong nhanh hon nhieu tren Windows
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        if "room_id" not in {r[1] for r in self.db.execute("PRAGMA table_info(recognitions)")}:
            self.db.execute("ALTER TABLE recognitions ADD COLUMN room_id TEXT")
        self.lock = threading.Lock()  # Flask da luong, sqlite3 dung chung 1 ket noi

    def add(self, event):
        """Luu 1 lan nhan dien, tra ve id."""
        timing = event["timing"]
        row = {
            "time": event["time"], "client": event["client"], "room_id": event.get("room_id"),
            "status": event["status"],
            "name": event["name"], "confidence": event["confidence"], "n_faces": len(event["faces"]),
            "faces": json.dumps(event["faces"]), "width": event["size"][0], "height": event["size"][1],
            "image_kb": event["image_kb"], **{k: timing.get(k) for k in SERVER_STAGES},
        }
        keys = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        with self.lock:
            cur = self.db.execute(f"INSERT INTO recognitions ({keys}) VALUES ({marks})", tuple(row.values()))
            self.db.commit()
            return cur.lastrowid

    def set_client_timing(self, row_id, client, timing):
        """Dien thoi gian phia Pi cho 1 dong da luu. Chi sua dong cua dung client do.

        Tra ve True neu co dong duoc cap nhat.
        """
        values = {k: float(timing[k]) for k in CLIENT_STAGES
                  if isinstance(timing.get(k), (int, float)) and not isinstance(timing.get(k), bool)}
        if not values:
            return False
        sets = ", ".join(f"{k} = ?" for k in values)
        with self.lock:
            cur = self.db.execute(f"UPDATE recognitions SET {sets} WHERE id = ? AND client = ?",
                                  (*values.values(), row_id, client))
            self.db.commit()
            return cur.rowcount > 0

    def set_server_ms(self, row_id, server_ms):
        """Ghi tong thoi gian server sau cung (do sau khi da luu dong va anh)."""
        with self.lock:
            self.db.execute("UPDATE recognitions SET server_ms = ? WHERE id = ?", (server_ms, row_id))
            self.db.commit()

    @staticmethod
    def _filters(status=None, name=None, since=None, room=None):
        where, args = [], []
        if status:
            where.append("status = ?")
            args.append(status)
        if name:
            where.append("name = ?")
            args.append(name)
        if since:
            where.append("time >= ?")
            args.append(since)
        if room:
            where.append("room_id = ?")
            args.append(room)
        return (" WHERE " + " AND ".join(where)) if where else "", args

    @staticmethod
    def _row(r):
        d = dict(r)
        d["faces"] = json.loads(d["faces"] or "[]")
        return d

    def history(self, limit=50, offset=0, status=None, name=None, room=None):
        where, args = self._filters(status, name, room=room)
        with self.lock:
            total = self.db.execute(f"SELECT COUNT(*) FROM recognitions{where}", args).fetchone()[0]
            rows = self.db.execute(
                f"SELECT * FROM recognitions{where} ORDER BY id DESC LIMIT ? OFFSET ?",
                (*args, limit, offset)).fetchall()
        return {"total": total, "rows": [self._row(r) for r in rows]}

    def stats(self, limit=500):
        """Thong ke tren `limit` lan gan nhat: so luong theo trang thai/nguoi va thoi gian tung buoc."""
        with self.lock:
            rows = [dict(r) for r in self.db.execute(
                "SELECT * FROM recognitions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
            total = self.db.execute("SELECT COUNT(*) FROM recognitions").fetchone()[0]
        rows.reverse()

        statuses, names = {}, {}
        for r in rows:
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
            names[r["name"]] = names.get(r["name"], 0) + 1

        stages = {}
        for key in CLIENT_STAGES + SERVER_STAGES:
            s = stage_stats(r[key] for r in rows)
            if s:
                stages[key] = s

        series_keys = ("id", "time", "status", "name", *SERVER_STAGES, *CLIENT_STAGES)
        series = [{k: r[k] for k in series_keys} for r in rows]
        return {"total": total, "window": len(rows), "statuses": statuses, "names": names,
                "stages": stages, "series": series}

    def export_csv(self):
        with self.lock:
            rows = self.db.execute(f"SELECT {', '.join(COLUMNS)} FROM recognitions ORDER BY id").fetchall()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        writer.writerows(tuple(time.strftime("%H:%M:%S %d/%m/%Y", time.localtime(r["time"]))
                              if c == "time" else r[c] for c in COLUMNS) for r in rows)
        return out.getvalue()
