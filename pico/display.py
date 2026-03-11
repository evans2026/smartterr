# =============================================================================
# display.py — SmartTerr display layer
# SSD1306 OLED (I2C bus 0) + 1.3" IPS LCD ST7789 (SPI bus 0)
# =============================================================================

import time
import framebuf
from machine import Pin, I2C, SPI
import config
from controller import ALERT_OK, ALERT_WARN, ALERT_CRITICAL

# ---------------------------------------------------------------------------
# SSD1306 OLED — minimal I2C driver (no external library needed)
# 128x64 monochrome
# ---------------------------------------------------------------------------

class SSD1306:
    WIDTH  = 128
    HEIGHT = 64

    SET_CONTRAST        = 0x81
    SET_ENTIRE_ON       = 0xA4
    SET_NORM_INV        = 0xA6
    SET_DISP            = 0xAE
    SET_MEM_ADDR        = 0x20
    SET_COL_ADDR        = 0x21
    SET_PAGE_ADDR       = 0x22
    SET_DISP_START_LINE = 0x40
    SET_SEG_REMAP       = 0xA0
    SET_MUX_RATIO       = 0xA8
    SET_COM_OUT_DIR     = 0xC0
    SET_DISP_OFFSET     = 0xD3
    SET_COM_PIN_CFG     = 0xDA
    SET_DISP_CLK_DIV    = 0xD5
    SET_PRECHARGE       = 0xD9
    SET_VCOM_DESEL      = 0xDB
    SET_CHARGE_PUMP     = 0x8D

    def __init__(self):
        self._i2c = I2C(0, sda=Pin(config.I2C0_SDA),
                        scl=Pin(config.I2C0_SCL), freq=400000)
        self._addr = 0x3C
        self._buf = bytearray(self.WIDTH * self.HEIGHT // 8)
        self._fb = framebuf.FrameBuffer(self._buf, self.WIDTH, self.HEIGHT,
                                        framebuf.MONO_VLSB)
        self._init_display()

    def _cmd(self, cmd):
        self._i2c.writeto(self._addr, bytes([0x80, cmd]))

    def _init_display(self):
        for cmd in [
            self.SET_DISP,
            self.SET_MEM_ADDR, 0x00,
            self.SET_DISP_START_LINE,
            self.SET_SEG_REMAP | 0x01,
            self.SET_MUX_RATIO, self.HEIGHT - 1,
            self.SET_COM_OUT_DIR | 0x08,
            self.SET_DISP_OFFSET, 0x00,
            self.SET_COM_PIN_CFG, 0x12,
            self.SET_DISP_CLK_DIV, 0x80,
            self.SET_PRECHARGE, 0xF1,
            self.SET_VCOM_DESEL, 0x30,
            self.SET_CONTRAST, 0xFF,
            self.SET_ENTIRE_ON,
            self.SET_NORM_INV,
            self.SET_CHARGE_PUMP, 0x14,
            self.SET_DISP | 0x01,
        ]:
            self._cmd(cmd)

    def show(self):
        self._cmd(self.SET_COL_ADDR)
        self._cmd(0)
        self._cmd(self.WIDTH - 1)
        self._cmd(self.SET_PAGE_ADDR)
        self._cmd(0)
        self._cmd(self.HEIGHT // 8 - 1)
        self._i2c.writeto(self._addr, b'\x40' + self._buf)

    def fill(self, c):    self._fb.fill(c)
    def text(self, s, x, y, c=1): self._fb.text(s, x, y, c)
    def rect(self, x, y, w, h, c): self._fb.rect(x, y, w, h, c)
    def fill_rect(self, x, y, w, h, c): self._fb.fill_rect(x, y, w, h, c)
    def hline(self, x, y, w, c): self._fb.hline(x, y, w, c)


class OLEDDisplay:
    """
    High-level OLED display manager.
    Pages: 0=main, 1=water+soil, 2=activity, 3=alerts
    Wakes on PIR trigger via ui.py calling wake().
    """
    SLEEP_AFTER_S = 60

    def __init__(self):
        self._oled = SSD1306()
        self._page = 0
        self._last_activity = time.time()
        self._awake = True

    def wake(self):
        self._last_activity = time.time()
        self._awake = True

    def next_page(self):
        self._page = (self._page + 1) % 4
        self.wake()

    def tick_sleep(self):
        if time.time() - self._last_activity > self.SLEEP_AFTER_S:
            self._oled.fill(0)
            self._oled.show()
            self._awake = False

    def update(self, state):
        """
        state: dict with keys temp_f, humidity, water_pct, soil_pct,
               heat_on, vent_open, alert_level, alert_reasons,
               pir_count, sound_peak, vibration, light_pct
        """
        self.tick_sleep()
        if not self._awake:
            return

        o = self._oled
        o.fill(0)

        if self._page == 0:
            self._page_main(o, state)
        elif self._page == 1:
            self._page_water(o, state)
        elif self._page == 2:
            self._page_activity(o, state)
        elif self._page == 3:
            self._page_alerts(o, state)

        # Page indicator dots
        for i in range(4):
            x = 56 + i * 6
            if i == self._page:
                o.fill_rect(x, 61, 4, 3, 1)
            else:
                o.rect(x, 61, 4, 3, 1)

        o.show()

    def _page_main(self, o, s):
        tf = s.get('temp_f')
        hm = s.get('humidity')
        o.text("SmartTerr", 24, 0, 1)
        o.hline(0, 10, 128, 1)
        o.text(f"T: {tf:.1f}F" if tf else "T: --.-F", 0, 14, 1)
        o.text(f"H: {hm:.0f}%" if hm else "H: --%", 0, 25, 1)
        heat_str = "HEAT:ON " if s.get('heat_on') else "HEAT:OFF"
        vent_str = "VENT:O" if s.get('vent_open') else "VENT:C"
        o.text(heat_str, 0, 36, 1)
        o.text(vent_str, 72, 36, 1)
        al = s.get('alert_level', ALERT_OK)
        status = ["  OK  ", " WARN ", " CRIT "][al]
        o.fill_rect(36, 48, 56, 11, al > 0)
        o.text(status, 38, 50, 0 if al > 0 else 1)

    def _page_water(self, o, s):
        o.text("Water & Soil", 8, 0, 1)
        o.hline(0, 10, 128, 1)
        wp = s.get('water_pct')
        sp = s.get('soil_pct')
        light = s.get('light_pct', 0)
        o.text(f"Bowl: {wp}%" if wp is not None else "Bowl: --", 0, 14, 1)
        if wp is not None:
            bar_w = int(wp * 80 / 100)
            o.rect(0, 25, 80, 8, 1)
            o.fill_rect(0, 25, bar_w, 8, 1)
        o.text(f"Soil: {sp}%" if sp is not None else "Soil: --", 0, 36, 1)
        o.text(f"Light:{light}%", 0, 48, 1)

    def _page_activity(self, o, s):
        o.text("Activity", 32, 0, 1)
        o.hline(0, 10, 128, 1)
        o.text(f"PIR:  {s.get('pir_count', 0)} evt", 0, 14, 1)
        o.text(f"Snd:  {s.get('sound_peak', 0)}", 0, 25, 1)
        o.text(f"Vibe: {s.get('vibration', 0)}", 0, 36, 1)
        score = (s.get('pir_count', 0) * config.PIR_WEIGHT +
                 s.get('sound_peak', 0) * config.SOUND_WEIGHT +
                 s.get('vibration', 0) * config.VIBRATION_WEIGHT)
        o.text(f"Score:{score:.1f}", 0, 48, 1)

    def _page_alerts(self, o, s):
        o.text("Alerts", 38, 0, 1)
        o.hline(0, 10, 128, 1)
        reasons = s.get('alert_reasons', [])
        if not reasons:
            o.text("All clear", 24, 28, 1)
        else:
            for i, r in enumerate(reasons[:4]):
                o.text(r[:16], 0, 14 + i * 12, 1)


# ---------------------------------------------------------------------------
# ST7789 1.3" IPS LCD — SPI
# 240x240 color display
# Minimal driver — fills and text only (no image loading to save RAM)
# ---------------------------------------------------------------------------

class ST7789:
    """
    Minimal ST7789 SPI driver for 240x240 IPS LCD.
    Supports fill, text, and bar chart drawing.
    Uses framebuf RGB565.
    """
    WIDTH  = 240
    HEIGHT = 240

    # Colors RGB565
    BLACK  = 0x0000
    WHITE  = 0xFFFF
    RED    = 0xF800
    GREEN  = 0x07E0
    YELLOW = 0xFFE0
    CYAN   = 0x07FF
    GRAY   = 0x7BEF
    DKGRN  = 0x03E0

    def __init__(self):
        self._spi = SPI(0,
                        baudrate=40_000_000,
                        polarity=0, phase=0,
                        sck=Pin(config.SPI0_SCK),
                        mosi=Pin(config.SPI0_MOSI))
        self._cs  = Pin(config.LCD_CS,  Pin.OUT, value=1)
        self._dc  = Pin(config.LCD_DC,  Pin.OUT, value=0)
        self._rst = Pin(config.LCD_RST, Pin.OUT, value=1)
        self._buf = bytearray(self.WIDTH * self.HEIGHT * 2)
        self._fb  = framebuf.FrameBuffer(self._buf, self.WIDTH, self.HEIGHT,
                                         framebuf.RGB565)
        self._reset()
        self._init()

    def _reset(self):
        self._rst.low()
        time.sleep_ms(50)
        self._rst.high()
        time.sleep_ms(150)

    def _write_cmd(self, cmd):
        self._dc.low()
        self._cs.low()
        self._spi.write(bytes([cmd]))
        self._cs.high()

    def _write_data(self, data):
        self._dc.high()
        self._cs.low()
        self._spi.write(data)
        self._cs.high()

    def _init(self):
        for cmd, data in [
            (0x36, b'\x70'),   # MADCTL — row/col order
            (0x3A, b'\x05'),   # COLMOD — 16-bit RGB565
            (0xB2, b'\x0C\x0C\x00\x33\x33'),
            (0xB7, b'\x35'),
            (0xBB, b'\x19'),
            (0xC0, b'\x2C'),
            (0xC2, b'\x01'),
            (0xC3, b'\x12'),
            (0xC4, b'\x20'),
            (0xC6, b'\x0F'),
            (0xD0, b'\xA4\xA1'),
            (0x21, b''),        # Inversion ON
            (0x11, b''),        # Sleep out
            (0x29, b''),        # Display on
        ]:
            self._write_cmd(cmd)
            if data:
                self._write_data(data)
            time.sleep_ms(10)

    def show(self):
        self._write_cmd(0x2A)
        self._write_data(bytes([0, 0, 0, self.WIDTH - 1]))
        self._write_cmd(0x2B)
        self._write_data(bytes([0, 0, 0, self.HEIGHT - 1]))
        self._write_cmd(0x2C)
        self._write_data(self._buf)

    def fill(self, color): self._fb.fill(color)
    def text(self, s, x, y, color): self._fb.text(s, x, y, color)
    def rect(self, x, y, w, h, c): self._fb.rect(x, y, w, h, c)
    def fill_rect(self, x, y, w, h, c): self._fb.fill_rect(x, y, w, h, c)
    def hline(self, x, y, w, c): self._fb.hline(x, y, w, c)
    def vline(self, x, y, h, c): self._fb.vline(x, y, h, c)


class LCDDisplay:
    """
    High-level LCD display manager.
    Shows temp trend sparkline, key metrics, and alert banner.
    Trend history stored as circular buffer (last 60 readings).
    """
    HISTORY = 60

    def __init__(self):
        self._lcd = ST7789()
        self._temp_history = []
        self._hum_history  = []

    def push_reading(self, temp_f, humidity):
        for buf, val in [(self._temp_history, temp_f),
                         (self._hum_history,  humidity)]:
            if val is not None:
                buf.append(val)
                if len(buf) > self.HISTORY:
                    buf.pop(0)

    def update(self, state):
        d = self._lcd
        d.fill(d.BLACK)

        # Header
        d.fill_rect(0, 0, 240, 28, d.DKGRN)
        d.text("  SmartTerr Monitor", 0, 8, d.WHITE)

        # Temp & humidity
        tf = state.get('temp_f')
        hm = state.get('humidity')
        d.text(f"Temp:  {tf:.1f} F" if tf else "Temp:  --.-- F", 8, 36, d.WHITE)
        d.text(f"Humid: {hm:.0f} %" if hm else "Humid:  -- %",   8, 52, d.WHITE)

        # Status row
        heat_c = d.RED if state.get('heat_on') else d.GRAY
        vent_c = d.CYAN if state.get('vent_open') else d.GRAY
        d.text("HEAT", 8,  70, heat_c)
        d.text("VENT", 72, 70, vent_c)
        wp = state.get('water_pct')
        d.text(f"BOWL:{wp}%" if wp is not None else "BOWL:--", 136, 70, d.WHITE)

        # Sparkline — temperature trend
        d.hline(0, 90, 240, d.GRAY)
        d.text("Temp trend (60 readings)", 8, 93, d.GRAY)
        self._draw_sparkline(d, self._temp_history, 8, 105, 224, 50,
                              low=65, high=115, color=d.GREEN)

        # Sparkline — humidity trend
        d.hline(0, 162, 240, d.GRAY)
        d.text("Humidity %", 8, 165, d.GRAY)
        self._draw_sparkline(d, self._hum_history, 8, 177, 224, 40,
                              low=0, high=100, color=d.CYAN)

        # Alert banner
        al = state.get('alert_level', 0)
        reasons = state.get('alert_reasons', [])
        if al == 0:
            d.fill_rect(0, 220, 240, 20, d.DKGRN)
            d.text("  System OK", 60, 225, d.WHITE)
        elif al == 1:
            d.fill_rect(0, 220, 240, 20, d.YELLOW)
            msg = reasons[0][:24] if reasons else "WARNING"
            d.text(msg, 4, 225, d.BLACK)
        else:
            d.fill_rect(0, 220, 240, 20, d.RED)
            msg = reasons[0][:24] if reasons else "CRITICAL"
            d.text(msg, 4, 225, d.WHITE)

        d.show()

    def _draw_sparkline(self, d, history, x, y, w, h, low, high, color):
        """Draws a simple line sparkline from history list."""
        if len(history) < 2:
            return
        step = w / (len(history) - 1)
        prev_px = None
        for i, val in enumerate(history):
            norm = max(0, min(1, (val - low) / (high - low)))
            py = int(y + h - norm * h)
            px = int(x + i * step)
            if prev_px is not None:
                # Draw vertical segment connecting previous to current
                if prev_py < py:
                    d.vline(px, prev_py, py - prev_py, color)
                else:
                    d.vline(px, py, prev_py - py, color)
                d.hline(prev_px, prev_py, px - prev_px, color)
            prev_px, prev_py = px, py
