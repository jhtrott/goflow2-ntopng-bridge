"""Supervise GoFlow2 and the adapter with a direct stdout pipe."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    stopping = False

    def request_stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)

    adapter_path = str(Path(__file__).with_name("goflow2_ntopng_adapter.py"))
    collector = subprocess.Popen([
        "goflow2", "-listen=netflow://:2055", "-format=json",
        "-transport=file", "-addr=127.0.0.1:8080",
    ], stdout=subprocess.PIPE)

    adapter = None
    try:
        try:
            adapter = subprocess.Popen([
                sys.executable, "-u", adapter_path, "--bind", "tcp://0.0.0.0:1235",
                "--source-id", os.environ.get("ZMQ_SOURCE_ID", "1"),
            ], stdin=collector.stdout)
        finally:
            # Only the adapter should hold the downstream end of this pipe.
            collector.stdout.close()

        while not stopping:
            for name, process in (("GoFlow2", collector), ("Adapter", adapter)):
                status = process.poll()
                if status is not None:
                    print(f"{name} exited unexpectedly ({status})", file=sys.stderr, flush=True)
                    return 1
            time.sleep(0.2)
        return 0
    finally:
        # GoFlow2 exits first, allowing the adapter to drain to EOF.
        for index, process in enumerate((collector, adapter)):
            if process is None or process.poll() is not None:
                continue
            if index == 0:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
