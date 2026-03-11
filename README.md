# SmartTerr 🦎
**IoT Reptile Enclosure Monitoring & Automation System**

Full-stack environmental control system built on the 52Pi Raspberry Pi Pico WH Ultimate Kit.
Monitors temperature, humidity, water level, substrate moisture, activity, and photoperiod — 
all in real time — with automated heating and ventilation control, local displays, 
and a web dashboard accessible from any device on the network.

---

## Architecture

```
┌─────────────────────────────────────┐
│         Raspberry Pi Pico WH        │
│  MicroPython v1.27.0 / RP2040       │
│                                     │
│  Sensors → Control Loop → Display  │
│           ↓  WiFi POST (15s)        │
└─────────────────────────────────────┘
               ↓
┌─────────────────────────────────────┐
│      Linux / macOS / Windows (Flask) │
│  Receives JSON → SQLite → REST API  │
└─────────────────────────────────────┘
               ↓
┌─────────────────────────────────────┐
│     React Dashboard (Browser)       │
│  Any device on local WiFi network   │
│  Any phone, tablet, or desktop      │
└─────────────────────────────────────┘
```

## Sensors & Components Used

| Component | Role |
|---|---|
| Raspberry Pi Pico WH | Central MCU — WiFi, runs firmware |
| UPS Module (18650) | Battery-backed power continuity |
| DHT11 | Temperature + humidity (cool side) |
| Relay Module | Heating pad control (hysteresis) |
| HC-SR04 Ultrasonic | Water bowl fill level |
| SSD1306 OLED | Local HUD display (4 pages) |
| PIR Sensor | Activity detection, OLED wake |
| Flame/IR Sensor | Fire safety alert |
| LDR Light Sensor | Photoperiod tracking |
| Sound Sensor | Disturbance event logging |
| Soil Moisture Sensor | Substrate humidity measurement |
| Active Buzzer | Tiered audio alerts |
| 1.3" IPS LCD (ST7789) | Color trend charts + alert banner |
| PS2 Joystick | Manual override, page navigation |
| MPU-6050 | Vibration/knock detection |
| Rotary Encoder KY-040 | On-device threshold editing |
| 9g Micro Servo | Automated vent door |
| Slide Potentiometer | Temperature dead-band adjustment |
| RGB LEDs (×3) | Visual alert status indicators |
| Raindrop Sensor | Misting confirmation |

## Repository Structure

```
SmartTerr/
├── pico/
│   ├── config.py        # All settings — edit this only
│   ├── main.py          # Main loop — deploy to Pico root
│   ├── sensors.py       # All sensor classes
│   ├── controller.py    # Relay, servo, buzzer, LEDs, alert logic
│   ├── display.py       # OLED (SSD1306) + LCD (ST7789) drivers
│   ├── ui.py            # Rotary encoder, joystick
│   ├── analytics.py     # Z-score, TGI, activity score, depletion rate
│   └── wifi_client.py   # WiFi connection + HTTP POST
├── aggregator/
│   ├── app.py           # Flask server (Linux Mint)
│   └── export_daily.py  # Daily CSV cron export
├── dashboard/
│   └── src/
│       └── App.jsx      # React dashboard (single file)
├── docs/
│   └── smartterr.service # systemd service file
└── README.md
```

## Quick Start

### 1. Flash Pico WH
- Download MicroPython v1.27.0 for Pico W: https://micropython.org/download/RPI_PICO_W/
- Hold BOOTSEL, plug in USB, drag .uf2 onto RPI-RP2 drive
- Open Thonny IDE, connect to Pico

### 2. Configure
Edit `pico/config.py`:
```python
WIFI_SSID     = "your_network"
WIFI_PASSWORD = "your_password"
AGGREGATOR_HOST = "192.168.x.x"  # Your Linux Mint IP
```

### 3. Deploy Pico files
Copy all files from `pico/` to the Pico root via Thonny.
`main.py` runs automatically on boot.

### 4. Start aggregator (Linux Mint)
```bash
pip install flask flask-cors
python3 aggregator/app.py
```

### 5. Run dashboard
```bash
cd dashboard
npm install
npm run dev
# Open browser to http://localhost:5173
# Or access from phone: http://YOUR_LINUX_IP:5173
```

### Optional: Run aggregator as system service
```bash
sudo cp docs/smartterr.service /etc/systemd/system/smartterr@$USER.service
sudo systemctl daemon-reload
sudo systemctl enable smartterr@$USER
sudo systemctl start  smartterr@$USER
```

## Hardware Notes

### Wiring Caution — HC-SR04
The HC-SR04 ECHO pin outputs **5V logic**. The Pico GPIO is **3.3V only**.  
Add a voltage divider on the ECHO line before connecting to the Pico:

```
HC-SR04 ECHO ──── 10kΩ ──┬──── Pico GP11
                          │
                         20kΩ
                          │
                         GND
```
TRIG pin connects directly (Pico 3.3V output drives it fine).  
Power the HC-SR04 from VBUS (pin 40, 5V) not the 3.3V rail.

### Relay
Standard 5V relay modules with optocoupler input work reliably at 3.3V GPIO on the Pico WH.
Test your specific module before final installation.

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/data` | POST | Pico → aggregator data ingest |
| `/api/latest` | GET | Most recent reading |
| `/api/history?hours=24` | GET | Time-series readings |
| `/api/stats?hours=24` | GET | Summary statistics |
| `/api/events?hours=24` | GET | Alert/event log |
| `/api/export/csv?hours=24` | GET | CSV download |
| `/api/health` | GET | Server health check |

## Derived Analytics

- **Thermal Gradient Index (TGI)** — warm/cool differential, health band 10–16°F
- **Z-score anomaly detection** — rolling window, warn at ±2.5σ, critical at ±3.5σ
- **Activity Score** — weighted composite of PIR, sound, vibration events/hr
- **Water Depletion Rate** — linear regression on bowl fill %, predicts refill time
- **Photoperiod Adherence** — % of readings where light state matches schedule

## Requirements

**Pico (MicroPython v1.27.0)**
- Built-in: `dht`, `machine`, `network`, `socket`, `framebuf`, `json`
- No external libraries needed

**Aggregator (Python 3.10+)**
```
flask>=3.0
flask-cors>=4.0
```

**Dashboard**
```
react, recharts
(see dashboard/package.json)
```

---

*Built with 52Pi Pico WH Ultimate IoT Kit — Linux / Python 3.10+ / MicroPython v1.27.0*
