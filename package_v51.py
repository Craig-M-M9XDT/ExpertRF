"""Build, extract, verify and smoke-test a native v5.1 series release archive."""
from hashlib import sha256
from pathlib import Path
import os
import platform
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import zipfile

from app_version import VERSION

NAME = f"M9XDT-AmpSuite-v{VERSION}"
DOCS = ("README.md", f"START-HERE-{VERSION}.md", f"RELEASE-{VERSION}.md", "LICENSE")


def run(*args, timeout=900):
    print("+", *map(str, args), flush=True)
    subprocess.run([str(arg) for arg in args], check=True, timeout=timeout)


def verify_windows(exe):
    import pefile
    pe = pefile.PE(str(exe))
    assert pe.FILE_HEADER.Machine == 0x8664, "Not Windows x64"
    ico = Path("assets/AmpSuite.ico").read_bytes()
    count = struct.unpack_from("<H", ico, 4)[0]
    assert count == 7
    entries = [struct.unpack_from("<II", ico, 6+i*16+8) for i in range(count)]
    expected = {ico[o:o+s] for s,o in entries}
    icon = next(e for e in pe.DIRECTORY_ENTRY_RESOURCE.entries if e.id == 3)
    actual = {pe.get_data(lang.data.struct.OffsetToData, lang.data.struct.Size)
              for e in icon.directory.entries for lang in e.directory.entries}
    assert expected.issubset(actual), "Missing executable icon resources"


def verify_linux(exe):
    with exe.open("rb") as f:
        header = f.read(64)
    assert header[:6] == b"\x7fELF\x02\x01"
    assert struct.unpack_from("<H", header, 18)[0] == 62, "Not Linux x64"
    assert os.access(exe, os.X_OK)


def verify_mac(app, arch):
    plist = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert plist["CFBundleShortVersionString"] == VERSION
    assert plist["CFBundleIdentifier"] == "org.m9xdt.ampsuite"
    icon = app / "Contents/Resources" / plist["CFBundleIconFile"]
    assert icon.is_file()
    exe = app / "Contents/MacOS" / plist["CFBundleExecutable"]
    assert subprocess.check_output(["lipo", "-archs", str(exe)], text=True).strip() == arch
    run("codesign", "--verify", "--deep", "--strict", str(app), timeout=120)
    return exe


def main():
    assert VERSION == "5.1.1"
    machine = platform.machine().lower()
    win = sys.platform == "win32"
    mac = sys.platform == "darwin"
    linux = sys.platform.startswith("linux")
    assert win or mac or linux
    assert machine in ("amd64", "x86_64", "arm64", "aarch64")
    assert sys.maxsize > 2**32
    assert mac or machine in ("amd64", "x86_64")
    arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    label = "Windows-x64" if win else "macOS-arm64" if mac and arch == "arm64" else "macOS-x64" if mac else "Linux-x64"
    if len(sys.argv) != 2 or sys.argv[1] != label:
        raise SystemExit(f"Unexpected runner architecture: {label}; expected {sys.argv[1:]}")
    sep = ";" if win else ":"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--onedir" if mac else "--onefile", "--name", NAME,
            "--hidden-import", "PIL.WebPImagePlugin",
            "--hidden-import", "PIL._tkinter_finder",
            "--hidden-import", "PIL._imagingtk",
            "--add-data", "assets"+sep+"assets",
            "--add-data", "firmware_index.json"+sep+"."]
    if win:
        args += ["--windowed", "--icon", "assets/AmpSuite.ico"]
    if mac:
        from PIL import Image
        with Image.open("assets/AmpSuite.png") as image:
            image.save("assets/AmpSuite.icns")
        args += ["--windowed", "--icon", "assets/AmpSuite.icns",
                 "--target-arch", arch, "--osx-bundle-identifier", "org.m9xdt.ampsuite"]
    run(*args, "spe_firmware_editor.py")
    package = Path("release-package")
    out = Path("out")
    extracted = Path("release-extracted")
    for p in (package, out, extracted):
        p.mkdir()
    for name in DOCS:
        shutil.copy2(name, package / name)
    (package / "BUILD-INFO.txt").write_text(
        f"AmpSuite {VERSION}\nTarget: {label}\nSource: {os.environ.get('GITHUB_SHA', 'local')}\n"
        f"Build OS: {platform.platform()}\n", encoding="utf-8")
    if mac:
        app = Path("dist") / f"{NAME}.app"
        path = app / "Contents/Info.plist"
        plist = plistlib.loads(path.read_bytes())
        plist["CFBundleShortVersionString"] = VERSION
        plist["CFBundleVersion"] = VERSION
        path.write_bytes(plistlib.dumps(plist))
        # Re-sign the outer bundle after the metadata edit; PyInstaller signs
        # the embedded native code. This is ad-hoc, not Developer ID signing.
        run("codesign", "--force", "--sign", "-", str(app), timeout=120)
        verify_mac(app, arch)
        shutil.copytree(app, package / app.name, symlinks=True)
        archive = out / f"{NAME}-{label}.zip"
        run("ditto", "-c", "-k", "--sequesterRsrc", str(package), str(archive))
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
        run("ditto", "-x", "-k", str(archive), str(extracted))
        exe = verify_mac(extracted / app.name, arch)
    else:
        exe_name = NAME + (".exe" if win else "")
        shutil.copy2(Path("dist") / exe_name, package / exe_name)
        shutil.copy2(Path("assets") / ("AmpSuite.ico" if win else "AmpSuite.png"),
                     package)
        if win:
            archive = out / f"{NAME}-{label}.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for p in sorted(package.iterdir()):
                    z.write(p, p.name)
            with zipfile.ZipFile(archive) as z:
                assert z.testzip() is None
                assert set(z.namelist()) == {p.name for p in package.iterdir()}
                z.extractall(extracted)
            exe = extracted / exe_name
            verify_windows(exe)
        else:
            archive = out / f"{NAME}-{label}.tar.gz"
            with tarfile.open(archive, "w:gz") as t:
                for p in sorted(package.iterdir()):
                    t.add(p, arcname=p.name)
            with tarfile.open(archive, "r:gz") as t:
                assert set(t.getnames()) == {p.name for p in package.iterdir()}
                t.extractall(extracted, filter="data")
            exe = extracted / exe_name
            verify_linux(exe)
        assert sha256(exe.read_bytes()).digest() == sha256((package/exe_name).read_bytes()).digest()
    for doc in (*DOCS, "BUILD-INFO.txt"):
        assert (package / doc).read_bytes() == (extracted / doc).read_bytes()
    # Start from the extracted distribution, not from the build tree.
    run(exe.resolve(), "--gui-smoke-test", timeout=120)
    digest = sha256(archive.read_bytes()).hexdigest()
    (out / (archive.name + ".sha256")).write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(f"Verified extracted {label} package: {archive.name} | {digest}", flush=True)


if __name__ == "__main__":
    main()
