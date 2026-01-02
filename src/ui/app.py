import sys
import os
import time
import streamlit as st

# --- Python path fix: "src" altını import root yapar ---
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from model.conveyor import Conveyor
from model.buffer import Buffer
from orchestration.line_supervisor import LineSupervisor, Interlocks, LineCommands

from control.alarm_manager import AlarmManager
from control.event_bus import EventBus

from historian.sqlite_historian import SQLiteHistorian


# -------------------- UI STYLE --------------------
st.set_page_config(page_title="Defense OT Digital Twin", layout="wide")

st.markdown(
    """
<style>
.block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1200px; }
h1 { margin-bottom: 0.4rem; }
.kpi-card {
  border: 1px solid rgba(49,51,63,0.15);
  border-radius: 14px;
  padding: 14px 16px;
  background: rgba(255,255,255,0.03);
}
.kpi-title { opacity: .7; font-size: 12px; letter-spacing: .08em; }
.kpi-value { font-size: 26px; font-weight: 800; margin-top: 6px; }
.badge {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  border: 1px solid rgba(49,51,63,0.2);
  margin-top: 10px;
}
.badge-ok { background: rgba(0, 200, 0, 0.12); }
.badge-warn { background: rgba(255, 165, 0, 0.14); }
.badge-crit { background: rgba(255, 0, 0, 0.14); }
.panel {
  border: 1px solid rgba(49,51,63,0.15);
  border-radius: 12px;
  padding: 12px 12px;
  margin: 8px 0;
}
.alarm-row {
  border: 1px solid rgba(49,51,63,0.15);
  border-radius: 12px;
  padding: 10px 12px;
  margin: 8px 0;
}
.small-muted { opacity: .7; font-size: 12px; }
</style>
""",
    unsafe_allow_html=True,
)

st.title("Defense-Oriented OT Digital Twin (SCADA-like Dashboard)")


def badge(text: str, kind: str = "ok") -> str:
    cls = {"ok": "badge badge-ok", "warn": "badge badge-warn", "crit": "badge badge-crit"}.get(kind, "badge")
    return f'<span class="{cls}">{text}</span>'


def sev_kind(sev: str) -> str:
    if sev == "CRITICAL":
        return "crit"
    if sev == "MAJOR":
        return "warn"
    return "ok"


# -------------------- SESSION STATE --------------------
def get_system():
    if "sys" not in st.session_state:
        conv = Conveyor("Conveyor_Infeed")
        buf = Buffer("Buffer_Main", wip_limit=10)

        alarms = AlarmManager()

        # Historian + EventBus binding (EventBus emit -> SQLite events table)
        historian = SQLiteHistorian(db_path="data/historian.db")
        events = EventBus(historian=historian)

        sup = LineSupervisor(conv, buf, alarms=alarms, events=events)

        st.session_state.sys = {
            "conv": conv,
            "buf": buf,
            "sup": sup,
            "alarms": alarms,
            "events": events,
            "historian": historian,
            "il": Interlocks(e_stop=False, door_open=False),
            "auto_enabled": False,
            "history": {"wip": [], "throughput": [], "ts": []},
            "last_part_count": 0,
        }
    return st.session_state.sys


sysobj = get_system()
conv = sysobj["conv"]
buf = sysobj["buf"]
sup = sysobj["sup"]
alarms = sysobj["alarms"]
events = sysobj["events"]
historian = sysobj["historian"]
il = sysobj["il"]


# -------------------- SIDEBAR CONTROLS --------------------
st.sidebar.header("Controls")

il.e_stop = st.sidebar.toggle("E-STOP (Interlock)", value=il.e_stop)
il.door_open = st.sidebar.toggle("Safety Door Open (Interlock)", value=il.door_open)

sysobj["auto_enabled"] = st.sidebar.toggle("AUTO Enabled", value=sysobj["auto_enabled"])

btn_stop = st.sidebar.button("STOP")
btn_reset = st.sidebar.button("RESET")

consume_rate = st.sidebar.slider("Downstream Consumption (parts/cycle)", 0, 10, 5)
dt = st.sidebar.selectbox("Cycle Time dt (sec)", [0.5, 1.0, 2.0], index=1)

