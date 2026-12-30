@echo off
setlocal
cd /d "%~dp0"
py -3.12 -m pip install pyserial==3.5 pillow==13.0.0 pyinstaller==6.11.1
if errorlevel 1 exit /b 1
py -3.12 generate_app_icon.py
if errorlevel 1 exit /b 1
py -3.12 -m unittest discover -v
if errorlevel 1 exit /b 1
py -3.12 -m PyInstaller --noconfirm --onefile --windowed --name M9XDT-AmpSuite-v5.1.1 --icon assets/AmpSuite.ico --hidden-import PIL.WebPImagePlugin --hidden-import PIL._tkinter_finder --hidden-import PIL._imagingtk --add-data "assets;assets" --add-data "firmware_index.json;." spe_firmware_editor.py
if errorlevel 1 exit /b 1

start "" /wait "dist\M9XDT-AmpSuite-v5.1.1.exe" --gui-smoke-test
if errorlevel 1 exit /b 1
