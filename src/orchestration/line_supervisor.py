from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, List, Dict

# Bu importlar sende farklıysa sadece burayı düzelt:
from model.conveyor import Conveyor, ConveyorState
from model.buffer import Buffer

# AlarmManager ve EventBus sende bu pathlerde:
from control.alarm_manager import AlarmManager
from control.event_bus import EventBus


class LineState(Enum):
    INIT = auto()
    READY = auto()
    RUN = auto()
    STOP = auto()
    SAFE_STOP = auto()
    FAULT = auto()


@dataclass
class Interlocks:
    e_stop: bool = False
    door_open: bool = False


@dataclass
class LineCommands:
    start_auto: bool = False
    stop: bool = False
    reset: bool = False


class LineSupervisor:
    """
    Line-level orchestration (PLC scan like):
    - AUTO start/stop logic
    - Safety interlocks -> SAFE_STOP
    - Buffer flow control (BLOCKED)
    - Permissives + inhibit reasons (HMI/SCADA için)
    """

    def __init__(self, conveyor: Conveyor, buffer: Buffer, alarms: AlarmManager, events: Optional[EventBus] = None):
        self.conveyor = conveyor
        self.buffer = buffer
        self.alarms = alarms
        self.events = events
        self.state = LineState.INIT

        # init -> ready
        self.state = LineState.READY
        if self.events:
            self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))

    # ---------------- PERMISSIVES / INHIBIT ----------------
    def get_permissives(self, il: Interlocks) -> Dict[str, bool]:
        """
        AUTO start için "her şey yolunda mı?" kontrolleri.
        True ise OK.
        """
        # AlarmManager içine eklediğimiz fonksiyon:
        no_critical = True
        try:
            no_critical = (not self.alarms.has_active_severity("CRITICAL"))
        except Exception:
            # has_active_severity yoksa bile UI kırılmasın
            no_critical = True

        conveyor_not_blocked = (self.conveyor.state != ConveyorState.BLOCKED)

        # Buffer sınıfında is_full yoksa telemetry üzerinden yap
        try:
            buffer_not_full = (not self.buffer.is_full())
        except Exception:
            buffer_not_full = (self.buffer.telemetry.wip_count < self.buffer.telemetry.wip_limit)

        return {
            "E_STOP_NOT_ACTIVE": (not il.e_stop),
            "DOOR_CLOSED": (not il.door_open),
            "NO_CRITICAL_ALARM": no_critical,
            "BUFFER_NOT_FULL": buffer_not_full,
            "CONVEYOR_NOT_BLOCKED": conveyor_not_blocked,
        }

    def get_inhibit_reasons(self, il: Interlocks) -> List[str]:
        p = self.get_permissives(il)
        return [name for name, ok in p.items() if not ok]

    def auto_start_permitted(self, il: Interlocks) -> bool:
        p = self.get_permissives(il)
        return all(p.values())

    # ---------------- CORE PLC-LIKE TICK ----------------
    def tick(self, dt_sec: float, il: Interlocks, cmd: LineCommands):
        # 1) Safety interlocks -> SAFE_STOP
        if il.e_stop or il.door_open:
            if self.state != LineState.SAFE_STOP:
                self.state = LineState.SAFE_STOP
                self.conveyor.stop()
                # Alarm raise
                if il.e_stop:
                    self.alarms.raise_alarm("E_STOP", "CRITICAL", "Emergency stop active")
                if il.door_open:
                    self.alarms.raise_alarm("DOOR_OPEN", "MAJOR", "Safety door open")

                if self.events:
                    self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
                    self.events.emit("ALARM", "SAFETY_INTERLOCK", severity="CRITICAL",
                                     e_stop=il.e_stop, door_open=il.door_open)
            return  # SAFE_STOP'ta cycle bitir

        # 2) Reset (SAFE_STOP'tan çıkış)
        if cmd.reset:
            # reset: alarmlar resetlenir (senin AlarmManager’ın nasıl yapıyorsa)
            try:
                self.alarms.reset_all()
            except Exception:
                pass

            self.conveyor.reset()
            self.state = LineState.READY
            if self.events:
                self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
            return

        # 3) Stop komutu
        if cmd.stop:
            self.conveyor.stop()
            self.state = LineState.STOP
            if self.events:
                self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
            return

        # 4) AUTO start isteği varsa: permissives kontrol et
        if cmd.start_auto:
            if self.auto_start_permitted(il):
                if self.state != LineState.RUN:
                    self.state = LineState.RUN
                    if self.events:
                        self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
            else:
                # start inhibited ise READY’de kal
                if self.state != LineState.READY:
                    self.state = LineState.READY
                    if self.events:
                        self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
                # İstersen inhibit reasons event de bas
                if self.events:
                    self.events.emit("EVENT", "START_INHIBITED", severity="MAJOR", reasons=self.get_inhibit_reasons(il))

        # 5) RUN state: akış yönetimi (Buffer dolarsa BLOCKED)
        if self.state == LineState.RUN:
            # Buffer full -> conveyor block
            try:
                is_full = self.buffer.is_full()
            except Exception:
                is_full = (self.buffer.telemetry.wip_count >= self.buffer.telemetry.wip_limit)

            if is_full:
                self.conveyor.block("Downstream full")
                self.alarms.raise_alarm("BUFFER_FULL", "MAJOR", "Buffer reached WIP limit")
                self.state = LineState.READY  # RUN yerine READY’ye çekiyoruz (istersen RUN’da da kalabilir)
                if self.events:
                    self.events.emit("ALARM", "BUFFER_FULL", severity="MAJOR",
                                     wip=self.buffer.telemetry.wip_count, limit=self.buffer.telemetry.wip_limit)
                    self.events.emit("STATE", "LINE_STATE_CHANGED", severity=None, state=str(self.state))
                return

            # değilse conveyor çalıştır ve üret
            self.conveyor.start(speed=5.0)
            produced = self.conveyor.tick(dt_sec=dt_sec)

            # üretilen parçaları buffer'a ekle
            if produced > 0:
                self.buffer.accept_parts(produced)
                if self.events:
                    self.events.emit("EVENT", "PARTS_PRODUCED", severity=None, count=produced)

        # READY/STOP’ta conveyor çalışmasın
        if self.state in (LineState.READY, LineState.STOP):
            if self.conveyor.state == ConveyorState.RUNNING:
                self.conveyor.stop()