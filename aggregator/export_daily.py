#!/usr/bin/env python3
"""
export_daily.py — SmartTerr daily CSV export
Run via cron: 0 0 * * * /usr/bin/python3 ~/smartterr/aggregator/export_daily.py

Exports yesterday's readings to ~/reptile_logs/daily/YYYY-MM-DD.csv
"""

import sqlite3
import csv
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH  = Path.home() / "reptile_logs" / "smartterr.db"
OUT_DIR  = Path.home() / "reptile_logs" / "daily"
OUT_DIR.mkdir(parents=True, exist_ok=True)

yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
start     = f"{yesterday}T00:00:00+00:00"
end       = f"{yesterday}T23:59:59+00:00"
out_file  = OUT_DIR / f"{yesterday}.csv"

conn = sqlite3.connect(str(DB_PATH))
conn.row_factory = sqlite3.Row
rows = conn.execute(
    "SELECT * FROM readings WHERE received_at BETWEEN ? AND ? ORDER BY id",
    (start, end)
).fetchall()
conn.close()

if rows:
    with open(out_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])
    print(f"Exported {len(rows)} rows to {out_file}")
else:
    print(f"No data for {yesterday}")
