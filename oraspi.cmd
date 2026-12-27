@echo off
rem oraspi command line for Windows. Every command runs in the build container,
rem except "ssh". Run "oraspi help" for the list of commands.
setlocal
cd /d "%~dp0"

rem This talks to the running board: no build container.
if /i not "%~1"=="ssh" goto build
ssh root@pizero.local
exit /b
:build

where docker >nul 2>nul || (echo error: Docker is not installed. 1>&2 & exit /b 1)

docker build -q -t oraspi-builder docker >nul || exit /b 1
docker run --rm -it --init -v "%CD%:/src" -v oraspi-work:/work oraspi-builder %*
