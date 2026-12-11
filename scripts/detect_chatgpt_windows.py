"""Report official desktop surfaces without reading window titles."""

import argparse
import ctypes
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.adapters.window_detector import ChatGPTWindowDetector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    detector = ChatGPTWindowDetector()
    windows = detector.candidates()
    print(json.dumps({"windows": [asdict(window) for window in windows], "error": detector.last_error}, indent=2))
    return 0 if windows else 1


if __name__ == "__main__":
    raise SystemExit(main())
