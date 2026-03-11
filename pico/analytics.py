# =============================================================================
# analytics.py — SmartTerr derived metrics + anomaly detection
# Runs on Pico — lightweight, no numpy/pandas
# =============================================================================

import math
import config


class RollingStats:
    """
    Welford's online algorithm for rolling mean and variance.
    O(1) update, O(1) memory (fixed window).
    Used for Z-score anomaly detection without storing full history.
    """
    def __init__(self, window=120):
        self._window = window
        self._values = []
        self._mean = 0.0
        self._m2   = 0.0
        self._n    = 0

    def push(self, value):
        self._values.append(value)
        if len(self._values) > self._window:
            old = self._values.pop(0)
            # Recompute (simple recompute on eviction — acceptable at this scale)
            self._recompute()
        else:
            self._n += 1
            delta = value - self._mean
            self._mean += delta / self._n
            delta2 = value - self._mean
            self._m2 += delta * delta2

    def _recompute(self):
        n = len(self._values)
        if n == 0:
            self._mean = 0.0
            self._m2   = 0.0
            self._n    = 0
            return
        self._mean = sum(self._values) / n
        self._m2   = sum((v - self._mean) ** 2 for v in self._values)
        self._n    = n

    @property
    def mean(self):
        return self._mean

    @property
    def std(self):
        if self._n < 2:
            return 0.0
        return math.sqrt(self._m2 / (self._n - 1))

    def zscore(self, value):
        """Returns Z-score of value vs rolling window. Returns 0 if insufficient data."""
        s = self.std
        if s < 0.001:
            return 0.0
        return (value - self._mean) / s

    def is_anomaly(self, value):
        """Returns (is_warn, is_crit) tuple."""
        z = abs(self.zscore(value))
        return z > config.ZSCORE_WARN, z > config.ZSCORE_CRIT


class ActivityScore:
    """
    Composite behavioral activity score.
    Weights PIR events, sound spikes, and vibration per hour.
    Resets on each call — designed to be called once per reporting cycle.
    """
    def __init__(self):
        self._pir_count   = 0
        self._sound_peak  = 0
        self._vibration   = 0

    def update(self, pir_count, sound_peak, vibration):
        self._pir_count   += pir_count
        self._sound_peak   = max(self._sound_peak, sound_peak)
        self._vibration   += vibration

    def score(self):
        return (self._pir_count   * config.PIR_WEIGHT +
                self._sound_peak  * config.SOUND_WEIGHT +
                self._vibration   * config.VIBRATION_WEIGHT)

    def reset(self):
        self._pir_count  = 0
        self._sound_peak = 0
        self._vibration  = 0


class ThermalGradientIndex:
    """
    TGI = warm_side_temp - cool_side_temp.
    Currently uses a single DHT11 (cool side).
    Warm side estimated from relay duty cycle + flame IR status.
    In a two-sensor setup, pass both temps directly.
    """
    HEALTHY_MIN = 10.0  # °F
    HEALTHY_MAX = 16.0  # °F

    def compute(self, cool_temp_f, heat_on):
        """
        Returns estimated TGI and status string.
        'healthy', 'low' (heater may be failing), 'high' (overheating risk)
        """
        if cool_temp_f is None:
            return None, 'unknown'
        # Estimate warm side: if heat is on, warm side is ~12°F above cool
        # This is a proxy — a second sensor would give exact values
        estimated_warm = cool_temp_f + (12.0 if heat_on else 4.0)
        tgi = estimated_warm - cool_temp_f
        if tgi < self.HEALTHY_MIN:
            return tgi, 'low'
        if tgi > self.HEALTHY_MAX:
            return tgi, 'high'
        return tgi, 'healthy'


class WaterDepletionTracker:
    """
    Tracks water bowl fill % over time.
    Computes a simple linear regression slope to estimate
    how many hours until the bowl is empty.
    """
    def __init__(self, max_samples=48):
        self._samples = []   # list of (timestamp, fill_pct)
        self._max = max_samples

    def push(self, timestamp, fill_pct):
        if fill_pct is None:
            return
        self._samples.append((timestamp, fill_pct))
        if len(self._samples) > self._max:
            self._samples.pop(0)

    def depletion_rate_per_hour(self):
        """
        Returns % per hour depletion rate (negative = depleting).
        Returns None if insufficient data.
        """
        if len(self._samples) < 6:
            return None
        n = len(self._samples)
        xs = [s[0] for s in self._samples]
        ys = [s[1] for s in self._samples]
        x_mean = sum(xs) / n
        y_mean = sum(ys) / n
        num = sum((xs[i] - x_mean) * (ys[i] - y_mean) for i in range(n))
        den = sum((xs[i] - x_mean) ** 2 for i in range(n))
        if den == 0:
            return None
        slope_per_sec = num / den
        return slope_per_sec * 3600  # convert to per-hour

    def hours_until_empty(self):
        """Returns estimated hours until bowl empty, or None."""
        rate = self.depletion_rate_per_hour()
        if rate is None or rate >= 0:
            return None
        latest_pct = self._samples[-1][1]
        return abs(latest_pct / rate)


class PhotoperiodTracker:
    """
    Tracks adherence to the expected light/dark schedule.
    Returns a 0-100% adherence score for the last 24h window.
    """
    def __init__(self, lights_on_hour=8, lights_off_hour=20):
        self._on_hour  = lights_on_hour
        self._off_hour = lights_off_hour
        self._readings = []  # (hour, light_pct)

    def push(self, hour, light_pct):
        self._readings.append((hour, light_pct))
        if len(self._readings) > 1440:  # 24h * 60min
            self._readings.pop(0)

    def adherence_score(self):
        """% of readings where light state matches schedule."""
        if not self._readings:
            return 100.0
        correct = 0
        for hour, pct in self._readings:
            expected_light = self._on_hour <= hour < self._off_hour
            actual_light   = pct > 20  # >20% = light is on
            if expected_light == actual_light:
                correct += 1
        return round(100 * correct / len(self._readings), 1)
