@echo off
echo Starting Pepper EMS Stations...
echo.

start "Station Hub (5005)" cmd /k "python select_station.py || pause"
timeout /t 1 /nobreak >nul

echo.
echo Single-port station hub launched on 5005.
pause