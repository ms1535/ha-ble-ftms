"""Parser checks for ble_rower — run standalone, no Home Assistant needed.

    python3 tests/test_parser.py

PM5 vectors are the same payloads erg-bridge's unit tests use, so the
ported parser is checked against numbers that project already proved.
FTMS vectors are built field-by-field from the FTMS spec.
"""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent / "custom_components" / "ble_rower"),
)

from parser import (  # noqa: E402
    format_pace,
    parse_ftms_rower_data,
    parse_pm5_additional_status_1,
    parse_pm5_additional_status_2,
    parse_pm5_general_status,
)


class TestPM5(unittest.TestCase):
    def test_general_status(self):
        payload = bytearray(19)
        payload[0:3] = (12345).to_bytes(3, "little")   # 123.45 s
        payload[3:6] = (5000).to_bytes(3, "little")    # 500.0 m
        payload[8] = 1
        payload[9] = 2
        payload[18] = 125
        st = parse_pm5_general_status(payload)
        self.assertAlmostEqual(st.elapsed_time, 123.45)
        self.assertAlmostEqual(st.total_distance, 500.0)
        self.assertEqual(st.drag_factor, 125)
        self.assertEqual(st.stroke_state, 2)

    def test_additional_status_1(self):
        payload = bytearray(17)
        payload[0:3] = (6000).to_bytes(3, "little")    # 60.00 s
        struct.pack_into("<H", payload, 3, 4000)       # 4.000 m/s
        payload[5] = 26                                # 26 spm
        payload[6] = 152                               # 152 bpm
        struct.pack_into("<H", payload, 7, 12500)      # 125.00 s/500m
        st = parse_pm5_additional_status_1(payload)
        self.assertAlmostEqual(st.power, 179.2)        # 2.80 * 4.0^3
        self.assertEqual(st.stroke_rate, 26)
        self.assertEqual(st.heart_rate, 152)
        self.assertAlmostEqual(st.pace_500m, 125.0)

    def test_additional_status_1_no_hr(self):
        payload = bytearray(17)
        payload[6] = 255  # PM5 "no HR source" marker
        st = parse_pm5_additional_status_1(payload)
        self.assertIsNone(st.heart_rate)

    def test_additional_status_2(self):
        payload = bytearray(20)
        payload[0:3] = (6000).to_bytes(3, "little")
        payload[3] = 1
        struct.pack_into("<H", payload, 4, 210)        # avg 210 W
        struct.pack_into("<H", payload, 6, 45)         # 45 kcal
        st = parse_pm5_additional_status_2(payload)
        self.assertEqual(st.average_power, 210)
        self.assertEqual(st.total_energy, 45)

    def test_short_packets_rejected(self):
        self.assertIsNone(parse_pm5_general_status(bytearray(10)))
        self.assertIsNone(parse_pm5_additional_status_1(bytearray(5)))
        self.assertIsNone(parse_pm5_additional_status_2(bytearray(4)))


class TestFTMS(unittest.TestCase):
    def test_full_packet(self):
        # Flags: stroke rate/count present (bit 0 clear), plus bits 2-6,
        # 8, 9, 11 -> distance, pace, avg pace, power, avg power,
        # energy block, heart rate, elapsed time.
        flags = 0x0004 | 0x0008 | 0x0010 | 0x0020 | 0x0040 | 0x0100 | 0x0200 | 0x0800
        payload = struct.pack("<H", flags)
        payload += struct.pack("<BH", 52, 300)         # 26.0 spm, 300 strokes
        payload += (12345).to_bytes(3, "little")       # 12345 m
        payload += struct.pack("<H", 125)              # pace 125 s/500m
        payload += struct.pack("<H", 130)              # avg pace 130
        payload += struct.pack("<h", 180)              # 180 W
        payload += struct.pack("<h", 170)              # avg 170 W
        payload += struct.pack("<HHB", 45, 300, 5)     # 45 kcal, 300/h, 5/min
        payload += struct.pack("<B", 152)              # 152 bpm
        payload += struct.pack("<H", 600)              # 600 s elapsed
        st = parse_ftms_rower_data(payload)
        self.assertEqual(st.stroke_rate, 26.0)
        self.assertEqual(st.stroke_count, 300)
        self.assertEqual(st.total_distance, 12345)
        self.assertEqual(st.pace_500m, 125)
        self.assertEqual(st.average_pace_500m, 130)
        self.assertEqual(st.power, 180)
        self.assertEqual(st.average_power, 170)
        self.assertEqual(st.total_energy, 45)
        self.assertEqual(st.energy_per_hour, 300)
        self.assertEqual(st.energy_per_minute, 5)
        self.assertEqual(st.heart_rate, 152)
        self.assertEqual(st.elapsed_time, 600)

    def test_more_data_bit_skips_stroke_fields(self):
        # Bit 0 set = "more data": stroke rate/count are NOT in the packet.
        flags = 0x0001 | 0x0008  # + instantaneous pace only
        payload = struct.pack("<H", flags) + struct.pack("<H", 140)
        st = parse_ftms_rower_data(payload)
        self.assertIsNone(st.stroke_rate)
        self.assertEqual(st.pace_500m, 140)

    def test_truncated_packet_rejected(self):
        payload = struct.pack("<H", 0x0004) + b"\x01"  # promises 3 bytes, gives 1
        self.assertIsNone(parse_ftms_rower_data(payload))
        self.assertIsNone(parse_ftms_rower_data(b""))
        self.assertIsNone(parse_ftms_rower_data(b"\x00"))


class TestFormatPace(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_pace(125.0), "2:05.0")
        self.assertEqual(format_pace(60.0), "1:00.0")
        self.assertEqual(format_pace(600.5), "10:00.5")
        self.assertIsNone(format_pace(None))
        self.assertIsNone(format_pace(0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
