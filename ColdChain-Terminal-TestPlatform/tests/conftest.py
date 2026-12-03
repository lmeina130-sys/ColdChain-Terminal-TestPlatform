from __future__ import annotations

import socket
import threading
import time

import pytest

from coldchain_testkit.http_api import make_http_server
from coldchain_testkit.service import ColdChainService
from coldchain_testkit.tcp_server import make_tcp_server


class FakeClock:
    def __init__(self):
        self.value = int(time.time() * 1000)

    def __call__(self):
        return self.value

    def advance(self, milliseconds: int):
        self.value += milliseconds


@pytest.fixture
def running_system(tmp_path):
    clock = FakeClock()
    service = ColdChainService(
        tmp_path / "test.db",
        device_key="test-device-key",
        username="test-user",
        password="test-password",
        offline_after_ms=1_000,
        clock=clock,
    )
    tcp = make_tcp_server("127.0.0.1", 0, service)
    http = make_http_server("127.0.0.1", 0, service)
    threads = [
        threading.Thread(target=tcp.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True),
        threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True),
    ]
    for thread in threads:
        thread.start()
    yield {
        "service": service,
        "clock": clock,
        "tcp_address": tcp.server_address,
        "http_url": f"http://127.0.0.1:{http.server_address[1]}",
        "db_path": tmp_path / "test.db",
    }
    tcp.shutdown()
    http.shutdown()
    tcp.server_close()
    http.server_close()
    for thread in threads:
        thread.join(timeout=2)


def wait_for_readings(db_path, expected_count, timeout=2.0):
    import sqlite3

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with sqlite3.connect(db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        if count >= expected_count:
            return
        time.sleep(0.01)
    raise AssertionError(f"expected at least {expected_count} readings before timeout")
