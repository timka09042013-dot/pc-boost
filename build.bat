@echo off
REM Нужны: Python 3.10+ и Inno Setup 6
pip install -r requirements.txt pyinstaller || exit /b 1
pyinstaller --noconsole --onefile --uac-admin --name pcbooster pcbooster.py || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer.iss || exit /b 1
echo Готово: output\PCBooster_Setup.exe (и dist\pcbooster.exe)
pause
