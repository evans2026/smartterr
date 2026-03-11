# =============================================================================
# wifi_client.py — SmartTerr WiFi + HTTP POST to aggregator
# MicroPython v1.27.0 — uses network + usocket
# =============================================================================

import network
import socket
import json
import time
import config

# WPA3 supported in MicroPython v1.27.0 on Pico W
wlan = network.WLAN(network.STA_IF)


def connect(max_wait=20):
    """
    Connect to WiFi. Returns True on success, False on timeout.
    Handles already-connected case gracefully.
    """
    if wlan.isconnected():
        return True

    wlan.active(True)
    wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)

    for _ in range(max_wait):
        status = wlan.status()
        if status == network.STAT_GOT_IP:
            print(f"[wifi] Connected: {wlan.ifconfig()[0]}")
            return True
        if status in (network.STAT_WRONG_PASSWORD,
                      network.STAT_NO_AP_FOUND,
                      network.STAT_CONNECT_FAIL):
            print(f"[wifi] Connection failed: {status}")
            return False
        time.sleep(1)

    print("[wifi] Timeout")
    return False


def post_data(payload: dict):
    """
    HTTP POST JSON payload to aggregator.
    Uses raw sockets — no requests library needed.
    Returns True on success.
    """
    if not wlan.isconnected():
        if not connect():
            return False

    body = json.dumps(payload)
    request = (
        f"POST /data HTTP/1.1\r\n"
        f"Host: {config.AGGREGATOR_HOST}:{config.AGGREGATOR_PORT}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Connection: close\r\n"
        f"\r\n"
        f"{body}"
    )

    try:
        addr = socket.getaddrinfo(config.AGGREGATOR_HOST, config.AGGREGATOR_PORT)[0][-1]
        s = socket.socket()
        s.settimeout(5)
        s.connect(addr)
        s.sendall(request.encode())
        response = s.recv(128)
        s.close()
        return b"200" in response or b"201" in response
    except Exception as e:
        print(f"[wifi] POST failed: {e}")
        return False


def build_payload(state, analytics):
    """
    Constructs the JSON payload from current system state.
    All fields use generic snake_case keys for easy DB ingestion.
    """
    return {
        "timestamp":          time.time(),
        "temp_f":             state.get('temp_f'),
        "humidity_pct":       state.get('humidity'),
        "water_fill_pct":     state.get('water_pct'),
        "soil_moisture_pct":  state.get('soil_pct'),
        "light_pct":          state.get('light_pct'),
        "sound_peak":         state.get('sound_peak'),
        "pir_count":          state.get('pir_count'),
        "vibration_score":    state.get('vibration'),
        "heat_relay_on":      state.get('heat_on'),
        "vent_open":          state.get('vent_open'),
        "flame_detected":     state.get('flame'),
        "rain_detected":      state.get('rain'),
        "alert_level":        state.get('alert_level'),
        "alert_reasons":      state.get('alert_reasons', []),
        "activity_score":     analytics.get('activity_score'),
        "tgi":                analytics.get('tgi'),
        "tgi_status":         analytics.get('tgi_status'),
        "water_depletion_rph":analytics.get('water_depletion_rph'),
        "hours_until_empty":  analytics.get('hours_until_empty'),
        "photoperiod_score":  analytics.get('photoperiod_score'),
        "temp_zscore":        analytics.get('temp_zscore'),
        "humidity_zscore":    analytics.get('humidity_zscore'),
    }
