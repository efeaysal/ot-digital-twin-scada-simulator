# Enum: sabit durum isimleri tanımlamak için (PLC'deki "state" gibi)
from enum import Enum, auto

# dataclass: sadece veri taşıyan sınıfları kısa ve temiz yazdırır (telemetry için ideal)
from dataclasses import dataclass

# Optional: bir değişkenin None olabileceğini belirtir
from typing import Optional


class ConveyorState(Enum):
    # STOPPED: Konveyör durmuş (motor enerjisiz / hız 0)
    STOPPED = auto()

    # RUNNING: Konveyör çalışıyor (hız > 0, parça akışı var)
    RUNNING = auto()

    # BLOCKED: Konveyör çalışamıyor çünkü downstream dolu/engel var (arıza değil, blokaj)
    BLOCKED = auto()

    # FAULT: Arıza durumunda (jam, motor fault, sensor fault gibi)
    FAULT = auto()


@dataclass
class ConveyorTelemetry:
    """
    Telemetry = ekipmandan "ölçülen/izlenen" veriler.
    SCADA ekranda görmek istediğin değerler bunlar.
    """
    speed: float = 0.0             # Konveyör hızı (simülasyonda bir sayı)
    part_count: int = 0            # Geçen parça sayısı (üretim sayacı gibi)
    blocked_reason: Optional[str] = None  # Neden blocked/fault oldu? (log/ekran için)


class Conveyor:
    """
    Conveyor sınıfı = tek bir ekipmanın (konveyörün) yazılımsal dijital ikizi.
    PLC mantığıyla:
      - state (durum)
      - commands (komutlar)
      - telemetry (izleme)
    ayrımını yapıyoruz.
    """

    def __init__(self, name: str):
        self.name = name                      # Konveyör ismi (Infeed vb.)
        self.state = ConveyorState.STOPPED    # Başlangıç durumu STOPPED
        self.telemetry = ConveyorTelemetry()  # Telemetry verilerini tutan nesne

    # ----- Commands (PLC-style) -----
    def start(self, speed: float):
        """
        PLC'de "start coil" gibi düşün.
        Eğer konveyör FAULT veya BLOCKED ise start'a izin vermiyoruz.
        """
        if self.state in (ConveyorState.FAULT, ConveyorState.BLOCKED):
            return False  # start reddedildi (permissive yok)

        self.telemetry.speed = speed          # hız set edilir
        self.state = ConveyorState.RUNNING    # state RUNNING'e geçer
        return True                           # start başarılı

    def stop(self):
        """
        PLC'de "stop" gibi.
        Konveyörü durdur: hız 0, state STOPPED.
        """
        self.telemetry.speed = 0.0
        self.state = ConveyorState.STOPPED

    def block(self, reason: str):
        """
        BLOCKED = downstream dolu, akış durmalı (arıza değil).
        Örn: Buffer FULL, sonraki istasyon bekliyor vs.
        """
        self.telemetry.speed = 0.0
        self.telemetry.blocked_reason = reason
        self.state = ConveyorState.BLOCKED

    def fault(self, reason: str):
        """
        FAULT = arıza. (jam, sensor fault vb.)
        Çoğu sistemde FAULT sonrası reset gerekir.
        """
        self.telemetry.speed = 0.0
        self.telemetry.blocked_reason = reason
        self.state = ConveyorState.FAULT

    def reset(self):
        """
        Reset = arıza/blokaj açıklamasını temizle ve STOPPED'a dön.
        (Gerçek hayatta reset koşulları permissive'e bağlanır.)
        """
        self.telemetry.blocked_reason = None
        self.state = ConveyorState.STOPPED

    # ----- Simulation cycle -----
    def tick(self, dt_sec: float):
        """
        tick() = OT dünyasında "scan/cycle" gibi düşün.
        Her çağrıldığında sistem 1 çevrim ilerler.

        dt_sec: simüle edilen zaman adımı (saniye).
        Burada çok basit bir üretim modeli var:
          part_count += speed * dt
        """
        if self.state == ConveyorState.RUNNING:
            # speed * time → kaç parça geçtiğini simüle ediyoruz (basit model)
            produced = int(self.telemetry.speed * dt_sec)

            # negatif olmasın diye garanti
            self.telemetry.part_count += max(produced, 0)