@echo off
chcp 65001 >nul
setlocal
title 一键打包 auto_checkin.exe

cd /d "%~dp0"

if not exist "auto_checkin.py" (
    echo [错误] 未在当前目录找到 auto_checkin.py，请将本脚本与 auto_checkin.py 放在同一文件夹中。
    pause
    exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9+（安装时勾选 Add Python to PATH）。
    pause
    exit /b 1
)

echo [1/3] 检查并安装 PyInstaller...
python -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    python -m pip install --upgrade pyinstaller
    if errorlevel 1 (
        echo [错误] PyInstaller 安装失败，请检查网络连接。
        pause
        exit /b 1
    )
)

echo [2/3] 正在打包为单文件 auto_checkin.exe ...
python -m PyInstaller --onefile --icon=app_icon.ico --console --name auto_checkin --clean auto_checkin.py
if errorlevel 1 (
    echo [错误] 打包失败。
    pause
    exit /b 1
)

echo [3/3] 整理输出文件...
if exist "dist\auto_checkin.exe" (
    copy /y "dist\auto_checkin.exe" ".\auto_checkin.exe" >nul
    echo.
    echo [完成] 已生成：%~dp0auto_checkin.exe
    echo 使用方式：双击或在命令行运行 auto_checkin.exe --init 生成 config.json，填入凭据后运行即可。
) else (
    echo [错误] 未找到生成的 dist\auto_checkin.exe。
)

echo.
pause
exit /b 0
