@echo off
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 goto :use_py

where python >nul 2>nul
if not errorlevel 1 goto :use_python

echo 未找到 Python，请先安装 Python 3.10 或更高版本，并勾选 "Add to PATH"。
pause
exit /b 1

:use_py
py -3 server.py --open
goto :end

:use_python
python server.py --open

:end
pause
