@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 一键构建 AwaSign_Setup.exe 独立桌面安装包（兼容 Inno Setup 6 / 7）

cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python 3.9+，请先安装 Python 并勾选 Add Python to PATH。
    pause
    exit /b 1
)

echo [1/4] 检查并安装 PyInstaller 与独立桌面窗口组件 pywebview...
python -m pip show pyinstaller >nul 2>&1 || python -m pip install --upgrade pyinstaller
python -m pip show pywebview >nul 2>&1 || python -m pip install --upgrade pywebview

echo [2/4] 打包独立桌面应用 AwaSign.exe（原生 WebView2 窗口，非 Edge 浏览器）...
python -m PyInstaller --onefile --windowed --icon=app_icon.ico --name AwaSign --clean auto_checkin_gui.py
if errorlevel 1 (
    echo [错误] 打包 AwaSign.exe 失败。
    pause
    exit /b 1
)

echo [3/4] 打包后台定时签到端 auto_checkin.exe ...
python -m PyInstaller --onefile --console --icon=app_icon.ico --name auto_checkin --clean auto_checkin.py

echo [4/4] 查找 Inno Setup (7 / 6) 并编译 AwaSign_Setup.exe ...
set "ISCC="

for /f "delims=" %%I in ('where ISCC 2^>nul') do (
    if "!ISCC!"=="" set "ISCC=%%I"
)

for %%P in (
    "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
    "%ProgramFiles%\Inno Setup 7\ISCC.exe"
    "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles%\Inno Setup 6\ISCC.exe"
    "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) do (
    if "!ISCC!"=="" if exist %%~P set "ISCC=%%~P"
)

if "!ISCC!"=="" (
    echo.
    echo [提示] 未在默认目录自动找到 ISCC.exe（如果你将 Inno Setup 7 安装在 D 盘等自定义路径）。
    set /p "ISCC=请直接把 ISCC.exe 拖进此窗口后按回车："
    set "ISCC=!ISCC:"=!"
)

if not exist "!ISCC!" (
    echo [错误] 找不到编译器：!ISCC!
    echo 你也可以直接用 Inno Setup 7 打开当前目录下的 installer.iss，点击菜单 Build - Compile 即可生成！
    pause
    exit /b 1
)

echo 使用编译器：!ISCC!
"!ISCC!" installer.iss
if errorlevel 1 (
    echo [错误] Inno Setup 编译失败。
    pause
    exit /b 1
)

echo.
echo [完成] 独立桌面安装包已生成：%~dp0dist_installer\AwaSign_Setup.exe
start "" "%~dp0dist_installer"
pause
exit /b 0
