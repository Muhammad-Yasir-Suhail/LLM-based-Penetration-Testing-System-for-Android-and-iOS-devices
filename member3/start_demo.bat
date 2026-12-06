@echo off
REM One-click demo for the Dynamic Recon page. Double-click this file.
REM Edit the three lines below if your paths or AVD name are different.
set "SDK=E:\Android\Sdk"
set "AVD=Medium_Phone_API_37.0"
set "APK=D:\Downloads D drive\member3_emulator_driver\m3\AndroGoat.apk"
set "PKG=owasp.sat.agoat"

set "PATH=%PATH%;%SDK%\platform-tools;%SDK%\emulator"

if not exist "%APK%" (
  echo APK not found: %APK%
  echo Edit start_demo.bat and fix the APK line.
  pause
  exit /b 1
)

echo Starting the live server...
cd /d "%~dp0"
start "VulnScope live server" cmd /k python -u live_server.py --verbose --avd %AVD% --apk "%APK%" --package %PKG%

echo Starting the website...
cd /d "%~dp0.."
start "VulnScope website" cmd /k npm run dev

echo Waiting for the website, then opening the browser...
timeout /t 10 /nobreak >nul
start "" http://localhost:3000/dynamic-recon

echo.
echo Press "Run on emulator" on the page. Close the two black windows to stop.
pause
