@echo off
rem oraspi command line for Windows: runs the "oraspi" script with the sh of
rem Git for Windows. Run "oraspi help" for the list of commands.
setlocal
set "SH="
for %%s in (sh.exe) do set "SH=%%~$PATH:s"
if not defined SH if exist "%ProgramFiles%\Git\bin\sh.exe" set "SH=%ProgramFiles%\Git\bin\sh.exe"
if not defined SH (
    echo error: Git for Windows is not installed. 1>&2
    exit /b 1
)
"%SH%" "%~dp0oraspi" %*
