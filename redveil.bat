@echo off
title REDVEIL v1.0
mode con: cols=120 lines=40
powershell -command "&{$h=Get-Host;$b=$h.UI.RawUI;$s=$b.BufferSize;$s.Height=9999;$b.BufferSize=$s}" >nul 2>&1
chcp 65001 >nul
cd /d "%~dp0"
python redveil.py
pause