st.sidebar.divider()
run_once = st.sidebar.button("Run 1 Cycle")
run_loop = st.sidebar.toggle("Auto-Run (refresh)", value=False)

cmd = LineCommands(
    start_auto=True if sysobj["auto_enabled"] else False,
    stop=btn_stop,
    reset=btn_reset,
)


# -------------------- CORE STEP --------------------
def run_cycle():
    # downstream tüketim (istasyon parça işliyor gibi)
    buf.release_parts(consume_rate)

    # operator cmd event (SQLite'a yazılır)
    if cmd.start_auto:
        events.emit("CMD", "START_AUTO", severity=None)
    if cmd.stop:
        events.emit("CMD", "STOP", severity=None)
    if cmd.reset:
        events.emit("CMD", "RESET", severity=None)

    # supervisor tick
    sup.tick(dt_sec=dt, il=il, cmd=cmd)

    # throughput (cycle)
    last = sysobj["last_part_count"]
    now = conv.telemetry.part_count
    produced_this_cycle = max(now - last, 0)
    sysobj["last_part_count"] = now

    sysobj["history"]["wip"].append(buf.telemetry.wip_count)
    sysobj["history"]["throughput"].append(produced_this_cycle)
    sysobj["history"]["ts"].append(time.time())

    # NOTE: Telemetry DB write şimdilik kapalı (UI donmasın).
    # Telemetry'yi batch + periyot ile sonra ekleyeceğiz.


if run_once:
    run_cycle()

if run_loop:
    run_cycle()
    time.sleep(0.25)
    st.rerun()


# -------------------- STATUS CLASSIFICATION --------------------
line_state_str = str(sup.state)
conv_state_str = str(conv.state)

line_kind = "ok"
if "SAFE_STOP" in line_state_str:
    line_kind = "crit"
elif "BLOCK" in conv_state_str:
    line_kind = "warn"

wip_kind = "warn" if buf.telemetry.wip_count >= buf.telemetry.wip_limit else "ok"
auto_kind = "ok" if sysobj["auto_enabled"] else "warn"

last_tp = sysobj["history"]["throughput"][-1] if sysobj["history"]["throughput"] else 0


# -------------------- KPI CARDS --------------------
c1, c2, c3, c4 = st.columns(4)

with c1:
    st.markdown(
        f"""
<div class="kpi-card">
  <div class="kpi-title">LINE STATE</div>
  <div class="kpi-value">{sup.state}</div>
  {badge("SAFE" if line_kind=="ok" else "ATTENTION", line_kind)}
</div>
""",
        unsafe_allow_html=True,
    )

with c2:
    st.markdown(
        f"""
<div class="kpi-card">
  <div class="kpi-title">CONVEYOR</div>
  <div class="kpi-value">{conv.state}</div>
  {badge("RUN" if "RUN" in conv_state_str else "STOP/BLOCK", "warn" if "BLOCK" in conv_state_str else "ok")}
</div>
""",
        unsafe_allow_html=True,
    )

with c3:
    st.markdown(
        f"""
<div class="kpi-card">
  <div class="kpi-title">WIP (BUFFER)</div>
  <div class="kpi-value">{buf.telemetry.wip_count} / {buf.telemetry.wip_limit}</div>
  {badge("LIMIT" if wip_kind=="warn" else "OK", wip_kind)}
</div>
""",
        unsafe_allow_html=True,
    )

with c4:
    st.markdown(
        f"""
<div class="kpi-card">
  <div class="kpi-title">THROUGHPUT (CYCLE)</div>
  <div class="kpi-value">{last_tp}</div>
  {badge("AUTO" if sysobj["auto_enabled"] else "MANUAL", auto_kind)}
</div>
""",
        unsafe_allow_html=True,
    )

st.divider()


# -------------------- PERMISSIVES / INHIBIT (NEW) --------------------
st.subheader("AUTO Start Permissives / Inhibit Reasons")

try:
    perms = sup.get_permissives(il)
    reasons = sup.get_inhibit_reasons(il)
except Exception:
    perms = {}
    reasons = ["Permissives not available (LineSupervisor.get_permissives missing)"]

