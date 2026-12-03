"""Wire-protocol parsing and framing for the patched STM32/BC20 terminal."""
from __future__ import annotations

from dataclasses import dataclass
import hmac
import math
import re
from urllib.parse import parse_qsl

END_MARKER = b"&end=1"
MAX_FRAME_BYTES = 512
_REQUIRED_FIELDS = {"latitude", "longitude", "TEMP", "HUMI", "ID", "number", "key"}
_DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
_PACKET_RE = re.compile(r"^\d{1,10}$")


class ProtocolError(ValueError):
    """Raised when a terminal frame is malformed or fails validation."""


@dataclass(frozen=True)
class TelemetryFrame:
    device_id: str
    packet_id: int
    temperature: float
    humidity: float
    latitude: float | None
    longitude: float | None


def _finite_number(value: str, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ProtocolError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ProtocolError(f"{field} must be finite")
    return number


def parse_frame(raw: bytes, expected_key: str) -> TelemetryFrame:
    """Parse a single frame body (without &end=1) or a complete delimited frame."""
    if not isinstance(raw, bytes):
        raise ProtocolError("frame must be bytes")
    if raw.endswith(END_MARKER):
        raw = raw[: -len(END_MARKER)]
    if not raw or len(raw) > MAX_FRAME_BYTES:
        raise ProtocolError("empty or oversized frame")
    try:
        text = raw.decode("ascii")
        pairs = parse_qsl(
            text,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=len(_REQUIRED_FIELDS),
            encoding="ascii",
            errors="strict",
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProtocolError("frame must be valid ASCII key-value data") from exc

    values: dict[str, str] = {}
    for key, value in pairs:
        if key in values:
            raise ProtocolError(f"duplicate field: {key}")
        values[key] = value
    if set(values) != _REQUIRED_FIELDS:
        missing = sorted(_REQUIRED_FIELDS - set(values))
        extra = sorted(set(values) - _REQUIRED_FIELDS)
        raise ProtocolError(f"field mismatch; missing={missing}, extra={extra}")

    if not hmac.compare_digest(values["key"].encode("ascii"), expected_key.encode("ascii")):
        raise ProtocolError("invalid device key")

    device_id = values["number"]
    if not _DEVICE_RE.fullmatch(device_id):
        raise ProtocolError("invalid device number")
    if not _PACKET_RE.fullmatch(values["ID"]):
        raise ProtocolError("invalid packet ID")
    packet_id = int(values["ID"])
    if packet_id > 0xFFFFFFFF:
        raise ProtocolError("packet ID out of uint32 range")

    temperature = _finite_number(values["TEMP"], "TEMP")
    humidity = _finite_number(values["HUMI"], "HUMI")
    # The supplied DHT11 driver documents 0..50 C and 20..90 %RH.
    if not 0 <= temperature <= 50:
        raise ProtocolError("TEMP outside DHT11 documented range 0..50 C")
    if not 20 <= humidity <= 90:
        raise ProtocolError("HUMI outside DHT11 documented range 20..90 %RH")

    lat_text, lon_text = values["latitude"], values["longitude"]
    if bool(lat_text) != bool(lon_text):
        raise ProtocolError("latitude and longitude must both be present or both be empty")
    if lat_text:
        latitude = _finite_number(lat_text, "latitude")
        longitude = _finite_number(lon_text, "longitude")
        if not -90 <= latitude <= 90:
            raise ProtocolError("latitude outside [-90, 90]")
        if not -180 <= longitude <= 180:
            raise ProtocolError("longitude outside [-180, 180]")
    else:
        latitude = longitude = None

    return TelemetryFrame(
        device_id=device_id,
        packet_id=packet_id,
        temperature=temperature,
        humidity=humidity,
        latitude=latitude,
        longitude=longitude,
    )


class FrameDecoder:
    """Incremental TCP stream decoder; handles fragmented and coalesced frames."""

    def __init__(self, max_frame_bytes: int = MAX_FRAME_BYTES) -> None:
        self.max_frame_bytes = max_frame_bytes
        self._buffer = bytearray()

    def feed(self, chunk: bytes) -> list[bytes]:
        if not isinstance(chunk, bytes):
            raise TypeError("TCP chunk must be bytes")
        self._buffer.extend(chunk)
        frames: list[bytes] = []
        while True:
            marker_index = self._buffer.find(END_MARKER)
            if marker_index < 0:
                if len(self._buffer) > self.max_frame_bytes:
                    self._buffer.clear()
                    raise ProtocolError("frame exceeds maximum size or end marker is missing")
                break
            if marker_index > self.max_frame_bytes:
                self._buffer.clear()
                raise ProtocolError("frame exceeds maximum size")
            frame = bytes(self._buffer[:marker_index])
            del self._buffer[: marker_index + len(END_MARKER)]
            if not frame:
                raise ProtocolError("empty frame")
            frames.append(frame)
        return frames


def build_frame(
    *,
    device_id: str,
    packet_id: int,
    temperature: float,
    humidity: float,
    latitude: float | None,
    longitude: float | None,
    key: str,
) -> bytes:
    """Build a frame matching the patched firmware's ASCII key-value format."""
    if not _DEVICE_RE.fullmatch(device_id) or not _DEVICE_RE.fullmatch(key):
        raise ProtocolError("device_id/key must use 1..48 ASCII letters, digits, '_' or '-'")
    if not 0 <= packet_id <= 0xFFFFFFFF:
        raise ProtocolError("packet_id out of uint32 range")
    if not 0 <= float(temperature) <= 50 or not 20 <= float(humidity) <= 90:
        raise ProtocolError("sensor values outside DHT11 documented range")
    if (latitude is None) != (longitude is None):
        raise ProtocolError("latitude and longitude must both be present or both be None")
    if latitude is not None:
        if not -90 <= float(latitude) <= 90 or not -180 <= float(longitude) <= 180:
            raise ProtocolError("invalid GPS coordinates")
        lat_text = f"{float(latitude):.6f}"
        lon_text = f"{float(longitude):.6f}"
    else:
        lat_text = lon_text = ""
    payload = (
        f"latitude={lat_text}&longitude={lon_text}"
        f"&TEMP={temperature:g}&HUMI={humidity:g}&ID={packet_id}"
        f"&number={device_id}&key={key}&end=1"
    )
    encoded = payload.encode("ascii")
    if len(encoded) > MAX_FRAME_BYTES:
        raise ProtocolError("generated frame too large")
    return encoded
