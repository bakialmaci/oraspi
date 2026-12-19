@echo off
rem oraspi command line for Windows. Every command runs in the build container,
rem except "ai", "ssh", "find" and "key". Run "oraspi help" for the list of commands.
setlocal
cd /d "%~dp0"

rem These talk to a running board: no build container.
if /i "%~1"=="ai" goto board
if /i "%~1"=="ssh" goto board
if /i "%~1"=="find" goto board
if /i "%~1"=="key" goto board
goto build
:board
python scripts\chat.py %*
exit /b
:build

where docker >nul 2>nul || (echo error: Docker is not installed. 1>&2 & exit /b 1)

docker build -q -t oraspi-builder docker >nul || exit /b 1
docker run --rm -it --init -v "%CD%:/src" -v oraspi-work:/work oraspi-builder %*
