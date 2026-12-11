@echo off
REM Gera dist\PocketClient.exe com a interface embutida.
cd /d "%~dp0\.."
pyinstaller --noconfirm --onefile --name PocketClient ^
  --add-data "web;web" ^
  --collect-submodules mock ^
  --add-data "mock\fixtures;mock\fixtures" ^
  bridge\__main__.py
