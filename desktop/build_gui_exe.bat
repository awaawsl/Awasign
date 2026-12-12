@echo off
chcp 65001 >nul
setlocal
title 一键打包独立桌面程序 AwaSign.exe

cd /d "%~dp0"

if not exist "auto_checkin_gui.py" (
    echo [错误] 未找到 auto_checkin_gui.py，请确认文件完整。
    pause
    exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9+（勾选 Add Python to PATH）。
    pause
    exit /b 1
)

echo [1/3] 检查并安装 PyInstaller 与独立桌面窗口组件 pywebview...
python -m pip show pyinstaller >nul 2>&1 || python -m pip install --upgrade pyinstaller
python -m pip show pywebview >nul 2>&1 || python -m pip install --upgrade pywebview

echo [2/3] 正在打包独立原生桌面程序 AwaSign.exe（非浏览器窗口）...
python -m PyInstaller --onefile --windowed --icon=app_icon.ico --name AwaSign --clean auto_checkin_gui.py
if errorlevel 1 (
    echo [错误] 打包失败。
    pause
    exit /b 1
)

echo [3/3] 整理输出文件...
if exist "dist\AwaSign.exe" (
    copy /y "dist\AwaSign.exe" ".\AwaSign.exe" >nul
    echo.
    echo [完成] 已生成独立桌面应用程序：%~dp0AwaSign.exe
)

echo.
pause
exit /b 0
