# =============================================================================
# controller.py — SmartTerr actuator control layer
# Relay hysteresis, servo vent, buzzer alerts, status LEDs
# =============================================================================

import time
from machine import Pin, PWM
import config

# ---------------------------------------------------------------------------
# Alert levels
# ---------------------------------------------------------------------------
ALERT_OK       = 0
ALERT_WARN     = 1
ALERT_CRITICAL = 2


# ---------------------------------------------------------------------------
# Relay — heating pad (active LOW on standard opto-isolated modules)
# ---------------------------------------------------------------------------

class HeatRelay:
    """
    Hysteresis controller for the heating pad relay.
    Turns ON  when temp < HEAT_ON_TEMP_F
    Turns OFF when temp > HEAT_OFF_TEMP_F
    Dead-band prevents relay chatter between thresholds.
    """
    def __init__(self):
        self._pin = Pin(config.RELAY_PIN, Pin.OUT)
        self._pin.high()   # Active LOW — high = relay OFF at boot
        self.is_on = False

    def update(self, temp_f):
        """Call with current temperature. Updates relay state."""
        if temp_f is None:
            return
        if not self.is_on and temp_f < config.HEAT_ON_TEMP_F:
            self._pin.low()   # Active LOW — energise relay
            self.is_on = True
        elif self.is_on and temp_f > config.HEAT_OFF_TEMP_F:
            self._pin.high()  # De-energise relay
            self.is_on = False

    def force_off(self):
        self._pin.high()
        self.is_on = False


# ---------------------------------------------------------------------------
# Servo — vent door
# Standard 50Hz PWM: 1ms pulse = 0°, 2ms pulse = 90° (open)
# ---------------------------------------------------------------------------

class VentServo:
    """
    Controls the vent flap servo.
    Opens when humidity is too high, closes when humidity falls.
    Simple, lightweight vent flap — 9g servo is sufficient.
    """
    FREQ   = 50
    CLOSED = 1000  # 1.0ms pulse duty = 0° (closed)
    OPEN   = 2000  # 2.0ms pulse duty = ~90° (open)

    def __init__(self):
        self._pwm = PWM(Pin(config.SERVO_PIN))
        self._pwm.freq(self.FREQ)
        self._set_pulse(self.CLOSED)
        self.is_open = False

    def _set_pulse(self, pulse_us):
        # Convert microseconds to 16-bit duty cycle at 50Hz
        # Period = 20,000us; duty = pulse_us / 20000 * 65535
        duty = int(pulse_us / 20000 * 65535)
        self._pwm.duty_u16(duty)

    def update(self, humidity):
        """Call with current humidity %. Opens/closes based on config thresholds."""
        if humidity is None:
            return
        if not self.is_open and humidity > config.HUMIDITY_HIGH:
            self._set_pulse(self.OPEN)
            self.is_open = True
        elif self.is_open and humidity < config.HUMIDITY_CLOSED:
            self._set_pulse(self.CLOSED)
            self.is_open = False

    def force_open(self):
        self._set_pulse(self.OPEN)
        self.is_open = True

    def force_close(self):
        self._set_pulse(self.CLOSED)
        self.is_open = False


# ---------------------------------------------------------------------------
# Buzzer — tiered alerts
# ---------------------------------------------------------------------------

class Buzzer:
    """
    Active buzzer — single chirp for warning, continuous for critical.
    Non-blocking: uses time-based state machine so it doesn't stall the loop.
    """
    def __init__(self):
        self._pin = Pin(config.BUZZER_PIN, Pin.OUT)
        self._pin.low()
        self._active_until = 0
        self._pattern = []
        self._pattern_idx = 0
        self._next_toggle = 0

    def warn(self):
        """Two short chirps."""
        self._pattern = [100, 100, 100, 500]  # on/off ms
        self._pattern_idx = 0
        self._next_toggle = time.ticks_ms()

    def critical(self):
        """Rapid continuous beeping."""
        self._pattern = [200, 100]
        self._pattern_idx = 0
        self._next_toggle = time.ticks_ms()

    def silence(self):
        self._pattern = []
        self._pin.low()

    def tick(self):
        """Call every loop iteration. Non-blocking pattern playback."""
        if not self._pattern:
            return
        now = time.ticks_ms()
        if time.ticks_diff(now, self._next_toggle) >= 0:
            idx = self._pattern_idx % len(self._pattern)
            if idx % 2 == 0:
                self._pin.high()
            else:
                self._pin.low()
            self._next_toggle = time.ticks_add(now, self._pattern[idx])
            self._pattern_idx += 1


# ---------------------------------------------------------------------------
# Status LEDs
# ---------------------------------------------------------------------------

class StatusLEDs:
    """
    Three LEDs: green (ok), yellow (warn), red (critical).
    Only one should be on at a time.
    """
    def __init__(self):
        self._green  = Pin(config.LED_GREEN,  Pin.OUT)
        self._yellow = Pin(config.LED_YELLOW, Pin.OUT)
        self._red    = Pin(config.LED_RED,    Pin.OUT)
        self.set(ALERT_OK)

    def set(self, level):
        self._green.value(level == ALERT_OK)
        self._yellow.value(level == ALERT_WARN)
        self._red.value(level == ALERT_CRITICAL)


# ---------------------------------------------------------------------------
# Alert evaluator — combines all sensor readings into a single alert level
# ---------------------------------------------------------------------------

def evaluate_alert(temp_f, humidity, water_pct, flame):
    """
    Returns (alert_level, list_of_reasons).
    Single source of truth for alert logic across display, buzzer, and LEDs.
    """
    reasons = []
    level = ALERT_OK

    if temp_f is not None:
        if temp_f >= config.TEMP_CRIT_F or temp_f <= config.TEMP_LOW_CRIT_F:
            level = max(level, ALERT_CRITICAL)
            reasons.append(f"TEMP CRITICAL: {temp_f:.1f}F")
        elif temp_f >= config.TEMP_WARN_F:
            level = max(level, ALERT_WARN)
            reasons.append(f"TEMP HIGH: {temp_f:.1f}F")

    if humidity is not None:
        if humidity < config.HUMIDITY_LOW:
            level = max(level, ALERT_WARN)
            reasons.append(f"HUMIDITY LOW: {humidity:.0f}%")

    if water_pct is not None and water_pct < 15:
        level = max(level, ALERT_WARN)
        reasons.append(f"WATER LOW: {water_pct}%")

    if flame:
        level = ALERT_CRITICAL
        reasons.append("FLAME DETECTED")

    return level, reasons
