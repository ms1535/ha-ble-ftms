"""BLE coordinator for rowing machines (Concept2 PM5 / FTMS).

Connection behaviour mirrors the CSC and HR sibling integrations:
Home Assistant watches for the machine's Bluetooth advertisements and
(re)connects automatically whenever it wakes up — for a PM5 that means
pressing Menu or pulling the handle. While connected we subscribe to
whichever data path the machine offers:

1. Concept2 PM5 proprietary status characteristics (preferred — this is
   the path Michael's erg-bridge project proves against his own PM5), or
2. the standard FTMS Rower Data characteristic, if that is what the
   machine exposes instead.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    BATTERY_LEVEL_UUID,
    DOMAIN,
    FTMS_ROWER_DATA_UUID,
    FTMS_SERVICE_UUID,
    PM5_ADDITIONAL_STATUS_1_UUID,
    PM5_ADDITIONAL_STATUS_2_UUID,
    PM5_ACTIVE_STROKE_STATES,
    PM5_GENERAL_STATUS_UUID,
    PM5_ROWING_SERVICE_UUID,
    STALE_ROWER_SECONDS,
)
from .parser import (
    RowerSample,
    parse_ftms_rower_data,
    parse_pm5_additional_status_1,
    parse_pm5_additional_status_2,
    parse_pm5_general_status,
)

_LOGGER = logging.getLogger(__name__)

# Live values that should go unknown when the data stream stalls or the
# machine disconnects (totals like distance and calories are kept).
_LIVE_KEYS = ("stroke_rate", "pace_500m", "power", "speed_m_s")


class RowerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manage BLE connection and rowing telemetry for one machine."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{address}",
        )
        self.address = address.upper()
        self.device_name = name
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._last_notify_ts: float = 0.0
        self._stale_task: asyncio.Task | None = None
        self._unsub_bt: callback | None = None
        self._stopped = False
        self.data: dict[str, Any] = {
            "stroke_rate": None,
            "stroke_count": None,
            "average_stroke_rate": None,
            "total_distance": None,
            "pace_500m": None,
            "average_pace_500m": None,
            "power": None,
            "average_power": None,
            "total_energy": None,
            "energy_per_hour": None,
            "energy_per_minute": None,
            "heart_rate": None,
            "elapsed_time": None,
            "speed_m_s": None,
            "drag_factor": None,
            "workout_state": None,
            "stroke_state": None,
            "battery": None,
            "source": None,  # "pm5" or "ftms" once connected
            "rowing": False,
            "connected": False,
        }

    async def async_start(self) -> None:
        """Start listening for BLE advertisements from this machine."""
        self._unsub_bt = bluetooth.async_register_callback(
            self.hass,
            self._handle_bluetooth_event,
            {"address": self.address},
            BluetoothScanningMode.ACTIVE,
        )
        # If the machine is already advertising, connect right away
        if bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        ):
            self.hass.async_create_task(self._async_connect())

    async def async_stop(self) -> None:
        """Disconnect and stop listening."""
        self._stopped = True
        if self._unsub_bt:
            self._unsub_bt()
            self._unsub_bt = None
        if self._stale_task:
            self._stale_task.cancel()
            self._stale_task = None
        if self._client and self._client.is_connected:
            try:
                await self._client.disconnect()
            except BleakError:
                pass
        self._client = None

    @callback
    def _handle_bluetooth_event(
        self,
        service_info: BluetoothServiceInfoBleak,
        change: BluetoothChange,
    ) -> None:
        """Reconnect whenever the machine wakes up and advertises."""
        if self._stopped:
            return
        if self._client is None or not self._client.is_connected:
            self.hass.async_create_task(self._async_connect())

    async def _async_connect(self) -> None:
        """Establish a GATT connection and subscribe to rowing data."""
        if self._stopped or self._connect_lock.locked():
            return
        async with self._connect_lock:
            if self._client and self._client.is_connected:
                return
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if not ble_device:
                return
            try:
                _LOGGER.debug("Connecting to rower %s", self.address)
                client = await establish_connection(
                    BleakClient,
                    ble_device,
                    self.device_name,
                    disconnected_callback=self._on_disconnect,
                    max_attempts=3,
                )
                self._client = client

                # Read battery level if exposed
                battery = self.data.get("battery")
                try:
                    raw_batt = await client.read_gatt_char(BATTERY_LEVEL_UUID)
                    if raw_batt:
                        battery = int(raw_batt[0])
                except Exception:
                    pass

                source = await self._async_subscribe(client)
                if source is None:
                    _LOGGER.warning(
                        "Rower %s offers neither the Concept2 PM5 rowing "
                        "service nor FTMS Rower Data; disconnecting",
                        self.address,
                    )
                    await client.disconnect()
                    self._client = None
                    return

                self._update_state(connected=True, battery=battery, source=source)
                _LOGGER.info(
                    "Connected to rower %s (%s) via %s",
                    self.device_name,
                    self.address,
                    "Concept2 PM5" if source == "pm5" else "FTMS",
                )
            except Exception as err:
                _LOGGER.debug("Rower connection to %s failed: %s", self.address, err)
                self._client = None

    async def _async_subscribe(self, client: BleakClient) -> str | None:
        """Subscribe to the best data path the machine offers.

        Returns "pm5", "ftms", or None if neither service is present.
        The PM5 path is tried first: it is the one erg-bridge proves
        against Michael's own machine.
        """
        service_uuids = {svc.uuid.lower() for svc in client.services}
        if PM5_ROWING_SERVICE_UUID in service_uuids:
            await client.start_notify(
                PM5_GENERAL_STATUS_UUID, self._on_pm5_general_notify
            )
            await client.start_notify(
                PM5_ADDITIONAL_STATUS_1_UUID, self._on_pm5_additional_1_notify
            )
            await client.start_notify(
                PM5_ADDITIONAL_STATUS_2_UUID, self._on_pm5_additional_2_notify
            )
            return "pm5"
        if FTMS_SERVICE_UUID in service_uuids:
            await client.start_notify(FTMS_ROWER_DATA_UUID, self._on_ftms_notify)
            return "ftms"
        return None

    @callback
    def _on_disconnect(self, _client: BleakClient) -> None:
        """Clear live values when the machine sleeps/disconnects."""
        _LOGGER.debug("Rower %s disconnected", self.address)
        self._client = None
        cleared = {key: None for key in _LIVE_KEYS}
        cleared.update(connected=False, rowing=False)
        self._update_state(**cleared)

    # --- Notification handlers -------------------------------------------
    # Each characteristic carries a different slice of the workout; every
    # handler merges its slice into the shared state.

    @callback
    def _on_pm5_general_notify(self, _sender: Any, data: bytearray) -> None:
        sample = parse_pm5_general_status(data)
        if sample is not None:
            self._merge_sample(sample)

    @callback
    def _on_pm5_additional_1_notify(self, _sender: Any, data: bytearray) -> None:
        sample = parse_pm5_additional_status_1(data)
        if sample is not None:
            self._merge_sample(sample)

    @callback
    def _on_pm5_additional_2_notify(self, _sender: Any, data: bytearray) -> None:
        sample = parse_pm5_additional_status_2(data)
        if sample is not None:
            self._merge_sample(sample)

    @callback
    def _on_ftms_notify(self, _sender: Any, data: bytearray) -> None:
        sample = parse_ftms_rower_data(data)
        if sample is not None:
            self._merge_sample(sample)

    @callback
    def _merge_sample(self, sample: RowerSample) -> None:
        """Merge one parsed sample into the coordinator state."""
        updates = {
            key: value
            for key, value in asdict(sample).items()
            if value is not None
        }
        if not updates:
            return
        self._last_notify_ts = time.monotonic()
        self._schedule_stale_check()
        merged = dict(self.data)
        merged.update(updates)
        # "Rowing" means the handle is actually moving: a live stroke
        # rate or power output, or (on the PM5) a drive/recovery stroke
        # state. Sitting on the machine with the monitor on doesn't count.
        merged["rowing"] = bool(
            (merged.get("stroke_rate") or 0) > 0
            or (merged.get("power") or 0) > 0
            or merged.get("stroke_state") in PM5_ACTIVE_STROKE_STATES
        )
        merged["connected"] = True
        self.async_set_updated_data(merged)

    def _schedule_stale_check(self) -> None:
        """Mark live values unknown if notifications stall while connected."""
        if self._stale_task and not self._stale_task.done():
            self._stale_task.cancel()

        async def _watchdog() -> None:
            await asyncio.sleep(STALE_ROWER_SECONDS)
            if time.monotonic() - self._last_notify_ts >= STALE_ROWER_SECONDS:
                cleared = {key: None for key in _LIVE_KEYS}
                cleared["rowing"] = False
                self._update_state(**cleared)

        self._stale_task = self.hass.async_create_task(_watchdog())

    @callback
    def _update_state(self, **kwargs: Any) -> None:
        new_data = dict(self.data)
        new_data.update(kwargs)
        self.async_set_updated_data(new_data)
