@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\stop.ps1"
if errorlevel 1 (echo   실행 중인 Home Desk가 없습니다.) else (echo   Home Desk를 껐습니다.)
timeout /t 3 >nul
