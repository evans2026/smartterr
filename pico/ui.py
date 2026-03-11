# =============================================================================
# ui.py — SmartTerr on-device UI
# Rotary encoder: adjust temperature thresholds
# PS2 Joystick: navigate OLED pages / manual overrides
# =============================================================================

import time
from machine import Pin, ADC
import config

# ---------------------------------------------------------------------------
# Rotary encoder — KY-040
# Adjust HEAT_ON_TEMP_F set-point without a computer
# ---------------------------------------------------------------------------

class RotaryEncoder:
    """
    KY-040 rotary encoder with push button.
    Interrupt-driven CLK edge detection.
    Tracks direction and click events.
    """
    def __init__(self):
        self._clk = Pin(config.ENC_CLK, Pin.IN, Pin.PULL_UP)
        self._dt  = Pin(config.ENC_DT,  Pin.IN, Pin.PULL_UP)
        self._sw  = Pin(config.ENC_SW,  Pin.IN, Pin.PULL_UP)
        self._last_clk = self._clk.value()
        self._delta = 0
        self._clicked = False
        self._clk.irq(trigger=Pin.IRQ_FALLING, handler=self._clk_handler)

    def _clk_handler(self, pin):
        clk = self._clk.value()
        if clk != self._last_clk:
            dt = self._dt.value()
            self._delta += 1 if dt != clk else -1
            self._last_clk = clk

    def pop_delta(self):
        """Returns accumulated rotation since last call, resets counter."""
        d = self._delta
        self._delta = 0
        return d

    def pop_click(self):
        """Returns True if button was pressed since last call."""
        pressed = self._sw.value() == 0
        return pressed


class ThresholdEditor:
    """
    Uses the rotary encoder to let the user adjust temperature set-points
    directly on the device. Shows current edit state on OLED page 0.
    Each encoder step = 0.5°F. Click confirms and saves to runtime config.

    Fields: heat_on, heat_off, temp_warn, temp_crit
    """
    FIELDS = ['heat_on', 'heat_off', 'temp_warn', 'temp_crit']
    STEP = 0.5

    def __init__(self, encoder):
        self._enc = encoder
        self._editing = False
        self._field_idx = 0
        self._values = {
            'heat_on':   config.HEAT_ON_TEMP_F,
            'heat_off':  config.HEAT_OFF_TEMP_F,
            'temp_warn': config.TEMP_WARN_F,
            'temp_crit': config.TEMP_CRIT_F,
        }
        self._last_click_time = 0

    def tick(self):
        """
        Call every main loop. Returns True if a threshold was changed
        (so display can refresh).
        """
        changed = False
        now = time.ticks_ms()

        click = self._enc.pop_click()
        if click and time.ticks_diff(now, self._last_click_time) > 300:
            self._last_click_time = now
            if not self._editing:
                self._editing = True
            else:
                self._field_idx = (self._field_idx + 1) % len(self.FIELDS)
                if self._field_idx == 0:
                    # Cycled through all fields — exit edit mode, apply
                    self._editing = False
                    self._apply()
            changed = True

        if self._editing:
            delta = self._enc.pop_delta()
            if delta:
                field = self.FIELDS[self._field_idx]
                self._values[field] += delta * self.STEP
                changed = True

        return changed

    def _apply(self):
        config.HEAT_ON_TEMP_F  = self._values['heat_on']
        config.HEAT_OFF_TEMP_F = self._values['heat_off']
        config.TEMP_WARN_F     = self._values['temp_warn']
        config.TEMP_CRIT_F     = self._values['temp_crit']

    def editing_info(self):
        """Returns (is_editing, current_field_name, current_value)."""
        if not self._editing:
            return False, None, None
        field = self.FIELDS[self._field_idx]
        return True, field, self._values[field]


# ---------------------------------------------------------------------------
# PS2 Joystick — OLED page navigation + manual relay override
# X axis: ADC (GP29) | Y axis: ADC (GP26, shared) | Button: GP23 digital
# ---------------------------------------------------------------------------

class Joystick:
    """
    PS2-style joystick.
    Left/Right: cycle OLED pages.
    Up: force heat relay ON for 10 minutes.
    Down: force vent open/close.
    Click: acknowledge/silence buzzer.

    ADC29 (VSYS monitor) is shared with the joystick X axis.
    Reading is safe as long as SPI is not active at the same moment.
    We read it only when SPI LCD show() is not in progress.
    """
    DEADZONE = 8000  # Out of 65535 — center tolerance

    def __init__(self):
        self._x   = ADC(Pin(config.JOY_X))
        self._btn = Pin(config.JOY_BTN, Pin.IN, Pin.PULL_UP)
        self._last_btn = True
        self._last_action_time = 0

    def read_x(self):
        """Returns -1 (left), 0 (center), 1 (right)."""
        mid = 32768
        raw = self._x.read_u16()
        if raw < mid - self.DEADZONE:
            return -1
        if raw > mid + self.DEADZONE:
            return 1
        return 0

    def pop_click(self):
        now_btn = self._btn.value()
        clicked = self._last_btn and not now_btn
        self._last_btn = now_btn
        return clicked

    def get_action(self):
        """
        Returns action string or None. Debounced to 400ms.
        'left', 'right', 'click'
        """
        now = time.ticks_ms()
        if time.ticks_diff(now, self._last_action_time) < 400:
            return None
        x = self.read_x()
        if x == -1:
            self._last_action_time = now
            return 'left'
        if x == 1:
            self._last_action_time = now
            return 'right'
        if self.pop_click():
            self._last_action_time = now
            return 'click'
        return None
