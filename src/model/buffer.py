from dataclasses import dataclass

@dataclass
class BufferTelemetry:
    wip_count: int = 0
    wip_limit: int = 10  # <-- SENİN SEÇİMİN


class Buffer:
    """
    Buffer = hatta birikmeyi (WIP) temsil eder.
    Conveyor parça üretir -> buffer'a ekleriz.
    Buffer FULL olunca upstream bloklanır.
    """
    def __init__(self, name: str, wip_limit: int = 10):
        self.name = name
        self.telemetry = BufferTelemetry(wip_count=0, wip_limit=wip_limit)

    def is_full(self) -> bool:
        return self.telemetry.wip_count >= self.telemetry.wip_limit

    def accept_parts(self, n: int) -> int:
        """
        Buffer'a n adet parça kabul etmeye çalış.
        Full olursa hepsini alamaz.
        Geri dönüş: gerçekten kabul edilen parça sayısı
        """
        if n <= 0:
            return 0

        available = self.telemetry.wip_limit - self.telemetry.wip_count
        accepted = min(n, max(available, 0))
        self.telemetry.wip_count += accepted
        return accepted

    def release_parts(self, n: int) -> int:
        """
        Downstream tüketimi simüle etmek için.
        """
        if n <= 0:
            return 0
        released = min(n, self.telemetry.wip_count)
        self.telemetry.wip_count -= released
        return released