# =============================================================================
# main.py — SmartTerr main loop
# Deploy to Pico WH root as main.py — runs on boot
# MicroPython v1.27.0
# =============================================================================

import time
import config
from sensors    import DHT11Sensor, UltrasonicSensor, PIRSensor, FlameSensor
from sensors    import LightSensor, SoundSensor, SoilSensor, RaindropSensor
from sensors    import MPU6050, SlidePot
from controller import HeatRelay, VentServo, Buzzer, StatusLEDs, evaluate_alert
from display    import OLEDDisplay, LCDDisplay
from ui         import RotaryEncoder, ThresholdEditor, Joystick
from analytics  import (RollingStats, ActivityScore, ThermalGradientIndex,
                         WaterDepletionTracker, PhotoperiodTracker)
import wifi_client

# ---------------------------------------------------------------------------
# Boot
# ---------------------------------------------------------------------------

print("[boot] SmartTerr starting...")

# Sensors
dht        = DHT11Sensor()
ultrasonic = UltrasonicSensor()
pir        = PIRSensor()
flame      = FlameSensor()
ldr        = LightSensor()
sound      = SoundSensor()
soil       = SoilSensor()
rain       = RaindropSensor()
mpu        = MPU6050()
slide      = SlidePot()

# Actuators
relay  = HeatRelay()
servo  = VentServo()
buzzer = Buzzer()
leds   = StatusLEDs()

# Displays
oled = OLEDDisplay()
lcd  = LCDDisplay()

# UI
encoder    = RotaryEncoder()
thresh_ed  = ThresholdEditor(encoder)
joystick   = Joystick()

# Analytics
temp_stats     = RollingStats(config.ZSCORE_WINDOW)
hum_stats      = RollingStats(config.ZSCORE_WINDOW)
activity       = ActivityScore()
tgi_calc       = ThermalGradientIndex()
water_tracker  = WaterDepletionTracker()
photo_tracker  = PhotoperiodTracker()

# Timers
last_dht_read     = 0
last_post         = 0
last_display      = 0
last_activity_log = 0

print("[boot] Sensors and actuators initialized")

# Connect WiFi (non-blocking — system works without it)
wifi_client.connect()
print("[boot] WiFi attempt complete")

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

while True:
    now = time.time()
    loop_ms = time.ticks_ms()

    # --- 1. Read DHT11 (rate-limited internally) ---
    temp_f, humidity = dht.read()

    # --- 2. Fast sensors ---
    water_pct   = ultrasonic.fill_percent()
    pir_count   = pir.pop_count()
    flame_det   = flame.flame_detected()
    light_pct   = ldr.read_percent()
    sound_peak  = sound.read_peak()
    soil_pct    = soil.read_percent()
    rain_det    = rain.moisture_detected()
    vibration   = mpu.vibration_score()
    slide_val   = slide.read()

    # --- 3. Actuator updates ---
    relay.update(temp_f)
    servo.update(humidity)
    buzzer.tick()

    # Wake OLED on PIR trigger
    if pir_count > 0:
        oled.wake()

    # --- 4. Alert evaluation ---
    alert_level, alert_reasons = evaluate_alert(temp_f, humidity, water_pct, flame_det)
    leds.set(alert_level)

    if alert_level == 2:
        buzzer.critical()
    elif alert_level == 1:
        buzzer.warn()
    else:
        buzzer.silence()

    # --- 5. Analytics ---
    if temp_f is not None:
        temp_stats.push(temp_f)
    if humidity is not None:
        hum_stats.push(humidity)

    activity.update(pir_count, sound_peak, vibration)
    tgi, tgi_status    = tgi_calc.compute(temp_f, relay.is_on)
    water_tracker.push(now, water_pct)
    
    # Hour estimation for photoperiod (RTC not set — use modular counter)
    hour_of_day = (now // 3600) % 24
    photo_tracker.push(hour_of_day, light_pct)

    # --- 6. Build state dict (single source of truth for display + POST) ---
    state = {
        'temp_f':        temp_f,
        'humidity':      humidity,
        'water_pct':     water_pct,
        'soil_pct':      soil_pct,
        'light_pct':     light_pct,
        'sound_peak':    sound_peak,
        'pir_count':     pir_count,
        'vibration':     vibration,
        'heat_on':       relay.is_on,
        'vent_open':     servo.is_open,
        'flame':         flame_det,
        'rain':          rain_det,
        'alert_level':   alert_level,
        'alert_reasons': alert_reasons,
    }

    analytics_data = {
        'activity_score':      activity.score(),
        'tgi':                 tgi,
        'tgi_status':          tgi_status,
        'water_depletion_rph': water_tracker.depletion_rate_per_hour(),
        'hours_until_empty':   water_tracker.hours_until_empty(),
        'photoperiod_score':   photo_tracker.adherence_score(),
        'temp_zscore':         temp_stats.zscore(temp_f) if temp_f else 0,
        'humidity_zscore':     hum_stats.zscore(humidity) if humidity else 0,
    }

    # --- 7. UI tick ---
    thresh_changed = thresh_ed.tick()
    joy_action = joystick.get_action()
    if joy_action == 'right':
        oled.next_page()
    elif joy_action == 'left':
        oled.next_page()  # Same for simplicity — extend for prev_page if desired
    elif joy_action == 'click':
        buzzer.silence()

    # --- 8. Display updates ---
    if time.ticks_diff(time.ticks_ms(), last_display) > config.DISPLAY_UPDATE_S * 1000:
        combined_state = {**state, **analytics_data}
        oled.update(combined_state)
        lcd.push_reading(temp_f, humidity)
        lcd.update(combined_state)
        last_display = time.ticks_ms()

    # --- 9. WiFi POST ---
    if now - last_post >= config.POST_INTERVAL_S:
        payload = wifi_client.build_payload(state, analytics_data)
        success = wifi_client.post_data(payload)
        if not success:
            print(f"[wifi] POST failed at t={now}")
        activity.reset()  # Reset activity accumulator after each POST
        last_post = now

    # Small yield to avoid tight-looping the CPU
    time.sleep_ms(50)
