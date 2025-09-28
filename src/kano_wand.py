# PyObjC CoreBluetooth port of kano_wand (originally bluepy-based)
# Tested on macOS with PyObjC. Requires: `pip install pyobjc`
# Notes:
# - CoreBluetooth is asynchronous and delegate-driven; this module provides a thin wrapper
#   with callback registration similar to the original bluepy code.
# - To use from a command-line script, you must keep a runloop alive. Use run_loop(seconds)
#   provided below during scans/reads, or integrate into a Cocoa/asyncio app.

import objc
from Foundation import NSObject, NSUUID, NSData, NSLog, NSRunLoop, NSDate
from CoreBluetooth import (
    CBCentralManager,
    CBPeripheral,
    CBCharacteristic,
    CBService,
)

from enum import Enum
import threading
import uuid as py_uuid

# ===================== UUID ENUMS =====================
class _INFO(Enum):
    SERVICE = "64A70010-F691-4B93-A6F4-0968F5B648F8"
    ORGANIZATION_CHAR = "64A7000B-F691-4B93-A6F4-0968F5B648F8"
    SOFTWARE_CHAR = "64A70013-F691-4B93-A6F4-0968F5B648F8"
    HARDWARE_CHAR = "64A70001-F691-4B93-A6F4-0968F5B648F8"

class _IO(Enum):
    SERVICE = "64A70012-F691-4B93-A6F4-0968F5B648F8"
    BATTERY_CHAR = "64A70007-F691-4B93-A6F4-0968F5B648F8"
    USER_BUTTON_CHAR = "64A7000D-F691-4B93-A6F4-0968F5B648F8"
    VIBRATOR_CHAR = "64A70008-F691-4B93-A6F4-0968F5B648F8"
    LED_CHAR = "64A70009-F691-4B93-A6F4-0968F5B648F8"
    KEEP_ALIVE_CHAR = "64A7000F-F691-4B93-A6F4-0968F5B648F8"

class _SENSOR(Enum):
    SERVICE = "64A70011-F691-4B93-A6F4-0968F5B648F8"
    TEMP_CHAR = "64A70014-F691-4B93-A6F4-0968F5B648F8"
    QUATERNIONS_CHAR = "64A70002-F691-4B93-A6F4-0968F5B648F8"
    MAGN_CALIBRATE_CHAR = "64A70021-F691-4B93-A6F4-0968F5B648F8"
    QUATERNIONS_RESET_CHAR = "64A70004-F691-4B93-A6F4-0968F5B648F8"

class PATTERN(Enum):
    REGULAR = 1
    SHORT = 2
    BURST = 3
    LONG = 4
    SHORT_LONG = 5
    SHORT_SHORT = 6
    BIG_PAUSE = 7

# ===================== HELPERS =====================

def run_loop(seconds: float):
    """Spin the macOS runloop for `seconds` to allow async callbacks to run.
    Useful in scripts. GUI apps already have a runloop.
    """
    limit_date = NSDate.dateWithTimeIntervalSinceNow_(seconds)
    while limit_date.timeIntervalSinceNow() > 0:
        NSRunLoop.currentRunLoop().runMode_beforeDate_(
            "NSDefaultRunLoopMode", NSDate.dateWithTimeIntervalSinceNow_(0.01)
        )


def _to_int16_le(b0: int, b1: int) -> int:
    """Convert two bytes (little-endian) to a signed 16-bit integer."""
    u = (b1 << 8) | b0
    return u - 0x10000 if u & 0x8000 else u


