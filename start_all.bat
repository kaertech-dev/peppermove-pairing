@echo off
echo Starting Pepper EMS Stations...
echo.

start "Station Select (5005)" cmd /k "python select_station.py || pause"
timeout /t 1 /nobreak >nul

start "Pairing (5001)" cmd /k "python pairing_web_app.py || pause"
timeout /t 1 /nobreak >nul

start "Pretest (5002)" cmd /k "python pretest_web_app.py || pause"
timeout /t 1 /nobreak >nul

start "Sewing (5003)" cmd /k "python sewing_web_app.py || pause"
timeout /t 1 /nobreak >nul

start "Final Test (5004)" cmd /k "python finaltest_web_app.py || pause"
timeout /t 1 /nobreak >nul

echo.
echo All stations launched! Check each window for errors.
pause