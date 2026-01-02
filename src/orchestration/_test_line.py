from model.conveyor import Conveyor
from model.buffer import Buffer
from orchestration.line_supervisor import LineSupervisor, Interlocks, LineCommands

if __name__ == "__main__":
    # Ekipmanları oluştur
    conv = Conveyor("Infeed")
    buf = Buffer("Buffer1", wip_limit=10)  # WIP=10
    sup = LineSupervisor(conv, buf)

    # Interlock inputları (başta güvenli)
    il = Interlocks(e_stop=False, door_open=False)

    # 1) INIT -> READY
    sup.tick(dt_sec=1.0, il=il, cmd=LineCommands())
    print("State:", sup.state, "WIP:", buf.telemetry.wip_count, "Conv:", conv.state)

    # 2) AUTO'yu enable et (start_auto)
    #    Önemli: 1 kere veriyoruz, supervisor auto_enabled=True olarak hatırlayacak
    sup.tick(dt_sec=1.0, il=il, cmd=LineCommands(start_auto=True))
    print("AUTO enabled -> State:", sup.state, "WIP:", buf.telemetry.wip_count, "Conv:", conv.state)

    # 3) Hatı cycle cycle çalıştır
    #    Downstream tüketimi simüle ediyoruz: her cycle buffer'dan 2 parça düş.
    for i in range(15):
        # Downstream tüketimi: ilk 5 cycle tüketme (0), sonra 5 tüket
        if i < 5:
            buf.release_parts(0)  # buffer dolsun -> BLOCKED gör
        else:
            buf.release_parts(5)  # tüketim üretime eşit -> hat tekrar RUN'a döner

        # supervisor bir cycle çalışır
        sup.tick(dt_sec=1.0, il=il, cmd=LineCommands())

        print(f"Cycle {i + 1} -> State:{sup.state} WIP:{buf.telemetry.wip_count} Conv:{conv.state}")
    # 4) Interlock testi: E-STOP
    il.e_stop = True
    sup.tick(dt_sec=1.0, il=il, cmd=LineCommands())
    print("E-STOP -> State:", sup.state, "WIP:", buf.telemetry.wip_count, "Conv:", conv.state)