# ===================== Wand =====================
class Wand(NSObject):
    """CoreBluetooth-backed Kano Wand wrapper.

    Methods generally mirror the original bluepy version but operate asynchronously.
    Use `on(event, callback)` to receive notifications for: "position", "button", "temp", "battery".
    """

    # ---- Init ----
    def initWithPeripheral_debug_(self, peripheral, debug: bool):
        """Initialize the Wand with a CoreBluetooth peripheral and debug flag."""
        self = objc.super(Wand, self).init()
        if self is None:
            return None
        self.debug = bool(debug)
        self.peripheral = peripheral
        self.name = peripheral.name()
        self.connected = False

        self.peripheral.setDelegate_(self)

        # Discovered characteristics by UUID string (uppercase)
        self._chars = {}

        # Callback registries
        self._cbs = {
            "position": {},
            "button": {},
            "temp": {},
            "battery": {},
        }

        # Subscription flags
        self._subscribed = {
            "position": False,
            "button": False,
            "temp": False,
            "battery": False,
        }
        return self

    # ---- Connect / Discover ----
    def discover_all(self):
        """Kick off discovery of all services/characteristics."""
        if self.debug:
            NSLog("Discovering services for %@", self.name or "<unknown>")
        self.peripheral.discoverServices_(None)

    # Delegate: services discovered
    def peripheral_didDiscoverServices_(self, peripheral, error):
        """Delegate callback: Called when services are discovered on the peripheral."""
        if error:
            NSLog("Error discovering services: %@", error)
            return
        for svc in peripheral.services() or []:
            peripheral.discoverCharacteristics_forService_(None, svc)

    # Delegate: characteristics discovered
    def peripheral_didDiscoverCharacteristicsForService_error_(self, peripheral, service, error):
        """Delegate callback: Called when characteristics are discovered for a service."""
        if error:
            NSLog("Error discovering chars: %@", error)
            return
        for ch in service.characteristics() or []:
            self._chars[str(ch.UUID()).upper()] = ch
            if self.debug:
                NSLog("Char discovered: %@", str(ch.UUID()))

    # ---- Convenience: characteristic lookup ----
    def _char(self, uuid_str: str):
        """Return the characteristic object for a given UUID string, or None if not found."""
        return self._chars.get(uuid_str.upper())

    # ---- Reads / Writes ----
    def _read(self, uuid_enum: Enum):
        """Read the value of a characteristic specified by the UUID enum."""
        ch = self._char(uuid_enum.value)
        if ch:
            self.peripheral.readValueForCharacteristic_(ch)
        elif self.debug:
            NSLog("Char not found for read: %@", uuid_enum.value)

    def _write(self, uuid_enum: Enum, payload: bytes, withResponse: bool = True):
        """Write a payload to a characteristic specified by the UUID enum."""
        ch = self._char(uuid_enum.value)
        if not ch:
            if self.debug:
                NSLog("Char not found for write: %@", uuid_enum.value)
            return
        nsd = NSData.dataWithBytes_length_(payload, len(payload))
        self.peripheral.writeValue_forCharacteristic_type_(
            nsd, ch, 0 if withResponse else 1
        )

    # ---- Public getters (async reads) ----
    def get_organization(self):
        """Read the organization string from the wand."""
        self._read(_INFO.ORGANIZATION_CHAR)

    def get_software_version(self):
        """Read the software version string from the wand."""
        self._read(_INFO.SOFTWARE_CHAR)

    def get_hardware_version(self):
        """Read the hardware version string from the wand."""
        self._read(_INFO.HARDWARE_CHAR)

    def get_battery(self):
        """Read the battery level from the wand."""
        self._read(_IO.BATTERY_CHAR)

    def get_button(self):
        """Read the button state from the wand."""
        self._read(_IO.USER_BUTTON_CHAR)

    def get_temperature(self):
        """Read the temperature from the wand."""
        self._read(_SENSOR.TEMP_CHAR)

    # ---- Control ----
    def keep_alive(self):
        # Not guaranteed to work; mirrors original behavior
            """Send a keep-alive signal to the wand (not guaranteed to work)."""
            self._write(_IO.KEEP_ALIVE_CHAR, bytes([1]), withResponse=True)

    def vibrate(self, pattern: PATTERN | int = PATTERN.REGULAR):
        """Trigger the wand's vibration motor with a given pattern."""
        val = pattern.value if isinstance(pattern, PATTERN) else int(pattern)
        if self.debug:
            NSLog("Vibrate pattern %d", val)
        self._write(_IO.VIBRATOR_CHAR, bytes([val]), withResponse=True)

    def set_led(self, color: str = "0x2185d0", on: bool = True):
        """Set the LED color and on/off state on the wand."""
        # Convert color hex to Kano's 16-bit RGB565-like format
        message = [1 if on else 0]
        color = int(color.replace("#", ""), 16)
        r = (color >> 16) & 0xFF
        g = (color >> 8) & 0xFF
        b = color & 0xFF
        rgb = (((r & 0xF8) << 8) | ((g & 0xFC) << 3) | ((b & 0xF8) >> 3))
        message += [(rgb >> 8) & 0xFF, rgb & 0xFF]
        if self.debug:
            NSLog("Set LED bytes: %@", str(message))
        self._write(_IO.LED_CHAR, bytes(message), withResponse=True)

    def reset_position(self):
        """Reset the wand's position/orientation sensor."""
        self._write(_SENSOR.QUATERNIONS_RESET_CHAR, bytes([1]), withResponse=True)

    # ---- Subscriptions ----
    def subscribe_position(self):
        """Subscribe to position (quaternion) notifications from the wand."""
        ch = self._char(_SENSOR.QUATERNIONS_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(True, ch)
            self._subscribed["position"] = True

    def unsubscribe_position(self):
        """Unsubscribe from position (quaternion) notifications."""
        ch = self._char(_SENSOR.QUATERNIONS_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(False, ch)
            self._subscribed["position"] = False

    def subscribe_button(self):
        """Subscribe to button press notifications from the wand."""
        ch = self._char(_IO.USER_BUTTON_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(True, ch)
            self._subscribed["button"] = True

    def unsubscribe_button(self):
        """Unsubscribe from button press notifications."""
        ch = self._char(_IO.USER_BUTTON_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(False, ch)
            self._subscribed["button"] = False

    def subscribe_temperature(self):
        """Subscribe to temperature notifications from the wand."""
        ch = self._char(_SENSOR.TEMP_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(True, ch)
            self._subscribed["temp"] = True

    def unsubscribe_temperature(self):
        """Unsubscribe from temperature notifications."""
        ch = self._char(_SENSOR.TEMP_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(False, ch)
            self._subscribed["temp"] = False

    def subscribe_battery(self):
        """Subscribe to battery level notifications from the wand."""
        ch = self._char(_IO.BATTERY_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(True, ch)
            self._subscribed["battery"] = True

    def unsubscribe_battery(self):
        """Unsubscribe from battery level notifications."""
        ch = self._char(_IO.BATTERY_CHAR.value)
        if ch:
            self.peripheral.setNotifyValue_forCharacteristic_(False, ch)
            self._subscribed["battery"] = False

    # ---- Callback registration (mirrors original API) ----
    def on(self, event: str, callback):
        """Register a callback for a given event (position, button, temp, battery)."""
        if event not in self._cbs:
            raise ValueError("Unknown event: " + event)
        ident = py_uuid.uuid4()
        self._cbs[event][ident] = callback
        # Auto-subscribe
        if event == "position":
            self.subscribe_position()
        elif event == "button":
            self.subscribe_button()
        elif event == "temp":
            self.subscribe_temperature()
        elif event == "battery":
            self.subscribe_battery()
        return ident

    def off(self, ident, continue_notifications: bool = False):
        """Unregister a callback by its identifier. Optionally continue notifications if others remain."""
        removed = False
        for ev in ("position", "button", "temp", "battery"):
            if ident in self._cbs[ev]:
                removed = True
                self._cbs[ev].pop(ident, None)
                if not continue_notifications and len(self._cbs[ev]) == 0:
                    getattr(self, f"unsubscribe_{ev}")()
                break
        return removed

    # ---- Incoming Updates ----
    def peripheral_didUpdateValueForCharacteristic_error_(self, peripheral, characteristic, error):
        """Delegate callback: Called when a characteristic value is updated."""
        if error:
            NSLog("Update error: %@", error)
            return
        uuid_str = str(characteristic.UUID()).upper()
        data = bytes(characteristic.value() or b"")

        if uuid_str == _SENSOR.QUATERNIONS_CHAR.value:
            self._handle_position(data)
        elif uuid_str == _IO.USER_BUTTON_CHAR.value:
            self._handle_button(data)
        elif uuid_str == _SENSOR.TEMP_CHAR.value:
            self._handle_temperature(data)
        elif uuid_str == _IO.BATTERY_CHAR.value:
            self._handle_battery(data)
        elif uuid_str in (
            _INFO.ORGANIZATION_CHAR.value,
            _INFO.SOFTWARE_CHAR.value,
            _INFO.HARDWARE_CHAR.value,
        ):
            # Convert to utf-8 if printable
            try:
                s = data.decode("utf-8").strip("\x00")
                if self.debug:
                    NSLog("%@: %@", uuid_str, s)
            except Exception:
                if self.debug:
                    NSLog("%@: %@ bytes", uuid_str, len(data))

    # ---- Handlers (convert/dispatch like original) ----
    def _handle_position(self, data: bytes):
        """Handle incoming position (quaternion) data and dispatch to callbacks."""
        if len(data) < 8:
            return
        y = _to_int16_le(data[0], data[1])
        x = -_to_int16_le(data[2], data[3])
        w = -_to_int16_le(data[4], data[5])
        z = _to_int16_le(data[6], data[7])
        if self.debug:
            NSLog("Pitch:%d Roll:%d (x,y)=(%d,%d)", z, w, x, y)
        # Fire user hook and callbacks
        self.on_position(x, y, z, w)
        for cb in list(self._cbs["position"].values()):
            try:
                cb(x, y, z, w)
            except Exception as e:
                NSLog("position callback error: %@", str(e))

    def _handle_button(self, data: bytes):
        """Handle incoming button data and dispatch to callbacks."""
        if len(data) < 1:
            return
        val = (data[0] == 1)
        if self.debug:
            NSLog("Button: %@", str(val))
        self.on_button(val)
        for cb in list(self._cbs["button"].values()):
            try:
                cb(val)
            except Exception as e:
                NSLog("button callback error: %@", str(e))

    def _handle_temperature(self, data: bytes):
        """Handle incoming temperature data and dispatch to callbacks."""
        if len(data) < 2:
            return
        v = _to_int16_le(data[0], data[1])
        if self.debug:
            NSLog("Temperature: %d", v)
        self.on_temperature(v)
        for cb in list(self._cbs["temp"].values()):
            try:
                cb(v)
            except Exception as e:
                NSLog("temp callback error: %@", str(e))

    def _handle_battery(self, data: bytes):
        """Handle incoming battery data and dispatch to callbacks."""
        if len(data) < 1:
            return
        v = data[0]
        if self.debug:
            NSLog("Battery: %d", v)
        self.on_battery(v)
        for cb in list(self._cbs["battery"].values()):
            try:
                cb(v)
            except Exception as e:
                NSLog("battery callback error: %@", str(e))

    # ---- Override points (like original) ----
    def on_position(self, roll, x, y, z):
        """Override point: Called when position data is received."""
        pass

    def on_button(self, value: bool):
        """Override point: Called when button data is received."""
        pass

    def on_temperature(self, value: int):
        """Override point: Called when temperature data is received."""
        pass

    def on_battery(self, value: int):
        """Override point: Called when battery data is received."""
        pass


# ===================== Shop (Scanner/Connector) =====================
class Shop(NSObject):
    """Scanner/connector for Kano Wands using CoreBluetooth.

    Usage (synchronous-ish from script):
        shop = Shop.alloc().initWithDebug_(True)
        wands = shop.scan(prefix="Kano-Wand", timeout=3.0, connect=True)
        for w in wands:
            w.discover_all()
            run_loop(1.0)  # allow discovery
            w.on("button", lambda pressed: print("button:", pressed))
    """

    def initWithDebug_(self, debug: bool):
        """Initialize the Shop scanner/connector with a debug flag."""
        self = objc.super(Shop, self).init()
        if self is None:
            return None
        self.debug = bool(debug)
        self._filters = {"name": None, "prefix": None, "mac": None}
        self.wands = []
        self._pending_connect = set()
        self._central = CBCentralManager.alloc().initWithDelegate_queue_options_(self, None, None)
        return self

    # ---- Central state updates ----
    def centralManagerDidUpdateState_(self, central):
        """Delegate callback: Called when the Bluetooth central manager state changes."""
        # 5 == PoweredOn
        if central.state() == 5:
            if self.debug:
                NSLog("Bluetooth PoweredOn")
        else:
            NSLog("Central state: %d", central.state())

    # ---- Scan API ----
    def scan(self, name=None, prefix="Kano-Wand", mac=None, timeout: float = 3.0, connect: bool = False):
        """Scan for Kano Wands with optional filters. Optionally connect to found wands."""
        # Configure filters
        self._filters["name"] = name
        self._filters["prefix"] = prefix
        self._filters["mac"] = mac.lower() if mac else None
        self.wands = []

        if self._central.state() != 5:
            # wait briefly for PoweredOn
            for _ in range(100):
                if self._central.state() == 5:
                    break
                run_loop(0.02)

        if self.debug:
            NSLog("Scanning for %.2f seconds...", timeout)
        self._central.scanForPeripheralsWithServices_options_(None, None)
        run_loop(timeout)
        self._central.stopScan()

        if connect:
            for w in list(self.wands):
                self._pending_connect.add(w.peripheral.identifier())
                self._central.connectPeripheral_options_(w.peripheral, None)
            # allow connections to complete
            run_loop(2.0)
        return self.wands

    # ---- Discovery callback ----
    def centralManager_didDiscoverPeripheral_advertisementData_RSSI_(self, central, peripheral, adv, rssi):
        """Delegate callback: Called when a peripheral is discovered during scanning."""
        name = peripheral.name() or ""
        addr = str(peripheral.identifier())  # UUID, not MAC on macOS

        # Apply filters similar to original
        mode = 0
        found = 0
        if self._filters["name"] is not None:
            mode += 1
            if name == self._filters["name"]:
                found += 1
        if self._filters["prefix"] is not None:
            mode += 1
            if name.startswith(self._filters["prefix"]):
                found += 1
        if self._filters["mac"] is not None:
            # mac address is not exposed on macOS; we compare against identifier UUID string if provided
            mode += 1
            if addr.lower() == self._filters["mac"]:
                found += 1

        if found >= mode:
            w = Wand.alloc().initWithPeripheral_debug_(peripheral, self.debug)
            self.wands.append(w)
            if self.debug:
                NSLog("Discovered Wand: %@ (%@)", name, addr)

    # ---- Connection callbacks ----
    def centralManager_didConnectPeripheral_(self, central, peripheral):
        """Delegate callback: Called when a peripheral is successfully connected."""
        if self.debug:
            NSLog("Connected: %@", peripheral.name() or "<unknown>")
        peripheral.setDelegate_(self._find_wand(peripheral) or self)
        (self._find_wand(peripheral) or self).discover_all()
        self._pending_connect.discard(peripheral.identifier())

    def centralManager_didFailToConnectPeripheral_error_(self, central, peripheral, error):
        """Delegate callback: Called when a connection attempt to a peripheral fails."""
        NSLog("Failed to connect: %@ error=%@", peripheral.name() or "<unknown>", error)
        self._pending_connect.discard(peripheral.identifier())

    def centralManager_didDisconnectPeripheral_error_(self, central, peripheral, error):
        """Delegate callback: Called when a peripheral is disconnected."""
        NSLog("Disconnected: %@ (error=%@)", peripheral.name() or "<unknown>", error)

    def _find_wand(self, peripheral):
        """Return the Wand instance for a given peripheral, or None if not found."""
        for w in self.wands:
            if w.peripheral == peripheral:
                return w
        return None


# ===================== Example usage =====================
if __name__ == "__main__":
    shop = Shop.alloc().initWithDebug_(True)
    wands = shop.scan(prefix="Kano-Wand", timeout=4.0, connect=True)
    for wand in wands:
        wand.discover_all()
    run_loop(1.5)

    # Subscribe to updates
    for wand in wands:
        def on_btn(pressed, nm=wand.name):
            print(f"[{nm}] button:", pressed)
        wand.on("button", on_btn)
        wand.subscribe_battery()
        wand.subscribe_temperature()
        wand.subscribe_position()

    print("Receiving notifications for 10s...")
    run_loop(10.0)
    print("Done.")
