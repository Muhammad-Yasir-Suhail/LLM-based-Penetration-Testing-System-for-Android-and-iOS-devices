"""Real-emulator check: does snapshot save/load reset the device reliably?

    python snapshot_test.py Pixel_6_API_33 AndroGoat.apk owasp.sat.agoat [rounds]

Starts the AVD itself (close any running emulator first). Saves a snapshot on a
clean home screen, opens the app and drops a marker file, loads the snapshot, and
checks that the app process and the marker file are gone again. Repeats `rounds` times (default 3) and prints PASS/FAIL with timings.
"""
import sys
import time

from emulator_driver import Emulator


def main() -> int:
    avd, apk, pkg = sys.argv[1:4]
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    emu = Emulator(avd)
    print("starting", avd, "...")
    t0 = time.time()
    emu.start()
    print(f"booted in {time.time() - t0:.0f}s")
    ok = 0
    try:
        emu.adb.install(apk)
        emu.adb.shell("input", "keyevent", "KEYCODE_HOME", check=False)
        time.sleep(3)
        emu.save_snapshot("clean")
        print("snapshot 'clean' saved on the home screen")
        marker = "/sdcard/m3_marker"

        def pid() -> str:
            return emu.adb.shell("pidof " + pkg, check=False).strip()

        def has_marker() -> bool:
            return emu.adb.shell(f"test -e {marker} && echo yes || echo no", check=False).strip() == "yes"

        for i in range(1, rounds + 1):
            emu.adb.launch(pkg)
            time.sleep(6)
            emu.adb.shell("touch " + marker, check=False)         # state that must NOT survive the load
            pid_before, mark_before = pid(), has_marker()
            t = time.time()
            try:
                emu.load_snapshot("clean")
                took = time.time() - t
                time.sleep(2)
                pid_after, mark_after = pid(), has_marker()
                good = bool(pid_before) and mark_before and not pid_after and not mark_after
                print(f"round {i}: before: app running={bool(pid_before)} marker={mark_before} | "
                      f"after load: app running={bool(pid_after)} marker={mark_after} | "
                      f"load {took:.0f}s -> {'PASS' if good else 'FAIL'}")
                ok += good
            except Exception as e:                      # load failed or adb link lost
                print(f"round {i}: load failed: {e} -> FAIL")
    finally:
        emu.stop()
    print(f"{ok}/{rounds} rounds passed")
    return 0 if ok == rounds else 1


if __name__ == "__main__":
    sys.exit(main())