"""Scriptable BC20 AT-command emulator for host-side firmware protocol testing.

The default mode is a line-oriented REPL. Optional pyserial support allows a PC
USB-UART adapter/virtual COM port to stand in for a BC20 module when a board is
available. It does not emulate RF, SIM/APN registration, or GNSS hardware physics.
"""
from __future__ import annotations

import argparse
import re
import sys


RMC_BODY = "GNRMC,123519.00,A,4807.038,N,01131.000,E,0.0,0.0,010100,,,A"


def with_nmea_checksum(body: str) -> str:
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return f"${body}*{checksum:02X}\r\nOK\r\n"


class BC20ATEmulator:
    def __init__(self, *, scenario: str = "normal", forward_host: str | None = None,
                 forward_port: int | None = None) -> None:
        if scenario not in {"normal", "no-fix", "no-network", "send-error"}:
            raise ValueError("unknown emulator scenario")
        self.scenario = scenario
        self.attached = scenario != "no-network"
        self.gnss_enabled = False
        self.socket_open = False
        self.forward_host = forward_host or "127.0.0.1"
        self.forward_port = forward_port or 1001
        self._forward_override = forward_host is not None or forward_port is not None
        self.commands_seen: list[str] = []
        self.frames_forwarded = 0

    def handle(self, raw_command: str) -> str:
        command = raw_command.strip("\r\n\x00 ")
        if not command:
            return ""
        self.commands_seen.append(command)

        if command == "AT":
            return "\r\nOK\r\n"
        if command == "AT+CIMI":
            return "\r\n001010123456789\r\nOK\r\n"
        if command == "AT+CGATT=1":
            self.attached = self.scenario != "no-network"
            return "\r\nOK\r\n" if self.attached else "\r\nERROR\r\n"
        if command == "AT+CGATT?":
            return "\r\n+CGATT: 1\r\nOK\r\n" if self.attached else "\r\n+CGATT: 0\r\nOK\r\n"
        if command == "AT+CEREG?":
            return "\r\n+CEREG: 0,1\r\nOK\r\n" if self.attached else "\r\n+CEREG: 0,0\r\nOK\r\n"
        if command == "AT+CSQ":
            return "\r\n+CSQ: 20,99\r\nOK\r\n"
        if command == "AT+QGNSSC=1":
            self.gnss_enabled = True
            return "\r\nOK\r\n"
        if command == "AT+QGNSSC?":
            return "\r\n+QGNSSC: 1\r\nOK\r\n" if self.gnss_enabled else "\r\n+QGNSSC: 0\r\nOK\r\n"
        if command in {"AT+QGNSSAGPS=1", "AT+QGNSSDB=1", "AT+QICLOSE=0"}:
            if command == "AT+QICLOSE=0":
                self.socket_open = False
            return "\r\nOK\r\n"
        if command == 'AT+QGNSSRD="NMEA/RMC"':
            if self.scenario == "no-fix":
                body = "GNRMC,123519.00,V,,,,,,,010100,,,N"
                return with_nmea_checksum(body)
            return with_nmea_checksum(RMC_BODY)
        if command.startswith("AT+QIOPEN="):
            match = re.search(r'AT\+QIOPEN=\d+,\d+,"TCP","([^\"]+)",(\d+),', command)
            if not match:
                return "\r\nERROR\r\n"
            if not self._forward_override:
                self.forward_host = match.group(1)
                self.forward_port = int(match.group(2))
            if not self.attached:
                return "\r\nOK\r\n+QIOPEN: 0,1\r\n"
            self.socket_open = True
            return "\r\nOK\r\n+QIOPEN: 0,0\r\n"
        if command.startswith("AT+QISEND="):
            if self.scenario == "send-error" or not self.socket_open:
                return "\r\nERROR\r\n"
            match = re.match(r"AT\+QISEND=(\d+),(\d+),(.*)$", command)
            if not match:
                return "\r\nERROR\r\n"
            expected_length = int(match.group(2))
            payload = match.group(3)
            encoded = payload.encode("ascii", errors="strict")
            if len(encoded) != expected_length or not payload.endswith("&end=1"):
                return "\r\nERROR\r\n"
            try:
                import socket
                with socket.create_connection((self.forward_host, self.forward_port), timeout=3) as conn:
                    conn.sendall(encoded)
            except OSError:
                return "\r\nSEND FAIL\r\n"
            self.frames_forwarded += 1
            return "\r\nSEND OK\r\nOK\r\n"
        return "\r\nERROR\r\n"


def run_serial(port: str, baudrate: int, emulator: BC20ATEmulator) -> None:
    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise SystemExit("Serial mode requires optional dependency: pip install pyserial") from exc
    with serial.Serial(port, baudrate=baudrate, timeout=0.2, write_timeout=2) as ser:
        print(f"BC20 AT emulator listening on {port} at {baudrate} baud", flush=True)
        pending = bytearray()
        while True:
            chunk = ser.read(256)
            if not chunk:
                continue
            pending.extend(chunk)
            while b"\n" in pending:
                line, _, rest = pending.partition(b"\n")
                pending = bytearray(rest)
                response = emulator.handle(line.decode("ascii", errors="replace") + "\n")
                if response:
                    ser.write(response.encode("ascii"))
                    ser.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="BC20 AT emulator (host-side only)")
    parser.add_argument("--scenario", choices=["normal", "no-fix", "no-network", "send-error"], default="normal")
    parser.add_argument("--serial", help="optional serial port, e.g. COM5 or /dev/ttyUSB0")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--forward-host", help="override TCP destination from QIOPEN (useful for local UART tests)")
    parser.add_argument("--forward-port", type=int, help="override TCP port from QIOPEN")
    args = parser.parse_args()
    emulator = BC20ATEmulator(scenario=args.scenario, forward_host=args.forward_host,
                              forward_port=args.forward_port)
    if args.serial:
        run_serial(args.serial, args.baudrate, emulator)
        return
    print("BC20 AT emulator REPL; type AT commands, Ctrl+C to exit.")
    print("Example: AT, AT+CGATT?, AT+QGNSSC?, AT+QGNSSRD=\"NMEA/RMC\"")
    try:
        while True:
            command = input("BC20> ")
            print(emulator.handle(command), end="", flush=True)
    except (KeyboardInterrupt, EOFError):
        print("\nBC20 emulator stopped")


if __name__ == "__main__":
    main()
