from dataclasses import dataclass
from typing import Dict, List, Optional
import time


@dataclass
class Alarm:
    code: str
    severity: str                # "MINOR" | "MAJOR" | "CRITICAL"
    message: str
    active: bool = False
    acked: bool = False
    latched: bool = True
    ts_raised: Optional[float] = None
    ts_acked: Optional[float] = None
    ts_cleared: Optional[float] = None


class AlarmManager:
    """Alarm lifecycle: RAISE -> ACK -> CLEAR"""

    def __init__(self):
        self._alarms: Dict[str, Alarm] = {}

    def raise_alarm(self, code: str, severity: str, message: str, latched: bool = True) -> Alarm:
        if code not in self._alarms:
            self._alarms[code] = Alarm(code=code, severity=severity, message=message, latched=latched)

        a = self._alarms[code]
        a.severity = severity
        a.message = message
        a.latched = latched

        if not a.active:
            a.active = True
            a.acked = False
            a.ts_raised = time.time()
            a.ts_acked = None
            a.ts_cleared = None

        return a

    def ack_alarm(self, code: str) -> bool:
        a = self._alarms.get(code)
        if not a or not a.active:
            return False
        if not a.acked:
            a.acked = True
            a.ts_acked = time.time()
        return True

    def clear_alarm(self, code: str, condition_is_gone: bool = True) -> bool:
        a = self._alarms.get(code)
        if not a or not a.active:
            return False

        # latched alarm: ack olmadan clear yok
        if a.latched and not a.acked:
            return False

        if condition_is_gone:
            a.active = False
            a.ts_cleared = time.time()
            return True

        return False

    def active_alarms(self) -> List[Alarm]:
        return [a for a in self._alarms.values() if a.active]
    def has_active_severity(self, severity: str) -> bool:
        for a in self.active_alarms():
            if a.severity == severity:
                return True
        return False