pL, pR = st.columns([1, 1])

with pL:
    st.markdown('<div class="panel">', unsafe_allow_html=True)
    st.markdown("### Permissives")
    if not perms:
        st.info("No permissive data.")
    else:
        for name, ok in perms.items():
            st.write(("✅ " if ok else "❌ ") + name)
    st.markdown("</div>", unsafe_allow_html=True)

with pR:
    st.markdown('<div class="panel">', unsafe_allow_html=True)
    st.markdown("### Inhibit Reasons")
    if not reasons:
        st.success("AUTO start is permitted.")
    else:
        for r in reasons:
            st.error(r)
    st.markdown("</div>", unsafe_allow_html=True)

st.divider()


# -------------------- MAIN PANELS --------------------
left, right = st.columns([1, 1])

with left:
    st.subheader("Controls Snapshot")
    st.write(
        {
            "interlocks": {"e_stop": il.e_stop, "door_open": il.door_open},
            "auto_enabled": sysobj["auto_enabled"],
            "downstream_consumption": consume_rate,
            "dt_sec": dt,
        }
    )

    st.subheader("Live Telemetry (RAM)")
    st.write(
        {
            "conveyor_speed": conv.telemetry.speed,
            "blocked_reason": conv.telemetry.blocked_reason,
            "part_count": conv.telemetry.part_count,
            "wip": buf.telemetry.wip_count,
        }
    )

with right:
    st.subheader("Trends (Last Cycles)")
    t1, t2 = st.columns(2)
    with t1:
        if len(sysobj["history"]["wip"]) > 1:
            st.line_chart({"WIP": sysobj["history"]["wip"]})
        else:
            st.info("Run a few cycles to see WIP trend.")
    with t2:
        if len(sysobj["history"]["throughput"]) > 1:
            st.line_chart({"Throughput": sysobj["history"]["throughput"]})
        else:
            st.info("Run a few cycles to see throughput trend.")

st.divider()


# -------------------- ALARMS --------------------
st.subheader("Alarms (Active)")

active = alarms.active_alarms()

if not active:
    st.success("No active alarms.")
else:
    for a in active:
        kind = sev_kind(a.severity)
        st.markdown(
            f"""
<div class="alarm-row">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <div>
      <div style="font-weight:900;font-size:14px;">
        {a.code} {badge(a.severity, kind)}
      </div>
      <div style="opacity:.85;font-size:13px;margin-top:4px;">
        {a.message}
      </div>
    </div>
    <div style="text-align:right;">
      <div class="small-muted">ACK</div>
      <div style="font-weight:900;font-size:18px;">{"✅" if a.acked else "❌"}</div>
    </div>
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

        colA, colB = st.columns([1, 6])
        with colA:
            if st.button("ACK", key=f"ack_{a.code}"):
                ok = alarms.ack_alarm(a.code)
                if ok:
                    events.emit("ALARM", "ALARM_ACKED", severity=a.severity, code=a.code)
                st.rerun()
        with colB:
            st.caption("ACK = operatör alarmı gördü. Sorunu çözmez; kayıt/izlenebilirlik sağlar.")

st.divider()


# -------------------- EVENTS (RAM) --------------------
st.subheader("Recent Events (RAM)")
ram_events = events.list_events()[-12:]
if not ram_events:
    st.info("No events yet. Run at least 1 cycle.")
else:
    for ev in reversed(ram_events):
        sev = ev.severity or ""
        k = sev_kind(sev) if sev else "ok"
        st.markdown(f"{badge(ev.category,'ok')} {badge(sev,k) if sev else ''} **{ev.name}** — {ev.details}")

# -------------------- EVENTS (SQLite) --------------------
st.subheader("Event Feed (SQLite Historian)")
db_events = historian.fetch_last_events(limit=20)
if not db_events:
    st.info("SQLite has no events yet. Run 1 cycle to generate logs.")
else:
    for ev in db_events:
        sev = ev["severity"] or ""
        k = sev_kind(sev) if sev else "ok"
        st.markdown(f"{badge(ev['category'],'ok')} {badge(sev,k) if sev else ''} **{ev['name']}** — {ev['details']}")