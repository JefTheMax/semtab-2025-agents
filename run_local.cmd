@echo off
setlocal
cd /d "%~dp0"
if exist "portable\python.exe" (
  "portable\python.exe" -X utf8 -m scripts.local %*
  if errorlevel 1 goto fail
  echo OK
  if "%~1"=="" pause
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version --no-index --find-links offline\wheels -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -X utf8 -m scripts.local %*
if errorlevel 1 goto fail
echo OK
if "%~1"=="" pause
exit /b 0
:fail
echo Check the errors above.
if "%~1"=="" pause
exit /b 1
