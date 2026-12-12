@echo off
setlocal
title KARDS deck code converter
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if not defined PY if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\3.13.12\python.exe" set "PY=%USERPROFILE%\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if not defined PY if exist "%USERPROFILE%\.workbuddy\binaries\python\envs\default\Scripts\python.exe" set "PY=%USERPROFILE%\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
if not defined PY set "PY=python"
set "PYTHONIOENCODING=utf-8"

echo ==========================================================
echo   KARDS deck code converter  v1.3   4.5.6  ^<-^>  4.6.5
echo ==========================================================
echo.
echo   A) Drag a deck .txt file onto this .bat   = file mode
echo   B) Press Enter, then paste the deck list   = paste mode
echo.

if not "%~1"=="" goto filemode

"%PY%" "%~dp0kards_deck_convert_v1.3.py" --codes
goto bye

:filemode
echo Reading: %~1
echo.
"%PY%" "%~dp0kards_deck_convert_v1.3.py" --file "%~1" --codes

:bye
echo.
echo ----------------------------------------------------------
echo Press any key to close.
pause >nul
