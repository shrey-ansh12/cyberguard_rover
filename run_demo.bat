@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH. Install Python 3.10+ first.
    pause
    exit /b 1
)

:menu
cls
echo ============================================================
echo   CyberGuard Rover - Windows Demo Launcher
echo ============================================================
echo   1. Run unit tests
echo   2. Check Cyberwave connection (read-only preflight)
echo   3. Offline Demo: Normal Patrol (4/4 zones)
echo   4. Offline Demo: Obstacle Caution + Latched E-Stop
echo   5. Offline Demo: Thermal Hazard Alert
echo   6. Live 3D Cyberwave: Normal Patrol (return to start)
echo   7. Live 3D Cyberwave: Obstacle E-Stop (return to start)
echo   8. Live 3D Cyberwave: Thermal Hazard (return to start)
echo   9. Open generated HTML warehouse maps
echo   0. Exit
echo ============================================================
echo   Note: Sensor readings are always SIMULATED (source=simulated).
echo.
set /p choice="Choose an option (0-9): "

if "%choice%"=="1" (
    python -m unittest discover -s tests -v
    pause
    goto menu
)
if "%choice%"=="2" (
    python main.py --check-connection
    pause
    goto menu
)
if "%choice%"=="3" (
    python main.py --mode sim --scenario normal --step-delay 0.04
    pause
    goto menu
)
if "%choice%"=="4" (
    python main.py --mode sim --scenario obstacle_estop --step-delay 0.12
    pause
    goto menu
)
if "%choice%"=="5" (
    python main.py --mode sim --scenario hazard_alert --step-delay 0.04
    pause
    goto menu
)
if "%choice%"=="6" (
    python main.py --mode cyberwave --scenario normal --step-delay 0.35 --return-to-start
    pause
    goto menu
)
if "%choice%"=="7" (
    python main.py --mode cyberwave --scenario obstacle_estop --step-delay 0.35 --return-to-start
    pause
    goto menu
)
if "%choice%"=="8" (
    python main.py --mode cyberwave --scenario hazard_alert --step-delay 0.35 --return-to-start
    pause
    goto menu
)
if "%choice%"=="9" (
    if exist "reports\inspection_normal_map.html" start "" "reports\inspection_normal_map.html"
    if exist "reports\inspection_obstacle_estop_map.html" start "" "reports\inspection_obstacle_estop_map.html"
    if exist "reports\inspection_hazard_alert_map.html" start "" "reports\inspection_hazard_alert_map.html"
    goto menu
)
if "%choice%"=="0" exit /b 0

echo Invalid choice. Please enter 0-9.
pause
goto menu
