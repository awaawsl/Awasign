@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title AwaSign - Windows 安装向导

cd /d "%~dp0"

set "APP_NAME=AwaSign"
set "INSTALL_DIR=%LOCALAPPDATA%\StarCheckinAssistant"

echo ========================================================
echo            %APP_NAME% - Windows 安装程序
echo ========================================================
echo.
echo 安装目录：%INSTALL_DIR%
echo.
echo [1/4] 正在创建安装目录并复制程序文件...
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

for %%F in (auto_checkin_gui.py auto_checkin.py run_gui.bat auto_checkin.bat build_gui_exe.bat build_exe.bat app_icon.ico app_icon.png README.md) do (
    if exist "%%F" copy /y "%%F" "%INSTALL_DIR%\%%F" >nul
)
if exist "AwaSign.exe" copy /y "AwaSign.exe" "%INSTALL_DIR%\AwaSign.exe" >nul
if exist "auto_checkin.exe" copy /y "auto_checkin.exe" "%INSTALL_DIR%\auto_checkin.exe" >nul

echo [2/4] 正在生成卸载程序 (uninstall.bat)...
(
echo @echo off
echo chcp 65001 ^>nul
echo title 卸载 %APP_NAME%
echo echo 正在移除定时任务、桌面与开始菜单快捷方式...
echo schtasks /Delete /TN "MiyousheSklandAutoCheckin" /F ^>nul 2^>^&1
echo del /f /q "%%USERPROFILE%%\Desktop\%APP_NAME%.lnk" ^>nul 2^>^&1
echo rmdir /s /q "%%APPDATA%%\Microsoft\Windows\Start Menu\Programs\%APP_NAME%" ^>nul 2^>^&1
echo echo 如需彻底清理配置，可手动删除目录：%INSTALL_DIR%
echo echo 卸载完成！
echo pause
) > "%INSTALL_DIR%\uninstall.bat"

echo [3/4] 正在创建桌面与开始菜单快捷方式（含自定义图标）...
set "TARGET_EXE=%INSTALL_DIR%\run_gui.bat"
if exist "%INSTALL_DIR%\AwaSign.exe" set "TARGET_EXE=%INSTALL_DIR%\AwaSign.exe"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$desk = [Environment]::GetFolderPath('Desktop'); " ^
  "$s1 = $ws.CreateShortcut((Join-Path $desk '%APP_NAME%.lnk')); " ^
  "$s1.TargetPath = '%TARGET_EXE%'; " ^
  "$s1.WorkingDirectory = '%INSTALL_DIR%'; " ^
  "$s1.IconLocation = '%INSTALL_DIR%\app_icon.ico,0'; " ^
  "$s1.Description = '米游社 & 森空岛 自动签到助手'; " ^
  "$s1.Save(); " ^
  "$smDir = Join-Path ([Environment]::GetFolderPath('Programs')) '%APP_NAME%'; " ^
  "if (!(Test-Path $smDir)) { New-Item -ItemType Directory -Path $smDir | Out-Null }; " ^
  "$s2 = $ws.CreateShortcut((Join-Path $smDir '%APP_NAME%.lnk')); " ^
  "$s2.TargetPath = '%TARGET_EXE%'; " ^
  "$s2.WorkingDirectory = '%INSTALL_DIR%'; " ^
  "$s2.IconLocation = '%INSTALL_DIR%\app_icon.ico,0'; " ^
  "$s2.Save(); " ^
  "$s3 = $ws.CreateShortcut((Join-Path $smDir '卸载 %APP_NAME%.lnk')); " ^
  "$s3.TargetPath = '%INSTALL_DIR%\uninstall.bat'; " ^
  "$s3.WorkingDirectory = '%INSTALL_DIR%'; " ^
  "$s3.Save();"

echo [4/4] 安装完成！
echo.
set /p "LAUNCH=是否立即启动 %APP_NAME%？(Y/N，默认 Y): "
if /i not "%LAUNCH%"=="N" (
    start "" "%TARGET_EXE%"
)

exit /b 0
