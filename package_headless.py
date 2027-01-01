"""Create and smoke-test the minimal, dependency-free source bundle."""
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile
from app_version import VERSION

FILES="ampsuite_headless.py headless_station.py station_recovery.py station_discovery.py telemetry_cadence.py amp_connection.py meter_scales.py dual_amp.py legacy_protocol.py legacy_wire.py app_version.py status_diagnostics.py platform_ui.py remote_gateway.py remote_auth.py remote_digest.py remote_preferences.py remote_dashboard.py LICENSE docs/HEADLESS-README.md docs/ampsuite-headless.service".split()
def main():
    out=Path("headless-package")
    out.mkdir(exist_ok=True)
    root=out/"ampsuite-headless"
    root.mkdir(exist_ok=True)
    for name in FILES: shutil.copyfile(name,root/Path(name).name)
    subprocess.run([sys.executable,"-c","import sys,ampsuite_headless; assert 'tkinter' not in sys.modules"],cwd=root,check=True)
    subprocess.run([sys.executable,"ampsuite_headless.py","--help"],cwd=root,check=True)
    archive=out/f"ExpertRF-Headless-Pi-v{VERSION}.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            file=root/Path(name).name
            z.write(file,arcname=str(Path(root.name)/file.name))
    print(archive)
if __name__=="__main__": main()
