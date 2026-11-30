"""Constants for BLE Rower (Concept2 PM5 / FTMS)."""

DOMAIN = "ble_rower"

# --- Concept2 PM5 proprietary BLE service (the path erg-bridge proves) ---
# The PM5 advertises the discovery service; the live data lives on the
# rowing service and its three status characteristics.
PM5_DISCOVERY_SERVICE_UUID = "ce060000-43e5-11e4-916c-0800200c9a66"
PM5_ROWING_SERVICE_UUID = "ce060030-43e5-11e4-916c-0800200c9a66"
PM5_GENERAL_STATUS_UUID = "ce060031-43e5-11e4-916c-0800200c9a66"
PM5_ADDITIONAL_STATUS_1_UUID = "ce060032-43e5-11e4-916c-0800200c9a66"
PM5_ADDITIONAL_STATUS_2_UUID = "ce060033-43e5-11e4-916c-0800200c9a66"

# --- Standard Bluetooth SIG Fitness Machine Service (FTMS) fallback ---
FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"
FTMS_ROWER_DATA_UUID = "00002ad1-0000-1000-8000-00805f9b34fb"

# Standard Battery Service level characteristic (read opportunistically,
# same as the CSC and HR sibling integrations).
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"

# If no notification arrives for this long, live values (pace, power,
# stroke rate) are marked unknown. erg-bridge used 4 s for the rower;
# 10 s matches the HR sibling and tolerates the PM5's slower updates
# between strokes.
STALE_ROWER_SECONDS = 10.0

# PM5 stroke states that mean the handle is actually moving
# (2 = driving, 3 = dwelling after the drive, 4 = recovery).
PM5_ACTIVE_STROKE_STATES = (2, 3, 4)
