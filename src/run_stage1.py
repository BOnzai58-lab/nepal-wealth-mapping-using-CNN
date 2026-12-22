"""Train Stage 1, then write its report. Everything printed is also saved to outputs/stage1/training.log.

    python src/run_stage1.py        # run again after an interruption: it continues from the last full epoch
"""
import ctypes
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent
OUT = SRC.parent / "outputs" / "stage1"


def run(log, *args) -> int:
    p = subprocess.Popen([sys.executable, "-u", "-W", "ignore", *map(str, args)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        print(line, end="", flush=True)
        log.write(line)
        log.flush()
    return p.wait()


def main() -> int:
    if sys.platform == "win32":  # keep Windows from sleeping while this process runs
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    OUT.mkdir(parents=True, exist_ok=True)
    resume = ["--resume"] if (OUT / "last.pt").exists() else []
    with open(OUT / "training.log", "a", encoding="utf-8") as log:
        log.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} {'resumed' if resume else 'started'}\n")
        return (run(log, SRC / "train_stage1.py", "--out", OUT, *sys.argv[1:], *resume)
                or run(log, SRC / "report_stage1.py", "--out", OUT))


if __name__ == "__main__":
    sys.exit(main())
