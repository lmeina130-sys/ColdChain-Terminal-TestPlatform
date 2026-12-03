from __future__ import annotations

import socket
from concurrent.futures import ThreadPoolExecutor

import pytest

from coldchain_testkit.protocol import build_frame
from tests.conftest import wait_for_readings

KEY = "test-device-key"


def frame(device="CC_001", packet=0, temperature=4, humidity=65, lat=34.341568, lon=108.939770, key=KEY):
    return build_frame(
        device_id=device,
        packet_id=packet,
        temperature=temperature,
        humidity=humidity,
        latitude=lat,
        longitude=lon,
        key=key,
    )


def send_chunks(address, *chunks):
    with socket.create_connection(address, timeout=2) as sock:
        for chunk in chunks:
            sock.sendall(chunk)


@pytest.mark.integration
def test_tcp_accepts_fragmented_frame(running_system):
    packet = frame()
    send_chunks(running_system["tcp_address"], packet[:13], packet[13:48], packet[48:])
    wait_for_readings(running_system["db_path"], 1)
    devices = running_system["service"].list_devices()
    assert len(devices) == 1
    assert devices[0]["id"] == "CC_001"
    assert devices[0]["temperature"] == 4


@pytest.mark.integration
def test_tcp_accepts_multiple_frames_in_one_write(running_system):
    send_chunks(running_system["tcp_address"], frame(packet=1) + frame(packet=2, temperature=5))
    wait_for_readings(running_system["db_path"], 2)
    history = running_system["service"].history("CC_001", 10)
    assert len(history) == 2
    assert {row["packet_id"] for row in history} == {1, 2}


@pytest.mark.integration
def test_tcp_rejects_bad_key_and_invalid_sensor_values(running_system):
    send_chunks(running_system["tcp_address"], frame(key="wrong"))
    # Construct a syntactically valid frame with an out-of-range sensor value.
    bad_sensor = b"latitude=34&longitude=108&TEMP=51&HUMI=65&ID=1&number=CC_002&key=test-device-key&end=1"
    send_chunks(running_system["tcp_address"], bad_sensor)
    assert running_system["service"].list_devices() == []


@pytest.mark.integration
def test_tcp_accepts_no_gps_but_keeps_sensor_data(running_system):
    send_chunks(running_system["tcp_address"], frame(lat=None, lon=None))
    wait_for_readings(running_system["db_path"], 1)
    device = running_system["service"].list_devices()[0]
    assert device["temperature"] == 4
    assert device["latitude"] is None
    assert device["longitude"] is None


@pytest.mark.integration
def test_packet_counter_reuse_after_reboot_is_not_silently_deduplicated(running_system):
    send_chunks(running_system["tcp_address"], frame(packet=0, temperature=4))
    send_chunks(running_system["tcp_address"], frame(packet=0, temperature=5))
    wait_for_readings(running_system["db_path"], 2)
    assert len(running_system["service"].history("CC_001", 10)) == 2


@pytest.mark.integration
def test_multiple_devices_are_isolated(running_system):
    send_chunks(running_system["tcp_address"], frame(device="CC_001", packet=1))
    send_chunks(running_system["tcp_address"], frame(device="CC_002", packet=1, temperature=12))
    wait_for_readings(running_system["db_path"], 2)
    devices = running_system["service"].list_devices()
    assert [item["id"] for item in devices] == ["CC_001", "CC_002"]
    assert devices[0]["temperature"] == 4
    assert devices[1]["temperature"] == 12


@pytest.mark.integration
def test_concurrent_device_connections(running_system):
    def send_one(i):
        send_chunks(running_system["tcp_address"], frame(device=f"CC_{i:03d}", packet=i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(send_one, range(1, 9)))
    wait_for_readings(running_system["db_path"], 8)
    assert len(running_system["service"].list_devices()) == 8
