from __future__ import annotations

import requests
import pytest

from coldchain_testkit.protocol import build_frame
from tests.conftest import wait_for_readings


@pytest.fixture
def api(running_system):
    session = requests.Session()
    base = running_system["http_url"]
    health = session.get(base + "/health", timeout=2)
    assert health.status_code == 200
    login = session.post(
        base + "/api/login",
        json={"username": "test-user", "password": "test-password"},
        timeout=2,
    )
    assert login.status_code == 200
    session.headers["Authorization"] = "Bearer " + login.json()["token"]
    yield session, base
    session.close()


def send_one(running_system, *, device="CC_001", packet=1, temperature=4, humidity=65):
    import socket
    frame = build_frame(
        device_id=device,
        packet_id=packet,
        temperature=temperature,
        humidity=humidity,
        latitude=34.341568,
        longitude=108.939770,
        key="test-device-key",
    )
    with socket.create_connection(running_system["tcp_address"], timeout=2) as sock:
        sock.sendall(frame)


@pytest.mark.integration
def test_login_and_authentication(running_system):
    base = running_system["http_url"]
    bad = requests.post(base + "/api/login", json={"username": "test-user", "password": "bad"}, timeout=2)
    assert bad.status_code == 401
    unauthorized = requests.get(base + "/api/devices", timeout=2)
    assert unauthorized.status_code == 401


@pytest.mark.integration
def test_devices_dashboard_and_history(api, running_system):
    session, base = api
    send_one(running_system, packet=1)
    send_one(running_system, packet=2, temperature=5)
    wait_for_readings(running_system["db_path"], 2)
    devices = session.get(base + "/api/devices", timeout=2)
    assert devices.status_code == 200
    assert devices.json()[0]["id"] == "CC_001"
    dashboard = session.get(base + "/api/dashboard", timeout=2).json()
    assert len(dashboard["devices"]) == 1
    history = session.get(base + "/api/devices/CC_001/history?limit=10", timeout=2)
    assert history.status_code == 200
    assert len(history.json()) == 2


@pytest.mark.integration
def test_temperature_alarm_ack_and_recovery(api, running_system):
    session, base = api
    send_one(running_system, packet=1, temperature=13)
    wait_for_readings(running_system["db_path"], 1)
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    temp_alarm = next(item for item in alarms if item["kind"] == "temperature")
    ack = session.put(base + f"/api/alarms/{temp_alarm['id']}/ack", json={}, timeout=2)
    assert ack.status_code == 200
    send_one(running_system, packet=2, temperature=5)
    wait_for_readings(running_system["db_path"], 2)
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    temp_alarm = next(item for item in alarms if item["kind"] == "temperature")
    assert temp_alarm["acknowledged"] == 1
    assert temp_alarm["closed_at"] is not None


@pytest.mark.integration
def test_threshold_validation(api, running_system):
    session, base = api
    send_one(running_system)
    wait_for_readings(running_system["db_path"], 1)
    good = session.put(
        base + "/api/devices/CC_001/threshold",
        json={"temp_min": 3, "temp_max": 7, "hum_min": 30, "hum_max": 80},
        timeout=2,
    )
    assert good.status_code == 200
    bad = session.put(
        base + "/api/devices/CC_001/threshold",
        json={"temp_min": 8, "temp_max": 2, "hum_min": 30, "hum_max": 80},
        timeout=2,
    )
    assert bad.status_code == 400


@pytest.mark.integration
def test_offline_alarm_and_recovery(api, running_system):
    session, base = api
    send_one(running_system)
    wait_for_readings(running_system["db_path"], 1)
    running_system["clock"].advance(2_000)
    devices = session.get(base + "/api/devices", timeout=2).json()
    assert devices[0]["online"] is False
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    offline = next(item for item in alarms if item["kind"] == "offline")
    assert offline["closed_at"] is None
    send_one(running_system, packet=2)
    wait_for_readings(running_system["db_path"], 2)
    devices = session.get(base + "/api/devices", timeout=2).json()
    assert devices[0]["online"] is True


@pytest.mark.integration
def test_logout_invalidates_token(api):
    session, base = api
    result = session.post(base + "/api/logout", json={}, timeout=2)
    assert result.status_code == 200
    after = session.get(base + "/api/devices", timeout=2)
    assert after.status_code == 401


@pytest.mark.integration
def test_threshold_rejects_boolean_and_unknown_device(api):
    session, base = api
    boolean_value = session.put(
        base + "/api/devices/CC_999/threshold",
        json={"temp_min": True, "temp_max": 8, "hum_min": 40, "hum_max": 80},
        timeout=2,
    )
    assert boolean_value.status_code == 400
    unknown = session.put(
        base + "/api/devices/CC_999/threshold",
        json={"temp_min": 2, "temp_max": 8, "hum_min": 40, "hum_max": 80},
        timeout=2,
    )
    assert unknown.status_code == 404

@pytest.mark.integration
def test_repeated_abnormal_readings_do_not_create_duplicate_active_alarm(api, running_system):
    session, base = api
    send_one(running_system, packet=1, temperature=13)
    send_one(running_system, packet=2, temperature=14)
    wait_for_readings(running_system["db_path"], 2)
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    active_temperature = [item for item in alarms if item["kind"] == "temperature" and item["closed_at"] is None]
    assert len(active_temperature) == 1


@pytest.mark.integration
def test_humidity_alarm_recovers_when_value_returns_to_range(api, running_system):
    session, base = api
    send_one(running_system, packet=1, humidity=88)
    wait_for_readings(running_system["db_path"], 1)
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    humidity_alarm = next(item for item in alarms if item["kind"] == "humidity")
    assert humidity_alarm["closed_at"] is None
    send_one(running_system, packet=2, humidity=65)
    wait_for_readings(running_system["db_path"], 2)
    alarms = session.get(base + "/api/alarms", timeout=2).json()
    humidity_alarm = next(item for item in alarms if item["kind"] == "humidity")
    assert humidity_alarm["closed_at"] is not None


@pytest.mark.integration
def test_history_redacts_device_authentication_key(api, running_system):
    session, base = api
    send_one(running_system, packet=1)
    wait_for_readings(running_system["db_path"], 1)
    history = session.get(base + "/api/devices/CC_001/history", timeout=2).json()
    assert "test-device-key" not in history[0]["raw_frame"]
    assert "key=***" in history[0]["raw_frame"]
