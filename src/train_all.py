"""Train the whole model without supervision: Stage 1, cluster data, Stage 2, reports.

    python src/train_all.py

Finished steps are skipped and failed steps are retried, so it is always safe to run this again.
If Stage 1 is already training in another window, this waits for it. If the DHS files are missing,
it stops after Stage 1 and says so. Everything printed is saved to outputs/train_all.log.
"""
import ctypes
import subprocess
import sys
import time
from datetime import datetime

import config as C

SRC = C.ROOT / "src"
TRIES, WAIT_S = 5, 60


def say(text: str):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}"
    print(line, flush=True)
    with open(C.OUT / "train_all.log", "a", encoding="utf-8") as log:
        log.write(line + "\n")


def run(*args) -> int:
    p = subprocess.Popen([sys.executable, "-u", "-W", "ignore", SRC / args[0], *args[1:]], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    with open(C.OUT / "train_all.log", "a", encoding="utf-8") as log:
        for line in p.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
    return p.wait()


def step(name: str, *args):
    """Run one script, retrying: training and downloads continue from where they stopped."""
    for i in range(1, TRIES + 1):
        say(f"{name}: try {i} of {TRIES}")
        code = run(*args)
        if code == 0:
            return
        say(f"{name}: failed with exit code {code}")
        if i < TRIES:
            time.sleep(WAIT_S)
    say(f"STOPPED: {name} failed {TRIES} times. The error is above and in outputs/train_all.log")
    sys.exit(1)


def stage1_running() -> bool:
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                          "Where-Object { $_.CommandLine -match 'run_stage1|train_stage1' }).Count"],
                         capture_output=True, text=True, check=True).stdout
    return int(out) > 0


def main():
    C.OUT.mkdir(exist_ok=True)
    if sys.platform == "win32":  # keep Windows from sleeping while this process runs
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)

    if stage1_running():
        say("Stage 1 is already training in another window. Waiting for it to finish.")
        while stage1_running():
            time.sleep(30)
    if all((C.OUT / "stage1" / f).exists() for f in ("best.pt", "report.md")):
        say("Stage 1: already finished")
    else:
        step("Stage 1", "run_stage1.py")

    missing = [str(p) for p in (C.DHS_GPS_SHP, C.DHS_HR_DTA) if not p.exists()]
    if missing:
        say("STOPPED before Stage 2. These DHS files are missing:\n  " + "\n  ".join(missing)
            + "\nPut them there and run this script again.")
        return
    if all((C.OUT / "stage2" / f).exists() for f in ("final.pt", "report.md")):
        say("Stage 2: already finished. Rename outputs/stage2 to train it again.")
        return
    step("Cluster tiles", "download_tiles.py", "clusters")
    for name in ("s01_dhs_clusters", "s03_roads", "s04_migration", "s05_build_table"):
        step(name, f"{name}.py")
    step("Stage 2", "train_stage2.py")
    say("ALL DONE. Results: outputs/stage1/report.md and outputs/stage2/report.md")


if __name__ == "__main__":
    main()
