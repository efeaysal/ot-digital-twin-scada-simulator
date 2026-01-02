from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import time


@dataclass
class Event:
    ts: float
    category: str
    name: str
    severity: Optional[str]
    details: Dict[str, Any]


class EventBus:
    def __init__(self, max_events: int = 500, historian=None):
        self.max_events = max_events
        self._events: List[Event] = []
        self.historian = historian

    def emit(self, category: str, name: str, severity: Optional[str] = None, **details):
        ev = Event(ts=time.time(), category=category, name=name, severity=severity, details=details)
        self._events.append(ev)
        if len(self._events) > self.max_events:
            self._events = self._events[-self.max_events :]

        if self.historian is not None:
            try:
                self.historian.write_event(
                    ts=ev.ts, category=category, name=name, severity=severity, details=details
                )
            except Exception:
                pass

    def list_events(self) -> List[Event]:
        return list(self._events)