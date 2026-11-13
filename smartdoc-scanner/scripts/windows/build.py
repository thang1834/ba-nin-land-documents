"""Build and verify a Windows installer and portable ZIP. Requires .NET 10, NSIS and 7-Zip."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "App/Windows/SmartDoc.App/SmartDoc.App.csproj"
VERSION = "1.0.26-preview.2"
EXE = "SmartDocScanner.exe"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_icon(dest):
    icons = ROOT / "App/macOS/Assets.xcassets/AppIcon.appiconset"
    sizes = (16, 32, 64, 128, 256)
    entries, payload = bytearray(), bytearray()
    for size in sizes:
        data = (icons / f"icon_{size}.png").read_bytes()
        offset = 6 + 16 * len(sizes) + len(payload)
        entries.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
    dest.write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + entries + payload)


def notices(assets_path, deps_path, dest):
    assets = json.loads(assets_path.read_text())
    roots = [Path(folder) for folder in assets["packageFolders"]]
    parts = []
    packages = {name: lib["path"] for name, lib in assets["libraries"].items() if lib["type"] == "package"}
    shipped = json.loads(deps_path.read_text())["libraries"]
    for name in shipped:
        if name.startswith("runtimepack."):
            package_id = name.removeprefix("runtimepack.")
            packages[package_id] = package_id.lower()
    for runtime in ("Microsoft.NETCore.App.Runtime", "Microsoft.WindowsDesktop.App.Runtime"):
        key = next(name for name in shipped if name.startswith(f"runtimepack.{runtime}.win-x64/"))
        version = tuple(int(part) for part in key.split("/")[1].split("."))
        if version < (10, 0, 13):
            raise ValueError("Publishing requires a .NET SDK containing runtime 10.0.13 or newer.")
    for name, relative in sorted(packages.items()):
        package = next(root / relative for root in roots if (root / relative).is_dir())
        spec = ElementTree.parse(next(package.glob("*.nuspec")))
        metadata = spec.find(".//{*}metadata")
        parts.extend([name, metadata.findtext("{*}copyright", ""),
                      metadata.findtext("{*}license", ""), metadata.findtext("{*}licenseUrl", "")])
        for item in sorted(package.iterdir()):
            if item.is_file() and item.name.lower().startswith(("license", "third-party-notices")):
                parts.append(item.read_text(encoding="utf-8-sig", errors="replace"))
    dest.write_text("\n".join(parts), encoding="utf-8")


def verify_windows_exe(exe):
    with exe.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("Missing Windows executable header")
        stream.seek(0x3c)
        stream.seek(struct.unpack("<I", stream.read(4))[0])
        if stream.read(6) != b"PE\0\0\x64\x86":
            raise ValueError("Expected Windows x64 executable")


def build(stage, sevenzip):
    payload = stage / "payload"
    icon = stage / "SmartDoc.ico"
    make_icon(icon)
    subprocess.run(["dotnet", "publish", str(PROJECT), "--artifacts-path", str(stage / "artifacts"),
                    "-c", "Release", "-r", "win-x64", "--self-contained", "true",
                    "-p:PublishSingleFile=true", "-p:IncludeNativeLibrariesForSelfExtract=true",
                    "-p:DebugType=None", "-p:DebugSymbols=false", f"-p:Version={VERSION}",
                    f"-p:ApplicationIcon={icon}", "-o", str(payload)], check=True)
    exe = payload / EXE
    verify_windows_exe(exe)
    if {p.name for p in payload.iterdir()} != {EXE}:
        raise ValueError("Unexpected publish files. Review dependencies before packaging.")
    ocr = ROOT / "build/windows-ocr/ocr"
    if not (ocr / "tesseract.exe").is_file():
        subprocess.run(["bash", str(ROOT / "scripts/windows/build-ocr.sh")], check=True)
    verify_windows_exe(ocr / "tesseract.exe")
    for name in ("tesseract.exe", "Licenses.txt", "tessdata/eng.traineddata", "tessdata/vie.traineddata"):
        target = payload / "ocr" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ocr / name, target)
    shutil.copyfile(ROOT / "docs/windows.vi.txt", payload / "Huong-dan.txt")
    assets = stage / "artifacts/obj/SmartDoc.App/project.assets.json"
    deps = next((stage / "artifacts/bin/SmartDoc.App").rglob("SmartDocScanner.deps.json"))
    notices(assets, deps, payload / "Third-party-notices.txt")
    out = stage / "verified"
    out.mkdir()
    prefix = f"SmartDocScanner-{VERSION}-win-x64"
    portable = out / f"{prefix}-portable.zip"
    files = {item.relative_to(payload).as_posix(): item for item in sorted(payload.rglob("*")) if item.is_file()}
    with ZipFile(portable, "w", ZIP_DEFLATED) as archive:
        for name, item in files.items():
            archive.write(item, name)
    setup = out / f"{prefix}-setup.exe"
    subprocess.run(["makensis", f"-DSETUP={setup}", f"-DPAYLOAD={payload}", f"-DRELEASE={VERSION}",
                    str(Path(__file__).with_name("installer.nsi").resolve())], check=True)
    extracted = stage / "installed"
    subprocess.run([sevenzip, "x", "-y", f"-o{extracted}", str(setup)], check=True)
    with ZipFile(portable) as archive:
        if set(archive.namelist()) != set(files):
            raise ValueError("Portable file list mismatch")
        for name, item in files.items():
            with archive.open(name) as zipped:
                digest = hashlib.file_digest(zipped, "sha256").hexdigest()
            if digest != sha256(item) or digest != sha256(extracted / name):
                raise ValueError(f"Installer/ZIP payload mismatch: {name}")
    (out / "SHA256SUMS.txt").write_text("".join(
        f"{sha256(p)}  {p.name}\n" for p in (setup, portable)), encoding="ascii")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release/windows" / VERSION)
    output = parser.parse_args().output.resolve()
    sevenzip = shutil.which("7zz") or shutil.which("7z")
    if not sevenzip:
        parser.error("Install 7-Zip for verification (7zz or 7z).")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        parser.error(f"Choose an unused directory to preserve the existing package: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".pack-") as work:
        verified = build(Path(work), sevenzip)
        verified.rename(output)
    print(output)


if __name__ == "__main__":
    main()
