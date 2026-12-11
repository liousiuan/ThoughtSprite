"""Inspect only model/effort controls and report changes while the picker is used."""

import argparse
import ctypes
import json
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.adapters.uia_detector import ReasoningEffortDetector
from src.adapters.window_detector import PACKAGE, ChatGPTWindowDetector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hwnd", type=lambda value: int(value, 0))
    parser.add_argument("--watch", type=float, default=0, metavar="SECONDS")
    parser.add_argument("--effort-id", action="append", default=[])
    parser.add_argument("--model-id", action="append", default=[])
    args = parser.parse_args()
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    detector = ChatGPTWindowDetector()
    changed = threading.Event()
    sys.coinit_flags = 0  # comtypes initializes this standalone diagnostic in the MTA.
    uia = None
    deadline = time.monotonic() + max(0, args.watch)
    previous = identity = None
    saw_target = False
    try:
        while True:
            changed.clear()
            current = detector.read(args.hwnd) if args.hwnd else detector.choose()
            if not current or not PACKAGE.fullmatch(current.package) or not current.visible:
                if identity and uia:
                    uia.close()
                identity = None
                snapshot = {"status": "no visible official ChatGPT window", "error": detector.last_error}
            else:
                saw_target = True
                if identity != (current.hwnd, current.pid):
                    identity = current.hwnd, current.pid
                    print(json.dumps({"target": asdict(current)}, ensure_ascii=True), flush=True)
                if not uia:
                    uia = ReasoningEffortDetector(changed.set, args.effort_id, args.model_id)
                try:
                    evidence = uia.read(current)
                    snapshot = {"evidence": asdict(evidence), "controls": uia.nodes, "events": uia.event_mode}
                except uia.error as error:
                    snapshot = {"status": "UIA failed", "hresult": error.hresult}
            if snapshot != previous:
                print(json.dumps(snapshot, ensure_ascii=True), flush=True)
                previous = snapshot
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return 0 if saw_target else 1
            if changed.wait(min(3.0, remaining)):
                time.sleep(0.15)
    except KeyboardInterrupt:
        return 0
    finally:
        if uia:
            uia.close()


if __name__ == "__main__":
    raise SystemExit(main())
