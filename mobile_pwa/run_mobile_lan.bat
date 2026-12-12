@echo off
chcp 65001 >nul
title AwaSign Mobile (局域网模式)
cd /d "%~dp0"
python awa_sign_mobile.py --lan
pause
