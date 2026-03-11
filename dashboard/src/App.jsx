import { useState, useEffect, useCallback } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine, AreaChart, Area
} from "recharts";

// ---------------------------------------------------------------------------
// Configuration — change AGGREGATOR_URL to your Linux Mint IP
// ---------------------------------------------------------------------------
const AGGREGATOR_URL = "http://192.168.1.100:5000"; // Change to your aggregator machine's local IP
const POLL_MS        = 10000;  // Refresh every 10 seconds

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------
const fmt1   = v => v != null ? v.toFixed(1) : "--";
const fmtPct = v => v != null ? `${Math.round(v)}%` : "--%";
const fmtHrs = v => v != null ? `${v.toFixed(1)}h` : "--";

function timeLabel(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

const ALERT_COLORS = ["#22c55e", "#eab308", "#ef4444"];
const ALERT_LABELS = ["OK", "WARN", "CRIT"];
const ALERT_BG     = ["#052e16", "#422006", "#450a0a"];

// ---------------------------------------------------------------------------
// Gauge component
// ---------------------------------------------------------------------------
function Gauge({ value, min, max, label, unit, warnAt, critAt, color = "#22c55e" }) {
  const pct    = value != null ? Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100)) : 0;
  const radius = 52;
  const circ   = Math.PI * radius;
  const stroke = value == null ? "#374151"
    : critAt && value >= critAt ? "#ef4444"
    : warnAt && value >= warnAt ? "#eab308"
    : color;

  return (
    <div className="flex flex-col items-center gap-1">
      <svg width="130" height="72" viewBox="0 0 130 72">
        <path d="M 13 65 A 52 52 0 0 1 117 65"
              fill="none" stroke="#1f2937" strokeWidth="10" strokeLinecap="round" />
        <path d="M 13 65 A 52 52 0 0 1 117 65"
              fill="none" stroke={stroke} strokeWidth="10" strokeLinecap="round"
              strokeDasharray={circ}
              strokeDashoffset={circ * (1 - pct / 100)}
              style={{ transition: "stroke-dashoffset 0.6s ease" }} />
        <text x="65" y="58" textAnchor="middle" fill="white"
              fontSize="18" fontWeight="bold" fontFamily="monospace">
          {value != null ? `${fmt1(value)}` : "--"}
        </text>
        <text x="65" y="70" textAnchor="middle" fill="#9ca3af" fontSize="9">
          {unit}
        </text>
      </svg>
      <span style={{ color: "#9ca3af", fontSize: 11 }}>{label}</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Stat card
// ---------------------------------------------------------------------------
function StatCard({ label, value, unit, color = "#e5e7eb", sub }) {
  return (
    <div style={{
      background: "#111827", border: "1px solid #1f2937",
      borderRadius: 8, padding: "12px 16px", minWidth: 100
    }}>
      <div style={{ color: "#6b7280", fontSize: 10, textTransform: "uppercase",
                    letterSpacing: "0.08em", marginBottom: 4 }}>{label}</div>
      <div style={{ color, fontSize: 22, fontWeight: 700, fontFamily: "monospace" }}>
        {value}<span style={{ fontSize: 12, color: "#6b7280", marginLeft: 3 }}>{unit}</span>
      </div>
      {sub && <div style={{ color: "#6b7280", fontSize: 10, marginTop: 2 }}>{sub}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Alert banner
// ---------------------------------------------------------------------------
function AlertBanner({ level, reasons }) {
  if (level == null) return null;
  const bg    = ALERT_BG[level]    || ALERT_BG[0];
  const color = ALERT_COLORS[level] || ALERT_COLORS[0];
  const label = ALERT_LABELS[level] || "OK";
  return (
    <div style={{
      background: bg, border: `1px solid ${color}`, borderRadius: 8,
      padding: "10px 16px", display: "flex", alignItems: "center", gap: 12
    }}>
      <span style={{
        background: color, color: "black", borderRadius: 4,
        padding: "2px 8px", fontSize: 11, fontWeight: 800
      }}>{label}</span>
      <span style={{ color, fontSize: 13 }}>
        {reasons && reasons.length > 0 ? reasons.join("  ·  ") : "All systems nominal"}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Status indicator row
// ---------------------------------------------------------------------------
function StatusRow({ heatOn, ventOpen, flame, rain }) {
  const dot = (label, active, onColor, offColor = "#374151") => (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <div style={{
        width: 10, height: 10, borderRadius: "50%",
        background: active ? onColor : offColor,
        boxShadow: active ? `0 0 6px ${onColor}` : "none",
        transition: "all 0.3s"
      }} />
      <span style={{ color: active ? onColor : "#4b5563", fontSize: 12 }}>{label}</span>
    </div>
  );
  return (
    <div style={{ display: "flex", gap: 20, flexWrap: "wrap" }}>
      {dot("HEAT ON",  heatOn,  "#ef4444")}
      {dot("VENT OPEN", ventOpen, "#06b6d4")}
      {dot("FLAME",    flame,   "#f97316")}
      {dot("MISTING",  rain,    "#818cf8")}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Sparkline chart
// ---------------------------------------------------------------------------
function TrendChart({ data, dataKey, label, color, refLines = [], unit }) {
  const trimmed = data.slice(-120); // last 120 readings displayed
  return (
    <div style={{ background: "#111827", border: "1px solid #1f2937",
                  borderRadius: 8, padding: 16 }}>
      <div style={{ color: "#9ca3af", fontSize: 11, marginBottom: 8,
                    textTransform: "uppercase", letterSpacing: "0.08em" }}>
        {label}
      </div>
      <ResponsiveContainer width="100%" height={120}>
        <AreaChart data={trimmed} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
          <defs>
            <linearGradient id={`grad-${dataKey}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%"  stopColor={color} stopOpacity={0.3} />
              <stop offset="95%" stopColor={color} stopOpacity={0}   />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
          <XAxis dataKey="time" tick={{ fill: "#4b5563", fontSize: 9 }} interval="preserveStartEnd" />
          <YAxis tick={{ fill: "#4b5563", fontSize: 9 }} />
          <Tooltip
            contentStyle={{ background: "#0f172a", border: "1px solid #1f2937",
                            fontSize: 11, color: "#e5e7eb" }}
            labelStyle={{ color: "#9ca3af" }}
            formatter={v => [`${fmt1(v)} ${unit}`, label]}
          />
          {refLines.map(r => (
            <ReferenceLine key={r.value} y={r.value}
              stroke={r.color} strokeDasharray="3 3"
              label={{ value: r.label, fill: r.color, fontSize: 9 }} />
          ))}
          <Area type="monotone" dataKey={dataKey} stroke={color}
                fill={`url(#grad-${dataKey})`} strokeWidth={1.5}
                dot={false} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Event log
// ---------------------------------------------------------------------------
function EventLog({ events }) {
  if (!events || events.length === 0) {
    return (
      <div style={{ color: "#4b5563", fontSize: 12, padding: 16 }}>
        No events in selected window
      </div>
    );
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, maxHeight: 220, overflowY: "auto" }}>
      {events.map((e, i) => {
        const al = e.alert_level || 0;
        const color = ALERT_COLORS[al];
        return (
          <div key={i} style={{
            display: "flex", gap: 10, alignItems: "center",
            padding: "6px 10px", borderRadius: 6,
            background: "#0f172a", borderLeft: `3px solid ${color}`
          }}>
            <span style={{ color: "#4b5563", fontSize: 10, minWidth: 48 }}>
              {timeLabel(e.received_at)}
            </span>
            <span style={{ color, fontSize: 10, fontWeight: 700, minWidth: 32 }}>
              {ALERT_LABELS[al]}
            </span>
            <span style={{ color: "#9ca3af", fontSize: 11 }}>
              {Array.isArray(e.alert_reasons) && e.alert_reasons.length > 0
                ? e.alert_reasons.join(" · ")
                : e.flame_detected ? "Flame detected"
                : e.pir_count > 5   ? `High activity: ${e.pir_count} PIR events`
                : "Event logged"}
            </span>
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main App
// ---------------------------------------------------------------------------
export default function SmartTerr() {
  const [latest,  setLatest]  = useState(null);
  const [history, setHistory] = useState([]);
  const [events,  setEvents]  = useState([]);
  const [stats,   setStats]   = useState(null);
  const [window,  setWindow]  = useState(24);
  const [error,   setError]   = useState(null);
  const [lastUpdate, setLastUpdate] = useState(null);

  const fetchData = useCallback(async () => {
    try {
      const [latRes, histRes, evtRes, statRes] = await Promise.all([
        fetch(`${AGGREGATOR_URL}/api/latest`),
        fetch(`${AGGREGATOR_URL}/api/history?hours=${window}&limit=500`),
        fetch(`${AGGREGATOR_URL}/api/events?hours=${window}`),
        fetch(`${AGGREGATOR_URL}/api/stats?hours=${window}`),
      ]);
      const [lat, hist, evts, st] = await Promise.all([
        latRes.json(), histRes.json(), evtRes.json(), statRes.json()
      ]);
      setLatest(lat);
      setHistory(hist.map(r => ({ ...r, time: timeLabel(r.received_at) })));
      setEvents(evts);
      setStats(st);
      setError(null);
      setLastUpdate(new Date().toLocaleTimeString());
    } catch (e) {
      setError(`Cannot reach aggregator at ${AGGREGATOR_URL} — is it running?`);
    }
  }, [window]);

  useEffect(() => {
    fetchData();
    const id = setInterval(fetchData, POLL_MS);
    return () => clearInterval(id);
  }, [fetchData]);

  const l = latest || {};

  return (
    <div style={{
      minHeight: "100vh", background: "#030712", color: "#e5e7eb",
      fontFamily: "'Inter', system-ui, sans-serif", padding: "16px 20px"
    }}>
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between",
                    alignItems: "center", marginBottom: 16 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800,
                       letterSpacing: "-0.02em", color: "#f9fafb" }}>
            🦎 SmartTerr
          </h1>
          <div style={{ color: "#4b5563", fontSize: 11, marginTop: 2 }}>
            Reptile Enclosure Monitor · {lastUpdate ? `Updated ${lastUpdate}` : "Connecting..."}
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span style={{ color: "#6b7280", fontSize: 11 }}>Window:</span>
          {[6, 24, 48].map(h => (
            <button key={h} onClick={() => setWindow(h)} style={{
              background: window === h ? "#1d4ed8" : "#111827",
              border: "1px solid #1f2937", color: window === h ? "white" : "#9ca3af",
              padding: "4px 10px", borderRadius: 6, cursor: "pointer", fontSize: 12
            }}>{h}h</button>
          ))}
        </div>
      </div>

      {/* Error */}
      {error && (
        <div style={{ background: "#450a0a", border: "1px solid #ef4444",
                      borderRadius: 8, padding: 12, marginBottom: 16,
                      color: "#fca5a5", fontSize: 13 }}>
          ⚠️ {error}
        </div>
      )}

      {/* Alert banner */}
      <div style={{ marginBottom: 16 }}>
        <AlertBanner level={l.alert_level} reasons={l.alert_reasons} />
      </div>

      {/* Gauges row */}
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginBottom: 20,
                    justifyContent: "center" }}>
        <Gauge label="Temperature" value={l.temp_f}       min={60}  max={110}
               unit="°F" warnAt={100} critAt={105} color="#f97316" />
        <Gauge label="Humidity"    value={l.humidity_pct} min={0}   max={100}
               unit="%"  warnAt={80}  critAt={90}  color="#06b6d4" />
        <Gauge label="Water Bowl"  value={l.water_fill_pct} min={0} max={100}
               unit="%" color="#818cf8" />
        <Gauge label="Soil Moisture" value={l.soil_moisture_pct} min={0} max={100}
               unit="%" color="#84cc16" />
      </div>

      {/* Status dots */}
      <div style={{ marginBottom: 16 }}>
        <StatusRow heatOn={l.heat_relay_on} ventOpen={l.vent_open}
                   flame={l.flame_detected} rain={l.rain_detected} />
      </div>

      {/* Stat cards */}
      {stats && (
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 20 }}>
          <StatCard label="Temp Range"    color="#f97316"
            value={`${fmt1(stats.temp_min)}–${fmt1(stats.temp_max)}`} unit="°F"
            sub={`avg ${fmt1(stats.temp_avg)}°F`} />
          <StatCard label="Humidity Range" color="#06b6d4"
            value={`${fmtPct(stats.hum_min)}–${fmtPct(stats.hum_max)}`} unit=""
            sub={`avg ${fmtPct(stats.hum_avg)}`} />
          <StatCard label="Activity"      color="#a78bfa"
            value={fmt1(stats.total_activity)} unit="score"
            sub={`${stats.total_pir} PIR events`} />
          <StatCard label="Alerts"        color={stats.alert_count > 0 ? "#eab308" : "#22c55e"}
            value={stats.alert_count} unit="events" />
          <StatCard label="Photoperiod"   color="#fbbf24"
            value={fmt1(stats.photoperiod_avg)} unit="%"
            sub="schedule adherence" />
          <StatCard label="Water ETD"     color="#818cf8"
            value={fmtHrs(l.hours_until_empty)} unit=""
            sub="est. time until empty" />
          <StatCard label="TGI"           color="#34d399"
            value={fmt1(l.tgi)} unit="°F"
            sub={l.tgi_status || ""} />
          <StatCard label="Readings"      color="#6b7280"
            value={stats.total_readings} unit={`/ ${window}h`} />
        </div>
      )}

      {/* Trend charts */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr",
                    gap: 16, marginBottom: 20 }}>
        <TrendChart data={history} dataKey="temp_f" label="Temperature °F"
          color="#f97316" unit="°F"
          refLines={[
            { value: 86,  color: "#3b82f6", label: "Heat ON"  },
            { value: 92,  color: "#ef4444", label: "Heat OFF" },
          ]} />
        <TrendChart data={history} dataKey="humidity_pct" label="Humidity %"
          color="#06b6d4" unit="%" />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr",
                    gap: 16, marginBottom: 20 }}>
        <TrendChart data={history} dataKey="water_fill_pct" label="Water Bowl %"
          color="#818cf8" unit="%" />
        <TrendChart data={history} dataKey="activity_score"  label="Activity Score"
          color="#a78bfa" unit="" />
      </div>

      {/* Event log */}
      <div style={{ background: "#0f172a", border: "1px solid #1f2937",
                    borderRadius: 8, padding: 16, marginBottom: 20 }}>
        <div style={{ color: "#9ca3af", fontSize: 11, marginBottom: 10,
                      textTransform: "uppercase", letterSpacing: "0.08em" }}>
          Event Log — last {window}h
        </div>
        <EventLog events={events} />
      </div>

      {/* Footer */}
      <div style={{ color: "#1f2937", fontSize: 10, textAlign: "center", paddingTop: 8 }}>
        SmartTerr · Raspberry Pi Pico WH · MicroPython v1.27.0 · Flask + SQLite · React + Recharts
      </div>
    </div>
  );
}
