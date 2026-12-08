@echo off
setlocal
pushd "%~dp0"
where wsl.exe >nul 2>nul
if errorlevel 1 (
  echo WSL 2 requires Windows 10 version 2004 or newer, or Windows 11.
  exit /b 1
)
wsl.exe -d Ubuntu --exec true >nul 2>nul
if errorlevel 1 (
  echo Installing Ubuntu with WSL 2. Windows may ask to restart or create a Linux user.
  wsl.exe --install -d Ubuntu
  if errorlevel 1 exit /b 1
  wsl.exe -d Ubuntu --exec true >nul 2>nul
  if errorlevel 1 (
    echo Complete Ubuntu's first launch or restart Windows, then run deploy.cmd again.
    exit /b 1
  )
  wsl.exe -d Ubuntu --exec bash ./deploy.sh %*
) else (
  wsl.exe -d Ubuntu --exec bash ./deploy.sh %*
)
exit /b %errorlevel%
