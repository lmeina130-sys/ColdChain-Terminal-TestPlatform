"""SQLite-backed telemetry service and alarm business rules."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Callable, Iterator

from .protocol import TelemetryFrame, parse_frame


def now_ms() -> int:
    return int(time.time() * 1000)


class ColdChainService:
    def __init__(
        self,
        db_path: str | Path,
        *,
        device_key: str = "demo-device-key",
        username: str = "admin",
        password: str = "coldchain123",
        offline_after_ms: int = 30_000,
        clock: Callable[[], int] = now_ms,
    ) -> None:
        self.db_path = str(db_path)
        self.device_key = device_key
        self.username = username
        self.password = password
        self.offline_after_ms = offline_after_ms
        self.clock = clock
        self._lock = threading.RLock()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def db(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.db() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    first_seen INTEGER NOT NULL,
                    last_seen INTEGER NOT NULL,
                    temperature REAL,
                    humidity REAL,
                    latitude REAL,
                    longitude REAL,
                    packet_id INTEGER,
                    temp_min REAL NOT NULL DEFAULT 2,
                    temp_max REAL NOT NULL DEFAULT 8,
                    hum_min REAL NOT NULL DEFAULT 40,
                    hum_max REAL NOT NULL DEFAULT 80
                );
                CREATE TABLE IF NOT EXISTS readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL REFERENCES devices(id),
                    packet_id INTEGER NOT NULL,
                    received_at INTEGER NOT NULL,
                    temperature REAL NOT NULL,
                    humidity REAL NOT NULL,
                    latitude REAL,
                    longitude REAL,
                    raw_frame TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_readings_device_time
                    ON readings(device_id, received_at DESC);
                CREATE TABLE IF NOT EXISTS alarms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL REFERENCES devices(id),
                    kind TEXT NOT NULL,
                    opened_at INTEGER NOT NULL,
                    closed_at INTEGER,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    detail TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_alarm
                    ON alarms(device_id, kind) WHERE closed_at IS NULL;
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    expires_at INTEGER NOT NULL
                );
                """
            )

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def login(self, username: str, password: str) -> str | None:
        if username != self.username or not secrets.compare_digest(password, self.password):
            return None
        token = secrets.token_urlsafe(32)
        with self._lock, self.db() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (self.clock(),))
            conn.execute(
                "INSERT INTO sessions(token_hash, expires_at) VALUES(?, ?)",
                (self._token_hash(token), self.clock() + 24 * 60 * 60 * 1000),
            )
        return token

    def authenticate(self, token: str | None) -> bool:
        if not token:
            return False
        with self.db() as conn:
            row = conn.execute(
                "SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?",
                (self._token_hash(token), self.clock()),
            ).fetchone()
        return row is not None

    def logout(self, token: str) -> None:
        with self._lock, self.db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (self._token_hash(token),))

    def _set_alarm(self, conn: sqlite3.Connection, device_id: str, kind: str,
                   abnormal: bool, detail: str, timestamp: int) -> None:
        active = conn.execute(
            "SELECT id FROM alarms WHERE device_id=? AND kind=? AND closed_at IS NULL",
            (device_id, kind),
        ).fetchone()
        if abnormal and active is None:
            conn.execute(
                "INSERT INTO alarms(device_id,kind,opened_at,detail) VALUES(?,?,?,?)",
                (device_id, kind, timestamp, detail),
            )
        elif abnormal and active is not None:
            conn.execute("UPDATE alarms SET detail=? WHERE id=?", (detail, active["id"]))
        elif not abnormal and active is not None:
            conn.execute("UPDATE alarms SET closed_at=? WHERE id=?", (timestamp, active["id"]))

    def _evaluate_sensor_alarms(self, conn: sqlite3.Connection, device: sqlite3.Row, timestamp: int) -> None:
        temperature = device["temperature"]
        humidity = device["humidity"]
        if temperature is None or humidity is None:
            return
        temp_bad = not device["temp_min"] <= temperature <= device["temp_max"]
        hum_bad = not device["hum_min"] <= humidity <= device["hum_max"]
        self._set_alarm(conn, device["id"], "temperature", temp_bad,
                        f"{temperature:g} C; range {device['temp_min']:g}..{device['temp_max']:g} C", timestamp)
        self._set_alarm(conn, device["id"], "humidity", hum_bad,
                        f"{humidity:g} %RH; range {device['hum_min']:g}..{device['hum_max']:g} %RH", timestamp)

    def ingest_frame(self, raw_frame: bytes) -> dict:
        frame: TelemetryFrame = parse_frame(raw_frame, self.device_key)
        timestamp = self.clock()
        raw_text = raw_frame.decode("ascii")
        # Never persist the device authentication secret in history responses.
        raw_text = "&".join("key=***" if part.startswith("key=") else part
                            for part in raw_text.split("&"))
        with self._lock, self.db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO devices(id,first_seen,last_seen) VALUES(?,?,?)",
                (frame.device_id, timestamp, timestamp),
            )
            # The original firmware packet counter restarts at zero after reboot.
            # Therefore packet_id is stored for diagnostics, not used as a unique key.
            conn.execute(
                "INSERT INTO readings(device_id,packet_id,received_at,temperature,humidity,latitude,longitude,raw_frame) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (frame.device_id, frame.packet_id, timestamp, frame.temperature,
                 frame.humidity, frame.latitude, frame.longitude, raw_text),
            )
            conn.execute(
                "UPDATE devices SET last_seen=?,temperature=?,humidity=?,latitude=?,longitude=?,packet_id=? WHERE id=?",
                (timestamp, frame.temperature, frame.humidity, frame.latitude,
                 frame.longitude, frame.packet_id, frame.device_id),
            )
            device = conn.execute("SELECT * FROM devices WHERE id=?", (frame.device_id,)).fetchone()
            self._evaluate_sensor_alarms(conn, device, timestamp)
        return {"accepted": True, "device_id": frame.device_id, "packet_id": frame.packet_id}

    def _refresh_offline(self, conn: sqlite3.Connection) -> None:
        timestamp = self.clock()
        for device in conn.execute("SELECT * FROM devices").fetchall():
            is_offline = timestamp - device["last_seen"] > self.offline_after_ms
            self._set_alarm(conn, device["id"], "offline", is_offline,
                            f"no telemetry for more than {self.offline_after_ms} ms", timestamp)

    @staticmethod
    def _device_dict(row: sqlite3.Row, timestamp: int, offline_after_ms: int) -> dict:
        item = dict(row)
        item["online"] = timestamp - item["last_seen"] <= offline_after_ms
        item["stale"] = not item["online"]
        return item

    def list_devices(self) -> list[dict]:
        with self._lock, self.db() as conn:
            self._refresh_offline(conn)
            timestamp = self.clock()
            rows = conn.execute("SELECT * FROM devices ORDER BY id").fetchall()
            return [self._device_dict(row, timestamp, self.offline_after_ms) for row in rows]

    def list_alarms(self) -> list[dict]:
        with self._lock, self.db() as conn:
            self._refresh_offline(conn)
            rows = conn.execute("SELECT * FROM alarms ORDER BY id DESC LIMIT 500").fetchall()
            return [dict(row) for row in rows]

    def dashboard(self) -> dict:
        return {"devices": self.list_devices(), "alarms": self.list_alarms(), "server_time": self.clock()}

    def history(self, device_id: str, limit: int = 100) -> list[dict] | None:
        limit = max(1, min(int(limit), 500))
        with self.db() as conn:
            exists = conn.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone()
            if exists is None:
                return None
            rows = conn.execute(
                "SELECT * FROM readings WHERE device_id=? ORDER BY received_at DESC,id DESC LIMIT ?",
                (device_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def update_threshold(self, device_id: str, values: dict) -> bool:
        keys = ("temp_min", "temp_max", "hum_min", "hum_max")
        try:
            raw_values = [values[k] for k in keys]
        except KeyError as exc:
            raise ValueError("all four threshold values are required and numeric") from exc
        if any(type(value) not in (int, float) for value in raw_values):
            raise ValueError("threshold values must be JSON numbers")
        nums = [float(value) for value in raw_values]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError("thresholds must be finite")
        tmin, tmax, hmin, hmax = nums
        if not (0 <= tmin < tmax <= 50 and 20 <= hmin < hmax <= 90):
            raise ValueError("thresholds outside DHT11 range or min >= max")
        with self._lock, self.db() as conn:
            exists = conn.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone()
            if exists is None:
                return False
            conn.execute(
                "UPDATE devices SET temp_min=?,temp_max=?,hum_min=?,hum_max=? WHERE id=?",
                (tmin, tmax, hmin, hmax, device_id),
            )
            device = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
            self._evaluate_sensor_alarms(conn, device, self.clock())
        return True

    def acknowledge_alarm(self, alarm_id: int) -> bool:
        with self._lock, self.db() as conn:
            cursor = conn.execute("UPDATE alarms SET acknowledged=1 WHERE id=?", (alarm_id,))
            return cursor.rowcount > 0
