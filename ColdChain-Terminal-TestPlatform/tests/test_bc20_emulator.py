import pytest

from coldchain_testkit.bc20_emulator import BC20ATEmulator
from coldchain_testkit.protocol import build_frame
from tests.conftest import wait_for_readings


@pytest.mark.unit
def test_basic_at_command_transcript():
    emulator = BC20ATEmulator()
    assert "OK" in emulator.handle("AT\r\n")
    assert "+CGATT: 1" in emulator.handle("AT+CGATT?\r\n")
    assert "+CEREG: 0,1" in emulator.handle("AT+CEREG?\r\n")
    assert "+QGNSSC: 1" not in emulator.handle("AT+QGNSSC?\r\n")


@pytest.mark.unit
def test_no_network_scenario():
    emulator = BC20ATEmulator(scenario="no-network")
    assert "+CGATT: 0" in emulator.handle("AT+CGATT?\r\n")
    assert "+QIOPEN: 0,1" in emulator.handle('AT+QIOPEN=1,0,"TCP","127.0.0.1",1001,0,1\r\n')


@pytest.mark.unit
def test_no_fix_scenario_returns_void_rmc():
    emulator = BC20ATEmulator(scenario="no-fix")
    response = emulator.handle('AT+QGNSSRD="NMEA/RMC"\r\n')
    assert "$GNRMC" in response
    assert ",V," in response
    assert "*" in response


@pytest.mark.integration
def test_qisend_command_forwards_frame_to_tcp_service(running_system):
    host, port = running_system["tcp_address"]
    emulator = BC20ATEmulator(forward_host=host, forward_port=port)
    opened = emulator.handle(f'AT+QIOPEN=1,0,"TCP","192.0.2.10",1001,0,1\r\n')
    assert "+QIOPEN: 0,0" in opened
    frame = build_frame(
        device_id="CC_AT_001",
        packet_id=3,
        temperature=4,
        humidity=65,
        latitude=34.341568,
        longitude=108.939770,
        key="test-device-key",
    )
    payload = frame.removesuffix(b"&end=1").decode("ascii")
    response = emulator.handle(f"AT+QISEND=0,{len(payload + '&end=1')},{payload}&end=1\r\n")
    assert "SEND OK" in response
    wait_for_readings(running_system["db_path"], 1)
    devices = running_system["service"].list_devices()
    assert len(devices) == 1
    assert devices[0]["id"] == "CC_AT_001"

@pytest.mark.unit
def test_qisend_rejects_length_mismatch_and_send_error():
    emulator = BC20ATEmulator()
    emulator.handle('AT+QIOPEN=1,0,"TCP","127.0.0.1",1001,0,1\r\n')
    assert "ERROR" in emulator.handle("AT+QISEND=0,999,short&end=1\r\n")

    failing = BC20ATEmulator(scenario="send-error")
    failing.handle('AT+QIOPEN=1,0,"TCP","127.0.0.1",1001,0,1\r\n')
    payload = "latitude=&longitude=&TEMP=4&HUMI=65&ID=1&number=CC_001&key=demo-key&end=1"
    assert "ERROR" in failing.handle(f"AT+QISEND=0,{len(payload)},{payload}\r\n")
