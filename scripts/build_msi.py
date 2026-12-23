"""Build a per-user Windows x64 installer from the PyInstaller directory."""
import argparse
from pathlib import Path
import subprocess
import tomllib
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
UPGRADE = uuid.UUID("cc85ba8d-324e-48ae-9d35-d4557c030685")
NAME = "ThoughtSprite Desktop"


def product_xml(source, version):
    add = ET.SubElement
    wix = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
    product = add(wix, "Product", Id="*", Name=NAME, Language="1033", Version=version,
                  Manufacturer="ThoughtSprite", UpgradeCode=str(UPGRADE))
    add(product, "Package", InstallerVersion="500", Compressed="yes", InstallScope="perUser")
    add(product, "MajorUpgrade", DowngradeErrorMessage="A newer version of [ProductName] is installed.")
    add(product, "MediaTemplate", EmbedCab="yes", CompressionLevel="medium")
    add(product, "Icon", Id="app.ico", SourceFile=str(ROOT / "assets/icons/thoughtsprite.ico"))
    add(product, "Property", Id="ARPPRODUCTICON", Value="app.ico")
    feature = add(product, "Feature", Id="Desktop", Title=NAME, Level="1")
    target = add(product, "Directory", Id="TARGETDIR", Name="SourceDir")
    add(target, "Directory", Id="ProgramMenuFolder")
    local = add(target, "Directory", Id="LocalAppDataFolder")
    app = add(local, "Directory", Id="INSTALLDIR", Name="ThoughtSpriteDesktop")

    def include(folder, path):
        for item in sorted(path.iterdir()):
            relative = item.relative_to(source).as_posix()
            guid = uuid.uuid5(UPGRADE, relative.lower())
            if item.is_dir():
                include(add(folder, "Directory", Id="D"+guid.hex, Name=item.name), item)
                continue
            # Stable IDs let Windows Installer service each file across upgrades.
            cid = "C"+guid.hex
            comp = add(folder, "Component", Id=cid, Guid=str(guid), Win64="yes")
            add(feature, "ComponentRef", Id=cid)
            add(comp, "File", Id="F"+guid.hex, Source=str(item))
            add(comp, "RegistryValue", Root="HKCU", Key=r"Software\ThoughtSprite\Installer",
                Name=cid, Type="integer", Value="1", KeyPath="yes")
            if relative == "ThoughtSpriteDesktop.exe":
                add(comp, "Shortcut", Id="LaunchThoughtSprite", Directory="ProgramMenuFolder",
                    Name=NAME, Target="[INSTALLDIR]ThoughtSpriteDesktop.exe", WorkingDirectory="INSTALLDIR")
    include(app, source)
    # Remove only empty application directories during uninstall.
    main_component = next(comp for comp in app.findall("Component") if comp.find("Shortcut") is not None)
    for directory in app.iter("Directory"):
        key = directory.attrib["Id"]
        add(main_component, "RemoveFolder", Id="R"+key, Directory=key, On="uninstall")
    ET.indent(wix)
    return ET.ElementTree(wix)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wix", type=Path, required=True, help="WiX 3.14 binary directory")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    source = args.dist.resolve() / "ThoughtSpriteDesktop"
    if not (source / "ThoughtSpriteDesktop.exe").is_file() or not (source / "_internal").is_dir():
        parser.error("Build the Windows distribution first.")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    work = ROOT / "build" / "msi"
    work.mkdir(parents=True, exist_ok=True)
    spec = work / "installer.wxs"
    obj = spec.with_suffix(".wixobj")
    output = source.parent / f"ThoughtSpriteDesktop-{version}-windows-x64.msi"
    product_xml(source, version).write(spec, encoding="utf-8", xml_declaration=True)
    subprocess.run([args.wix / "candle.exe", "-nologo", "-arch", "x64", "-out", obj, spec], check=True)
    subprocess.run([args.wix / "light.exe", "-nologo", "-spdb", "-out", output, obj], check=True)
    print(output)


if __name__ == "__main__":
    main()
