# =============================================================================
# SmartTerr Configuration
# Edit this file only — no other file should need changes for basic setup
# =============================================================================

# --- WiFi ---
WIFI_SSID     = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

# --- Aggregator server (your Linux Mint machine's local IP) ---
AGGREGATOR_HOST = "192.168.1.100"   # Change to your aggregator machine's local IP
AGGREGATOR_PORT = 5000
POST_INTERVAL_S = 15                # How often to POST data (seconds)

# --- Temperature control (Fahrenheit) ---
HEAT_ON_TEMP_F   = 86.0   # Relay turns ON  below this
HEAT_OFF_TEMP_F  = 92.0   # Relay turns OFF above this
TEMP_WARN_F      = 100.0  # Yellow alert threshold
TEMP_CRIT_F      = 105.0  # Red alert / buzzer threshold
TEMP_LOW_CRIT_F  = 70.0   # Red alert if too cold

# --- Humidity control (%) ---
HUMIDITY_HIGH    = 70.0   # Servo vent opens above this
HUMIDITY_LOW     = 40.0   # Alert if below this
HUMIDITY_CLOSED  = 60.0   # Servo vent closes below this

# --- Water bowl (ultrasonic, cm) ---
WATER_EMPTY_CM   = 12.0   # Distance reading = bowl empty
WATER_FULL_CM    = 3.0    # Distance reading = bowl full (min, avoids blind spot)
WATER_WARN_CM    = 9.0    # Warn when distance exceeds this

# --- DHT11 calibration offsets (tune after build) ---
TEMP_OFFSET_F    = 0.0    # Add/subtract to correct sensor bias
HUMIDITY_OFFSET  = 0.0

# --- Polling intervals (seconds) ---
DHT_POLL_S       = 2      # DHT11 minimum safe interval
SENSOR_POLL_S    = 1      # Fast sensors (PIR, sound, flame, etc.)
DISPLAY_UPDATE_S = 2

# --- Pin assignments (GP numbers) ---
# I2C bus 0 — OLED SSD1306
I2C0_SDA = 4
I2C0_SCL = 5

# I2C bus 1 — MPU6050
I2C1_SDA = 6
I2C1_SCL = 7

# SPI bus 0 — 1.3" IPS LCD
SPI0_SCK  = 18
SPI0_MOSI = 19
LCD_CS    = 17
LCD_DC    = 16
LCD_RST   = 20

# DHT11
DHT_PIN   = 15

# Relay (heating pad) — active LOW on most modules
RELAY_PIN = 14

# HC-SR04 ultrasonic
TRIG_PIN  = 10
ECHO_PIN  = 11   # Use voltage divider: ECHO -> 10kΩ -> GPIO, junction -> 20kΩ -> GND

# PIR motion
PIR_PIN   = 13

# Flame / IR sensor (digital output)
FLAME_PIN = 12

# Light sensor LDR (analog)
LDR_PIN   = 26   # ADC0

# Sound sensor (analog)
SOUND_PIN = 27   # ADC1

# Soil moisture (analog)
SOIL_PIN  = 28   # ADC2

# Buzzer
BUZZER_PIN = 22

# Servo (vent door)
SERVO_PIN  = 21

# Status LEDs
LED_GREEN  = 0
LED_YELLOW = 1
LED_RED    = 2

# Rotary encoder
ENC_CLK = 8
ENC_DT  = 9
ENC_SW  = 3

# PS2 Joystick (analog X/Y + digital button)
JOY_X   = 29   # ADC3  NOTE: shares VSYS monitor — read carefully (see sensors.py)
JOY_Y   = 26   # Share ADC0 with LDR via software mux — or wire to separate ADC if available
JOY_BTN = 23

# Slide potentiometer
SLIDE_PIN = 27  # ADC1 — time-multiplexed with sound sensor in firmware

# Raindrop sensor (digital)
RAIN_PIN  = 24

# --- Anomaly detection ---
ZSCORE_WINDOW   = 120   # Rolling window size (samples) for Z-score baseline
ZSCORE_WARN     = 2.5
ZSCORE_CRIT     = 3.5

# --- Activity score weights ---
PIR_WEIGHT      = 1.0
SOUND_WEIGHT    = 0.5
VIBRATION_WEIGHT = 0.3
