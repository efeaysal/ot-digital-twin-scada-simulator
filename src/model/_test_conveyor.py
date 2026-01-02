# Bu test dosyası "tek ekipman modelinin" doğru çalıştığını hızlıca görmemizi sağlar.

# Aynı klasörde olduğumuz varsayımıyla import:
# (PyCharm'da aynı klasörden run edince çalışır)
from conveyor import Conveyor

if __name__ == "__main__":
    # 1) Konveyör nesnesi oluşturuyoruz (dijital ikiz)
    conv = Conveyor("Infeed")

    # Başlangıç state'ini yazdırıyoruz: STOPPED bekleriz
    print("Initial:", conv.state)

    # 2) Start komutu veriyoruz
    # speed=5.0 → simülasyonda "hız" anlamına gelecek
    conv.start(speed=5.0)

    # 3) 1 saniyelik cycle çalıştırıyoruz
    # tick() RUNNING ise part_count artmalı
    conv.tick(dt_sec=1.0)

    # RUNNING ve telemetry bilgilerini yazdırıyoruz
    print("Running:", conv.state, conv.telemetry)

    # 4) Downstream dolu gibi düşün: konveyörü BLOCKED yapıyoruz
    conv.block("Downstream full")

    # BLOCKED state ve reason görmeliyiz
    print("Blocked:", conv.state, conv.telemetry)

    # 5) Reset atıp tekrar STOPPED'a döndürüyoruz
    conv.reset()

    # STOPPED + reason None bekleriz
    print("Reset:", conv.state, conv.telemetry)