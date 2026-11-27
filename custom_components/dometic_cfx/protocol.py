"""Wire protocol of the old Dometic CFX (WiFi, TCP port 6378).

Reverse engineered from a capture of the CFX app:
  request  (15 bytes): 33 <cmd> 0c <payload ...> <checksum>
  response (20 bytes): cc 00 11 <payload ...> <checksum>
The checksum is the sum of all preceding bytes modulo 256.
Temperatures are sent as (value + 50) in the unit the box is set to.
"""

from __future__ import annotations

from dataclasses import dataclass

REQ_HEADER = 0x33
RESP_HEADER = 0xCC
REQ_LEN = 15
RESP_LEN = 20

CMD_STATUS = 0x00
CMD_SET_TEMP = 0x01
CMD_SET_BATTERY = 0x03
CMD_SET_POWER = 0x05

BATTERY_LEVELS = ("Low", "Medium", "High")

TEMP_OFFSET = 50


class ProtocolError(ValueError):
    """Raised when a frame from the cooler is malformed."""


@dataclass(frozen=True)
class CfxState:
    """Decoded status frame."""

    target_c: float
    current_c: float
    fahrenheit: bool
    compressor_on: bool
    power_on: bool
    battery_protection: int
    raw: bytes


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def _frame(cmd: int) -> bytearray:
    frame = bytearray(REQ_LEN)
    frame[0] = REQ_HEADER
    frame[1] = cmd
    frame[2] = 0x0C
    return frame


def _finish(frame: bytearray) -> bytes:
    frame[-1] = checksum(frame[:-1])
    return bytes(frame)


def build_status_request() -> bytes:
    return _finish(_frame(CMD_STATUS))


def build_set_temp_request(temp_c: float, fahrenheit: bool) -> bytes:
    """Build a set-temperature frame; converts to the unit the box uses."""
    value = temp_c * 9 / 5 + 32 if fahrenheit else temp_c
    raw = round(value) + TEMP_OFFSET
    if not 0 <= raw <= 0xFF:
        raise ProtocolError(f"temperature out of range: {temp_c}")
    frame = _frame(CMD_SET_TEMP)
    frame[3] = raw
    return _finish(frame)


def build_set_battery_request(level: int) -> bytes:
    """Battery protection: 0 = low, 1 = medium, 2 = high."""
    if level not in range(len(BATTERY_LEVELS)):
        raise ProtocolError(f"invalid battery protection level: {level}")
    frame = _frame(CMD_SET_BATTERY)
    frame[5] = level
    return _finish(frame)


def build_set_power_request(on: bool) -> bytes:
    frame = _frame(CMD_SET_POWER)
    frame[7] = 1 if on else 0
    return _finish(frame)


def _to_celsius(raw: int, fahrenheit: bool) -> float:
    value = raw - TEMP_OFFSET
    if fahrenheit:
        return round((value - 32) * 5 / 9, 1)
    return float(value)


def parse_response(data: bytes) -> CfxState:
    if len(data) != RESP_LEN:
        raise ProtocolError(f"unexpected length {len(data)}")
    if data[0] != RESP_HEADER:
        raise ProtocolError(f"unexpected header {data[0]:#04x}")
    if checksum(data[:-1]) != data[-1]:
        raise ProtocolError("checksum mismatch")
    fahrenheit = data[6] == 1
    return CfxState(
        target_c=_to_celsius(data[3], fahrenheit),
        current_c=_to_celsius(data[11], fahrenheit),
        fahrenheit=fahrenheit,
        compressor_on=bool(data[13] & 0x02),
        power_on=data[7] == 1,
        battery_protection=data[5],
        raw=bytes(data),
    )
