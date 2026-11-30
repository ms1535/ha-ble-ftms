"""Parsers for Concept2 PM5 proprietary packets and FTMS Rower Data.

Two data paths can feed this integration:

1. Concept2 PM5 proprietary service (CE060030) — the path Michael's own
   erg-bridge project uses against his PM5, so it is the primary path.
   The three status characteristics are ported from erg-bridge's
   core/parsers.py (same byte offsets, same scaling).
2. Standard FTMS Rower Data (0x2AD1) — a spec-driven fallback for rowers
   (or PM5 firmware) that expose the Fitness Machine Service instead.

Both parsers fill in the same RowerSample fields so the coordinator and
entities never care which path produced the numbers.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class RowerSample:
    """One rowing telemetry sample, from either data path."""

    stroke_rate: float | None = None        # strokes per minute
    stroke_count: int | None = None         # strokes this workout (FTMS)
    average_stroke_rate: float | None = None
    total_distance: float | None = None     # meters
    pace_500m: float | None = None          # seconds per 500 m
    average_pace_500m: float | None = None  # seconds per 500 m
    power: float | None = None              # watts, right now
    average_power: float | None = None      # watts, workout average
    total_energy: int | None = None         # kilocalories
    energy_per_hour: int | None = None      # kcal/hour (FTMS)
    energy_per_minute: int | None = None    # kcal/minute (FTMS)
    heart_rate: int | None = None           # bpm, if the machine reports it
    elapsed_time: float | None = None       # seconds
    # PM5-only extras
    speed_m_s: float | None = None          # boat speed the PM5 computes
    drag_factor: int | None = None
    workout_state: int | None = None
    stroke_state: int | None = None


def format_pace(seconds: float | None) -> str | None:
    """Format seconds-per-500m the way rowers write it: 125.0 -> '2:05.0'."""
    if seconds is None or seconds <= 0:
        return None
    minutes = int(seconds // 60)
    secs = seconds - minutes * 60
    return f"{minutes}:{secs:04.1f}"


# ---------------------------------------------------------------------------
# Concept2 PM5 proprietary characteristics (ported from erg-bridge)
# ---------------------------------------------------------------------------

def _u24_le(data: bytes | bytearray, offset: int) -> int:
    """Read an unsigned 24-bit little-endian integer."""
    return data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16)


def parse_pm5_general_status(data: bytes | bytearray) -> RowerSample | None:
    """Parse PM5 General Status (CE060031, 19 bytes).

    Offsets (from erg-bridge, verified against its unit tests):
      bytes 0-2  elapsed time, 0.01 s units
      bytes 3-5  distance, 0.1 m units
      byte  8    workout state
      byte  9    stroke state
      byte  18   drag factor
    """
    if len(data) < 19:
        return None
    return RowerSample(
        elapsed_time=round(_u24_le(data, 0) * 0.01, 2),
        total_distance=round(_u24_le(data, 3) * 0.1, 1),
        workout_state=data[8],
        stroke_state=data[9],
        drag_factor=data[18],
    )


def parse_pm5_additional_status_1(data: bytes | bytearray) -> RowerSample | None:
    """Parse PM5 Additional Status 1 (CE060032, >= 9 bytes).

    Offsets (from erg-bridge):
      bytes 0-2  elapsed time, 0.01 s units
      bytes 3-4  speed, 0.001 m/s units
      byte  5    stroke rate, strokes/minute
      byte  6    heart rate, bpm (0 or 255 means "no HR source")
      bytes 7-8  current pace, 0.01 s per 500 m units

    The PM5 does not send watts on this characteristic; erg-bridge derives
    them from speed with Concept2's pace/power relation (watts = 2.80 *
    speed^3), and so do we.
    """
    if len(data) < 9:
        return None
    speed = struct.unpack_from("<H", data, 3)[0] * 0.001
    hr_raw = data[6]
    watts = round(2.80 * (speed ** 3), 1) if speed > 0 else 0.0
    return RowerSample(
        elapsed_time=round(_u24_le(data, 0) * 0.01, 2),
        speed_m_s=round(speed, 3),
        stroke_rate=float(data[5]),
        heart_rate=None if hr_raw in (0, 255) else hr_raw,
        pace_500m=round(struct.unpack_from("<H", data, 7)[0] * 0.01, 2),
        power=watts,
    )


def parse_pm5_additional_status_2(data: bytes | bytearray) -> RowerSample | None:
    """Parse PM5 Additional Status 2 (CE060033, >= 8 bytes).

    Offsets (from erg-bridge):
      bytes 0-2  elapsed time, 0.01 s units
      byte  3    interval count
      bytes 4-5  average power, watts
      bytes 6-7  total calories, kcal
    """
    if len(data) < 8:
        return None
    return RowerSample(
        elapsed_time=round(_u24_le(data, 0) * 0.01, 2),
        average_power=float(struct.unpack_from("<H", data, 4)[0]),
        total_energy=struct.unpack_from("<H", data, 6)[0],
    )


# ---------------------------------------------------------------------------
# Standard FTMS Rower Data (0x2AD1) — flags-driven, per the FTMS spec
# ---------------------------------------------------------------------------

def parse_ftms_rower_data(data: bytes | bytearray) -> RowerSample | None:
    """Parse an FTMS Rower Data (0x2AD1) notification.

    The first two bytes are a flags field; each set bit means one more
    field follows, always in bit order:

      bit 0  More Data — when CLEAR, Stroke Rate (uint8, 0.5 spm) and
             Stroke Count (uint16) are present
      bit 1  Average Stroke Rate (uint8, 0.5 spm)
      bit 2  Total Distance (uint24, meters)
      bit 3  Instantaneous Pace (uint16, seconds per 500 m)
      bit 4  Average Pace (uint16, seconds per 500 m)
      bit 5  Instantaneous Power (sint16, watts)
      bit 6  Average Power (sint16, watts)
      bit 7  Resistance Level (sint16) — read and skipped, not exposed
      bit 8  Total Energy (uint16 kcal), Energy Per Hour (uint16),
             Energy Per Minute (uint8)
      bit 9  Heart Rate (uint8, bpm)
      bit 10 Metabolic Equivalent (uint8, 0.1 MET) — skipped
      bit 11 Elapsed Time (uint16, seconds)
      bit 12 Remaining Time (uint16, seconds) — skipped
    """
    if not data or len(data) < 2:
        return None
    flags = struct.unpack_from("<H", data, 0)[0]
    offset = 2
    sample = RowerSample()

    def _need(count: int) -> bool:
        return len(data) >= offset + count

    if not flags & 0x0001:  # Stroke rate + count present when bit 0 is clear
        if not _need(3):
            return None
        sample.stroke_rate = data[offset] * 0.5
        offset += 1
        sample.stroke_count = struct.unpack_from("<H", data, offset)[0]
        offset += 2
    if flags & 0x0002:
        if not _need(1):
            return None
        sample.average_stroke_rate = data[offset] * 0.5
        offset += 1
    if flags & 0x0004:
        if not _need(3):
            return None
        sample.total_distance = float(_u24_le(data, offset))
        offset += 3
    if flags & 0x0008:
        if not _need(2):
            return None
        sample.pace_500m = float(struct.unpack_from("<H", data, offset)[0])
        offset += 2
    if flags & 0x0010:
        if not _need(2):
            return None
        sample.average_pace_500m = float(struct.unpack_from("<H", data, offset)[0])
        offset += 2
    if flags & 0x0020:
        if not _need(2):
            return None
        sample.power = float(struct.unpack_from("<h", data, offset)[0])
        offset += 2
    if flags & 0x0040:
        if not _need(2):
            return None
        sample.average_power = float(struct.unpack_from("<h", data, offset)[0])
        offset += 2
    if flags & 0x0080:  # Resistance level — consumed so later fields line up
        if not _need(2):
            return None
        offset += 2
    if flags & 0x0100:
        if not _need(5):
            return None
        sample.total_energy = struct.unpack_from("<H", data, offset)[0]
        offset += 2
        sample.energy_per_hour = struct.unpack_from("<H", data, offset)[0]
        offset += 2
        sample.energy_per_minute = data[offset]
        offset += 1
    if flags & 0x0200:
        if not _need(1):
            return None
        hr = data[offset]
        sample.heart_rate = None if hr == 0 else hr
        offset += 1
    if flags & 0x0400:  # Metabolic equivalent — skipped
        if not _need(1):
            return None
        offset += 1
    if flags & 0x0800:
        if not _need(2):
            return None
        sample.elapsed_time = float(struct.unpack_from("<H", data, offset)[0])
        offset += 2
    # bit 12 (remaining time) is the last field and is not exposed;
    # there is nothing after it to line up, so it needs no parsing.
    return sample
