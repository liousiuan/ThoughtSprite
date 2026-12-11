"""Create a Windows one-directory distribution using the active Python environment."""

import argparse
import platform
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true", help="include the console for runtime troubleshooting")
    parser.add_argument("--zip", action="store_true", help="also archive the complete distribution directory")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "Build on Windows using the target CPU architecture.\n")
    subprocess.run([sys.executable, "-c", "import comtypes.client; comtypes.client.GetModule('UIAutomationCore.dll')"],
                   check=True, cwd=ROOT)
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "ThoughtSpriteDesktop",
               "--icon", "assets/icons/thoughtsprite.ico", "--add-data", "assets/characters:assets/characters",
               "--add-data", "assets/icons:assets/icons", "--hidden-import", "comtypes.gen.UIAutomationClient",
               "--exclude-module", "numpy", "--exclude-module", "PySide6.QtNetwork"]
    if not args.debug:
        command.append("--windowed")
    command.append("main.py")
    subprocess.run(command, check=True, cwd=ROOT)
    destination = ROOT / "dist"
    distribution = destination / "ThoughtSpriteDesktop"
    print(f"Release ({platform.machine()}): {distribution / 'ThoughtSpriteDesktop.exe'}")
    if args.zip:
        machine = {"amd64": "x64", "arm64": "arm64", "x86": "x86"}.get(platform.machine().lower(), platform.machine())
        with (ROOT / "pyproject.toml").open("rb") as project:
            version = tomllib.load(project)["project"]["version"]
        archive = shutil.make_archive(str(destination / f"ThoughtSpriteDesktop-{version}-windows-{machine}"), "zip",
                                      root_dir=destination, base_dir=distribution.name)
        print(f"Archive: {archive}")


if __name__ == "__main__":
    main()
