import pytest

from coldchain_testkit.protocol import (
    END_MARKER,
    FrameDecoder,
    ProtocolError,
    build_frame,
    parse_frame,
)

KEY = "test-device-key"


def valid_frame(**overrides):
    values = {
        "device_id": "CC_001",
        "packet_id": 7,
        "temperature": 4,
        "humidity": 65,
        "latitude": 34.341568,
        "longitude": 108.939770,
        "key": KEY,
    }
    values.update(overrides)
    return build_frame(**values)


@pytest.mark.unit
def test_parse_valid_frame():
    parsed = parse_frame(valid_frame(), KEY)
    assert parsed.device_id == "CC_001"
    assert parsed.packet_id == 7
    assert parsed.temperature == 4
    assert parsed.humidity == 65
    assert parsed.latitude == pytest.approx(34.341568)


@pytest.mark.unit
def test_parse_frame_without_gps():
    parsed = parse_frame(valid_frame(latitude=None, longitude=None), KEY)
    assert parsed.latitude is None
    assert parsed.longitude is None


@pytest.mark.unit
def test_reject_bad_device_key():
    with pytest.raises(ProtocolError, match="device key"):
        parse_frame(valid_frame(key="wrong-key"), KEY)


@pytest.mark.unit
@pytest.mark.parametrize("temperature", [-0.1, 50.1, float("nan"), float("inf")])
def test_reject_temperature_out_of_sensor_range(temperature):
    with pytest.raises(ProtocolError):
        parse_frame(valid_frame(temperature=temperature), KEY)


@pytest.mark.unit
@pytest.mark.parametrize("humidity", [19, 91, float("nan")])
def test_reject_humidity_out_of_sensor_range(humidity):
    with pytest.raises(ProtocolError):
        parse_frame(valid_frame(humidity=humidity), KEY)


@pytest.mark.unit
def test_reject_incomplete_gps_pair():
    raw = b"latitude=34.1&longitude=&TEMP=4&HUMI=65&ID=1&number=CC_001&key=test-device-key"
    with pytest.raises(ProtocolError, match="both be present"):
        parse_frame(raw, KEY)


@pytest.mark.unit
def test_reject_duplicate_fields():
    raw = b"latitude=1&longitude=2&TEMP=4&TEMP=5&HUMI=65&ID=1&number=CC_001&key=test-device-key"
    with pytest.raises(ProtocolError):
        parse_frame(raw, KEY)


@pytest.mark.unit
def test_reject_unknown_or_missing_fields():
    raw = b"latitude=1&longitude=2&TEMP=4&HUMI=65&ID=1&number=CC_001"
    with pytest.raises(ProtocolError):
        parse_frame(raw, KEY)


@pytest.mark.unit
@pytest.mark.parametrize("latitude,longitude", [(91, 0), (-91, 0), (0, 181), (0, -181)])
def test_reject_invalid_coordinates(latitude, longitude):
    with pytest.raises(ProtocolError):
        parse_frame(valid_frame(latitude=latitude, longitude=longitude), KEY)


@pytest.mark.unit
def test_frame_decoder_fragmented_and_coalesced():
    first = valid_frame(packet_id=1)
    second = valid_frame(packet_id=2)
    decoder = FrameDecoder()
    assert decoder.feed(first[:11]) == []
    assert decoder.feed(first[11:] + second) == [first[:-len(END_MARKER)], second[:-len(END_MARKER)]]


@pytest.mark.unit
def test_frame_decoder_rejects_oversized_incomplete_frame():
    decoder = FrameDecoder(max_frame_bytes=32)
    with pytest.raises(ProtocolError, match="maximum size"):
        decoder.feed(b"x" * 33)
