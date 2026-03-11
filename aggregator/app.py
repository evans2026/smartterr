"""
SmartTerr Aggregator — app.py
Linux / macOS / Windows — Python 3.10+

Receives sensor data from Pico WH, persists to SQLite,
serves REST API for React dashboard.

Setup:
    pip install flask flask-cors
    python app.py

Run as service (see smartterr.service in /docs):
    sudo systemctl enable smartterr
    sudo systemctl start smartterr
"""

import sqlite3
import json
import os
import time
import logging
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, request, jsonify
from flask_cors import CORS

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DB_PATH      = Path.home() / "reptile_logs" / "smartterr.db"
LOG_DIR      = Path.home() / "reptile_logs"
HOST         = "0.0.0.0"   # Listen on all interfaces (LAN accessible)
PORT         = 5000
DEBUG        = False        # Set True during development only

# ---------------------------------------------------------------------------
# App init
# ---------------------------------------------------------------------------

LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=str(LOG_DIR / "aggregator.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

app = Flask(__name__)
CORS(app)  # Allow React dashboard on same LAN to call API

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS readings (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                received_at          TEXT    NOT NULL,
                pico_timestamp       REAL,
                temp_f               REAL,
                humidity_pct         REAL,
                water_fill_pct       REAL,
                soil_moisture_pct    REAL,
                light_pct            REAL,
                sound_peak           REAL,
                pir_count            INTEGER,
                vibration_score      REAL,
                heat_relay_on        INTEGER,
                vent_open            INTEGER,
                flame_detected       INTEGER,
                rain_detected        INTEGER,
                alert_level          INTEGER,
                alert_reasons        TEXT,
                activity_score       REAL,
                tgi                  REAL,
                tgi_status           TEXT,
                water_depletion_rph  REAL,
                hours_until_empty    REAL,
                photoperiod_score    REAL,
                temp_zscore          REAL,
                humidity_zscore      REAL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_received_at ON readings(received_at)
        """)
        conn.commit()
    logging.info("Database initialized")


# ---------------------------------------------------------------------------
# Routes — Ingest
# ---------------------------------------------------------------------------

@app.route("/data", methods=["POST"])
def receive_data():
    """
    POST /data
    Receives JSON payload from Pico WH.
    Validates, persists to SQLite, returns 201.
    """
    payload = request.get_json(force=True, silent=True)
    if not payload:
        return jsonify({"error": "invalid JSON"}), 400

    received_at = datetime.now(timezone.utc).isoformat()

    try:
        with get_db() as conn:
            conn.execute("""
                INSERT INTO readings (
                    received_at, pico_timestamp,
                    temp_f, humidity_pct, water_fill_pct, soil_moisture_pct,
                    light_pct, sound_peak, pir_count, vibration_score,
                    heat_relay_on, vent_open, flame_detected, rain_detected,
                    alert_level, alert_reasons,
                    activity_score, tgi, tgi_status,
                    water_depletion_rph, hours_until_empty,
                    photoperiod_score, temp_zscore, humidity_zscore
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                received_at,
                payload.get("timestamp"),
                payload.get("temp_f"),
                payload.get("humidity_pct"),
                payload.get("water_fill_pct"),
                payload.get("soil_moisture_pct"),
                payload.get("light_pct"),
                payload.get("sound_peak"),
                payload.get("pir_count"),
                payload.get("vibration_score"),
                int(payload.get("heat_relay_on", False)),
                int(payload.get("vent_open", False)),
                int(payload.get("flame_detected", False)),
                int(payload.get("rain_detected", False)),
                payload.get("alert_level", 0),
                json.dumps(payload.get("alert_reasons", [])),
                payload.get("activity_score"),
                payload.get("tgi"),
                payload.get("tgi_status"),
                payload.get("water_depletion_rph"),
                payload.get("hours_until_empty"),
                payload.get("photoperiod_score"),
                payload.get("temp_zscore"),
                payload.get("humidity_zscore"),
            ))
            conn.commit()
    except Exception as e:
        logging.error(f"DB insert failed: {e}")
        return jsonify({"error": str(e)}), 500

    return jsonify({"status": "ok"}), 201


# ---------------------------------------------------------------------------
# Routes — Query
# ---------------------------------------------------------------------------

@app.route("/api/latest", methods=["GET"])
def get_latest():
    """GET /api/latest — most recent reading."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM readings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if not row:
        return jsonify({}), 200
    return jsonify(_row_to_dict(row))


@app.route("/api/history", methods=["GET"])
def get_history():
    """
    GET /api/history?hours=24&metric=temp_f
    Returns array of readings for the specified window.
    Optional metric param returns only that column + timestamp.
    """
    hours  = float(request.args.get("hours", 24))
    metric = request.args.get("metric", None)
    limit  = int(request.args.get("limit", 5000))

    cutoff = datetime.fromtimestamp(
        time.time() - hours * 3600, tz=timezone.utc
    ).isoformat()

    with get_db() as conn:
        if metric and metric in _safe_columns():
            rows = conn.execute(
                f"SELECT received_at, {metric} FROM readings "
                f"WHERE received_at >= ? ORDER BY id ASC LIMIT ?",
                (cutoff, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM readings "
                "WHERE received_at >= ? ORDER BY id ASC LIMIT ?",
                (cutoff, limit)
            ).fetchall()

    return jsonify([_row_to_dict(r) for r in rows])


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """
    GET /api/stats?hours=24
    Returns summary statistics for the window:
    min/max/avg for temp, humidity; alert counts; activity sum.
    """
    hours  = float(request.args.get("hours", 24))
    cutoff = datetime.fromtimestamp(
        time.time() - hours * 3600, tz=timezone.utc
    ).isoformat()

    with get_db() as conn:
        row = conn.execute("""
            SELECT
                COUNT(*)              AS total_readings,
                MIN(temp_f)           AS temp_min,
                MAX(temp_f)           AS temp_max,
                AVG(temp_f)           AS temp_avg,
                MIN(humidity_pct)     AS hum_min,
                MAX(humidity_pct)     AS hum_max,
                AVG(humidity_pct)     AS hum_avg,
                AVG(water_fill_pct)   AS water_avg,
                SUM(pir_count)        AS total_pir,
                SUM(activity_score)   AS total_activity,
                SUM(heat_relay_on)    AS heat_on_count,
                SUM(alert_level > 0)  AS alert_count,
                SUM(flame_detected)   AS flame_events,
                AVG(photoperiod_score) AS photoperiod_avg
            FROM readings
            WHERE received_at >= ?
        """, (cutoff,)).fetchone()

    return jsonify(dict(row))


@app.route("/api/events", methods=["GET"])
def get_events():
    """
    GET /api/events?hours=24
    Returns rows where something notable happened:
    alerts, flame, low water, high PIR activity.
    """
    hours  = float(request.args.get("hours", 24))
    cutoff = datetime.fromtimestamp(
        time.time() - hours * 3600, tz=timezone.utc
    ).isoformat()

    with get_db() as conn:
        rows = conn.execute("""
            SELECT received_at, temp_f, humidity_pct, alert_level,
                   alert_reasons, flame_detected, pir_count, activity_score
            FROM readings
            WHERE received_at >= ?
              AND (alert_level > 0 OR flame_detected = 1 OR pir_count > 5)
            ORDER BY id DESC LIMIT 200
        """, (cutoff,)).fetchall()

    return jsonify([_row_to_dict(r) for r in rows])


@app.route("/api/export/csv", methods=["GET"])
def export_csv():
    """
    GET /api/export/csv?hours=24
    Returns CSV of all readings as downloadable file.
    """
    import csv
    import io
    hours  = float(request.args.get("hours", 24))
    cutoff = datetime.fromtimestamp(
        time.time() - hours * 3600, tz=timezone.utc
    ).isoformat()

    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM readings WHERE received_at >= ? ORDER BY id ASC",
            (cutoff,)
        ).fetchall()

    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])

    from flask import Response
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition":
                 f"attachment; filename=smartterr_{hours}h.csv"}
    )


@app.route("/api/health", methods=["GET"])
def health():
    """Simple health check endpoint."""
    return jsonify({"status": "ok", "db": str(DB_PATH)})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _row_to_dict(row):
    d = dict(row)
    if d.get("alert_reasons") and isinstance(d["alert_reasons"], str):
        try:
            d["alert_reasons"] = json.loads(d["alert_reasons"])
        except Exception:
            pass
    return d


def _safe_columns():
    """Whitelist of columns allowed in dynamic queries (prevents SQL injection)."""
    return {
        "temp_f", "humidity_pct", "water_fill_pct", "soil_moisture_pct",
        "light_pct", "sound_peak", "pir_count", "vibration_score",
        "activity_score", "tgi", "photoperiod_score",
        "temp_zscore", "humidity_zscore", "heat_relay_on", "alert_level"
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()
    logging.info(f"SmartTerr aggregator starting on {HOST}:{PORT}")
    app.run(host=HOST, port=PORT, debug=DEBUG)
