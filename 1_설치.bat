@echo off
setlocal
cd /d "%~dp0"
title Home Desk 설치
echo.
echo   Home Desk를 설치합니다. 1~2분 걸립니다.
echo.
set "PY="
py -3 -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython
call :stop
if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1 || rmdir /s /q ".venv" >nul 2>&1
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto failed
echo   독립 창 프로그램을 만드는 중입니다...
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\build.ps1"
if errorlevel 1 (
  echo.
  echo   독립 창을 만들지 못해 이번에는 크롬·엣지 창으로 엽니다.
  echo   위의 내용을 복사해 알려 주시면 고쳐 드립니다.
  pause
)
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\shortcut.ps1"
echo   설치가 끝났습니다. 바탕화면의 Home Desk 아이콘으로 실행하세요.
echo   지금 한 번 열어 드립니다.
if exist "app\HomeDesk.exe" (start "" "app\HomeDesk.exe") else start "" ".venv\Scripts\pythonw.exe" "%~dp0server.py" --auto-exit --open-browser
timeout /t 6 >nul
exit /b 0
:nopython
echo   Python 3.10 이상이 필요합니다.
echo   https://www.python.org/downloads/ 에서 설치한 뒤 다시 실행해 주세요.
echo   설치 첫 화면에서 "Add python.exe to PATH"를 꼭 체크하세요.
pause
exit /b 1
:failed
echo.
echo   설치하지 못했습니다. 위의 오류 내용을 복사해 알려 주세요.
pause
exit /b 1
:stop
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\stop.ps1" >nul 2>&1
exit /b 0
