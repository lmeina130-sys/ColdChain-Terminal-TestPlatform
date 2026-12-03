"""Hardware-free simulator that sends the same TCP frames as the patched firmware."""
from __future__ import annotations

import argparse
import os
import random
import socket
import time

from .protocol import build_frame


def _sample(mode: str, sequence: int):
    if mode == "normal":
        temperature, humidity = 4, 65
        latitude, longitude = 34.341568, 108.939770
    elif mode == "alarm":
        temperature, humidity = 13, 88
        latitude, longitude = 34.341568, 108.939770
    elif mode == "no-gps":
        temperature, humidity = 5, 63
        latitude = longitude = None
    elif mode == "cycle":
        abnormal = (sequence // 5) % 2 == 1
        temperature, humidity = (13, 88) if abnormal else (4, 65)
        latitude, longitude = 34.341568, 108.939770
    elif mode == "random":
        temperature = random.randint(0, 50)
        humidity = random.randint(20, 90)
        latitude, longitude = 34.341568, 108.939770
    else:
        raise ValueError(f"unsupported mode: {mode}")
    return temperature, humidity, latitude, longitude


def run(args: argparse.Namespace) -> None:
    if args.interval <= 0:
        raise ValueError("--interval must be positive")
    if args.count < 0:
        raise ValueError("--count cannot be negative")
    sequence = args.start_sequence
    sent = 0
    conn: socket.socket | None = None
    try:
        while args.count == 0 or sent < args.count:
            if conn is None:
                try:
                    conn = socket.create_connection((args.host, args.port), timeout=5)
                    conn.settimeout(5)
                    print(f"connected to {args.host}:{args.port}", flush=True)
                except OSError as exc:
                    print(f"connect failed: {exc}; retry in 3s", flush=True)
                    time.sleep(3)
                    continue

            temperature, humidity, latitude, longitude = _sample(args.mode, sequence)
            frame = build_frame(
                device_id=args.device,
                packet_id=sequence,
                temperature=temperature,
                humidity=humidity,
                latitude=latitude,
                longitude=longitude,
                key=args.key,
            )
            try:
                if args.fragment:
                    split_at = max(1, len(frame) // 3)
                    conn.sendall(frame[:split_at])
                    time.sleep(0.05)
                    conn.sendall(frame[split_at : 2 * split_at])
                    time.sleep(0.05)
                    conn.sendall(frame[2 * split_at :])
                else:
                    conn.sendall(frame)
            except OSError as exc:
                print(f"send failed: {exc}; reconnect in 3s", flush=True)
                conn.close()
                conn = None
                time.sleep(3)
                continue

            sent += 1
            print(
                f"sent device={args.device} packet={sequence} temp={temperature}C "
                f"humidity={humidity}% gps={'yes' if latitude is not None else 'no'}",
                flush=True,
            )
            sequence = (sequence + 1) & 0xFFFFFFFF
            if args.count == 0 or sent < args.count:
                time.sleep(args.interval)
    finally:
        if conn is not None:
            conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate STM32 + BC20 terminal telemetry")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1001)
    parser.add_argument("--device", default="CC_001")
    parser.add_argument("--key", default=os.getenv("COLDCHAIN_DEVICE_KEY", "demo-device-key"))
    parser.add_argument("--mode", choices=["normal", "alarm", "no-gps", "cycle", "random"], default="normal")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--count", type=int, default=0, help="number of frames; 0 means run until Ctrl+C")
    parser.add_argument("--start-sequence", type=int, default=0)
    parser.add_argument("--fragment", action="store_true", help="send one frame in multiple TCP writes")
    args = parser.parse_args()
    try:
        run(args)
    except KeyboardInterrupt:
        print("simulator stopped")


if __name__ == "__main__":
    main()
