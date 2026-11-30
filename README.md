# BLE Rower (Concept2 PM5 / FTMS) for Home Assistant

A Home Assistant custom integration for Bluetooth LE rowing machines.
It connects to the machine over BLE, subscribes to its live telemetry,
and reports stroke rate, pace, power, distance, and more.

Built for a **Concept2 Model D with a PM5 monitor**, but it speaks two
languages and picks whichever the machine offers:

1. **Concept2 PM5 proprietary service** (preferred) — the same data path
   as the [erg-bridge](https://github.com/ms1535/erg-bridge) project:
   General Status, Additional Status 1, and Additional Status 2
   characteristics on the CE060030 rowing service.
2. **Standard FTMS Rower Data** (0x2AD1) — the Bluetooth SIG Fitness
   Machine Service, used as a fallback for machines (or firmware) that
   expose it instead.

Every entity carries a `data_source` attribute ("Concept2 PM5" or
"FTMS") showing which path is feeding it.

## Entities

- **Stroke Rate** — live strokes per minute (goes unknown a few seconds
  after the data stops)
- **Total Distance** — meters rowed this workout
- **Pace** — seconds per 500 m, with a `pace` attribute formatted the
  way rowers read it (e.g. `2:05.0`)
- **Average Pace** — workout average split (FTMS path only)
- **Power** — live watts. On the PM5 path this is derived from boat
  speed with Concept2's pace/power relation (watts = 2.80 × speed³),
  exactly as erg-bridge computes it, because the PM5 does not send
  instantaneous watts directly
- **Average Power** — workout average watts
- **Total Energy** — calories for the workout (kcal)
- **Elapsed Time** — workout clock, in seconds
- **Heart Rate** — bpm as reported by the machine itself (on a PM5,
  whatever HR source the PM5 is paired with — separate from the
  BLE Heart Rate integration)
- **Drag Factor** — PM5 path only
- **Battery** — machine battery level, if it exposes the standard
  Battery Service
- **Rowing** — binary sensor that is on while you are actually rowing
- **Connected** — binary sensor that is on while Home Assistant is
  connected to the machine

## Setup

Install via the Home Assistant Marketplace (HACS) as a custom repository
and restart Home Assistant.

**Concept2 PM5:**
1. Close ErgData (and erg-bridge) — Bluetooth LE allows only one
   connection to the PM5 at a time.
2. Wake the PM5 (press **Menu** or pull the handle) so it starts
   advertising. Home Assistant will offer the discovered machine
   automatically; confirm to add it.
3. Row. Home Assistant reconnects on its own whenever the PM5 wakes up.

Manual setup by Bluetooth MAC address is also available under
**Add Integration → BLE Rower (Concept2 PM5 / FTMS)**.

## Notes

- Like the sibling BLE CSC and BLE HR integrations, this one
  reconnects automatically when the machine advertises, and live values
  (stroke rate, pace, power) go unknown if the data stream stalls for
  more than 10 seconds or the machine disconnects. Totals (distance,
  calories) keep their last values.
- The PM5 path needs no pairing — same as erg-bridge.
