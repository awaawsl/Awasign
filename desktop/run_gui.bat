@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [提示] 未检测到 Python 3.9+。你可以安装 Python 后重试，或直接双击 auto_checkin.bat。
    pause
    exit /b 1
)

python -c "import webview" >nul 2>&1
if errorlevel 1 (
    echo [首次启动] 正在安装独立桌面窗口组件 pywebview（仅需一次）...
    python -m pip install --upgrade pywebview
)

where pythonw >nul 2>&1
if not errorlevel 1 (
    start "" pythonw auto_checkin_gui.py
    exit /b 0
)

python auto_checkin_gui.py
exit /b %errorlevel%
