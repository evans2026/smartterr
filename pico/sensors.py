# =============================================================================
# sensors.py — SmartTerr sensor abstraction layer
# MicroPython v1.27.0 / Raspberry Pi Pico WH
# =============================================================================

import dht
import time
import math
from machine import Pin, ADC, I2C, PWM
import config

# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def celsius_to_f(c):
    return c * 9 / 5 + 32

def median_of(values):
    s = sorted(values)
    n = len(s)
    return s[n // 2] if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2


# ---------------------------------------------------------------------------
# DHT11 — Temperature & Humidity
# ---------------------------------------------------------------------------

class DHT11Sensor:
    """
    Wraps MicroPython built-in dht.DHT11.
    Applies calibration offsets from config.
    Min safe poll interval: 2 seconds.
    """
    def __init__(self):
        self._sensor = dht.DHT11(Pin(config.DHT_PIN))
        self._last_temp_f = None
        self._last_humidity = None
        self._last_read = 0

    def read(self):
        """Returns (temp_f, humidity_pct) or (None, None) on error."""
        now = time.time()
        if now - self._last_read < config.DHT_POLL_S:
            return self._last_temp_f, self._last_humidity
        try:
            self._sensor.measure()
            temp_c = self._sensor.temperature()
            humidity = self._sensor.humidity()
            self._last_temp_f = celsius_to_f(temp_c) + config.TEMP_OFFSET_F
            self._last_humidity = humidity + config.HUMIDITY_OFFSET
            self._last_read = now
        except OSError:
            pass  # sensor not ready — return last known value
        return self._last_temp_f, self._last_humidity


# ---------------------------------------------------------------------------
# HC-SR04 — Ultrasonic distance (water bowl level)
# IMPORTANT: ECHO pin MUST have voltage divider (10kΩ + 20kΩ) before GPIO
# ---------------------------------------------------------------------------

class UltrasonicSensor:
    """
    Returns distance in cm using pulse-echo timing.
    Applies median filter over 5 readings to reject water-surface reflections.
    Minimum reliable range: ~3cm (avoid blind spot).
    """
    SPEED_OF_SOUND_CM_US = 0.0343  # cm per microsecond at ~20°C

    def __init__(self):
        self._trig = Pin(config.TRIG_PIN, Pin.OUT)
        self._echo = Pin(config.ECHO_PIN, Pin.IN)
        self._trig.low()

    def _single_read(self):
        self._trig.high()
        time.sleep_us(10)
        self._trig.low()

        timeout = 30000  # ~5m max range timeout
        count = 0
        while self._echo.value() == 0:
            count += 1
            if count > timeout:
                return None
        start = time.ticks_us()

        count = 0
        while self._echo.value() == 1:
            count += 1
            if count > timeout:
                return None
        end = time.ticks_us()

        duration = time.ticks_diff(end, start)
        return (duration * self.SPEED_OF_SOUND_CM_US) / 2

    def read_cm(self, samples=5):
        """Returns median distance in cm, or None on repeated failure."""
        readings = []
        for _ in range(samples):
            r = self._single_read()
            if r is not None and r >= config.WATER_FULL_CM:
                readings.append(r)
            time.sleep_ms(30)
        return median_of(readings) if len(readings) >= 3 else None

    def fill_percent(self):
        """0% = empty, 100% = full. Returns None if sensor unreadable."""
        d = self.read_cm()
        if d is None:
            return None
        d = max(config.WATER_FULL_CM, min(config.WATER_EMPTY_CM, d))
        return round(100 * (1 - (d - config.WATER_FULL_CM) /
                            (config.WATER_EMPTY_CM - config.WATER_FULL_CM)))


# ---------------------------------------------------------------------------
# PIR — Motion detection
# ---------------------------------------------------------------------------

class PIRSensor:
    """
    Interrupt-driven PIR. Records trigger count and last trigger timestamp.
    """
    def __init__(self):
        self._pin = Pin(config.PIR_PIN, Pin.IN, Pin.PULL_DOWN)
        self.trigger_count = 0
        self.last_trigger_ts = None
        self._pin.irq(trigger=Pin.IRQ_RISING, handler=self._handler)

    def _handler(self, pin):
        self.trigger_count += 1
        self.last_trigger_ts = time.time()

    def pop_count(self):
        """Returns and resets the trigger count since last call."""
        count = self.trigger_count
        self.trigger_count = 0
        return count


# ---------------------------------------------------------------------------
# Flame / IR sensor — fire safety
# ---------------------------------------------------------------------------

class FlameSensor:
    """
    KY-026 digital output: LOW = flame/IR detected, HIGH = clear.
    Used as fire safety alert — detects open flame inside enclosure.
    NOT suitable for measuring basking surface temperature.
    """
    def __init__(self):
        self._pin = Pin(config.FLAME_PIN, Pin.IN, Pin.PULL_UP)

    def flame_detected(self):
        return self._pin.value() == 0


# ---------------------------------------------------------------------------
# LDR — Light level (photoperiod tracking)
# ---------------------------------------------------------------------------

class LightSensor:
    """
    ADC read on GP26. Returns 0–100% relative brightness.
    Higher ADC = more resistance = darker (voltage divider orientation).
    Adjust inversion if your LDR wiring differs.
    """
    def __init__(self):
        self._adc = ADC(Pin(config.LDR_PIN))

    def read_percent(self):
        raw = self._adc.read_u16()
        return round((1 - raw / 65535) * 100)


# ---------------------------------------------------------------------------
# Sound sensor — analog amplitude
# ---------------------------------------------------------------------------

class SoundSensor:
    """
    Analog microphone module. Returns 0–100 amplitude score.
    Samples rapidly and returns peak value to catch transients.
    NOTE: Shares ADC1 (GP27) with slide pot — firmware time-multiplexes.
    """
    def __init__(self):
        self._adc = ADC(Pin(config.SOUND_PIN))

    def read_peak(self, samples=20):
        peak = 0
        for _ in range(samples):
            v = self._adc.read_u16()
            if v > peak:
                peak = v
            time.sleep_us(500)
        return round((peak / 65535) * 100)


# ---------------------------------------------------------------------------
# Soil moisture — substrate humidity
# ---------------------------------------------------------------------------

class SoilSensor:
    """
    Capacitive or resistive soil sensor on ADC2 (GP28).
    Returns 0% = bone dry, 100% = saturated.
    Calibrate DRY_VAL and WET_VAL for your specific sensor.
    """
    DRY_VAL = 50000   # ADC reading in air (adjust during calibration)
    WET_VAL  = 15000  # ADC reading in water (adjust during calibration)

    def __init__(self):
        self._adc = ADC(Pin(config.SOIL_PIN))

    def read_percent(self):
        raw = self._adc.read_u16()
        pct = (self.DRY_VAL - raw) / (self.DRY_VAL - self.WET_VAL) * 100
        return round(max(0, min(100, pct)))


# ---------------------------------------------------------------------------
# Raindrop sensor — misting confirmation
# ---------------------------------------------------------------------------

class RaindropSensor:
    """
    Digital output: LOW = moisture detected, HIGH = dry.
    Mounted inside enclosure — confirms misting spray landed.
    """
    def __init__(self):
        self._pin = Pin(config.RAIN_PIN, Pin.IN, Pin.PULL_UP)

    def moisture_detected(self):
        return self._pin.value() == 0


# ---------------------------------------------------------------------------
# MPU-6050 — Vibration / knock detection (I2C bus 1)
# ---------------------------------------------------------------------------

class MPU6050:
    """
    Basic I2C driver for MPU-6050 accelerometer/gyroscope.
    Computes a vibration magnitude score from accelerometer deltas.
    No external library required — raw register reads.
    """
    ADDR    = 0x68
    PWR_REG = 0x6B
    ACCEL_X = 0x3B

    def __init__(self):
        self._i2c = I2C(1, sda=Pin(config.I2C1_SDA),
                        scl=Pin(config.I2C1_SCL), freq=400000)
        # Wake up MPU6050
        self._i2c.writeto_mem(self.ADDR, self.PWR_REG, b'\x00')
        time.sleep_ms(100)
        self._last_ax = 0
        self._last_ay = 0
        self._last_az = 0

    def _read_word(self, reg):
        data = self._i2c.readfrom_mem(self.ADDR, reg, 2)
        val = (data[0] << 8) | data[1]
        return val - 65536 if val > 32767 else val

    def read_accel(self):
        """Returns (ax, ay, az) in raw units (±32768 = ±2g default)."""
        ax = self._read_word(self.ACCEL_X)
        ay = self._read_word(self.ACCEL_X + 2)
        az = self._read_word(self.ACCEL_X + 4)
        return ax, ay, az

    def vibration_score(self):
        """
        Delta magnitude vs last reading.
        0 = still, higher = more movement/vibration.
        Useful for knock/activity detection without ML.
        """
        ax, ay, az = self.read_accel()
        score = math.sqrt(
            (ax - self._last_ax) ** 2 +
            (ay - self._last_ay) ** 2 +
            (az - self._last_az) ** 2
        )
        self._last_ax, self._last_ay, self._last_az = ax, ay, az
        return round(score / 100)  # Scale to reasonable units


# ---------------------------------------------------------------------------
# Slide Potentiometer — set-point offset
# ADC1 (GP27), time-multiplexed with sound sensor
# ---------------------------------------------------------------------------

class SlidePot:
    """
    Returns 0.0 – 1.0 (full left to full right).
    Used to adjust temperature dead-band width at runtime.
    """
    def __init__(self):
        self._adc = ADC(Pin(config.SLIDE_PIN))

    def read(self):
        return self._adc.read_u16() / 65535
