@echo off
REM Gera dist\PocketClient.exe (interface embutida) + os atalhos .bat ao lado.
REM Uso: dois cliques neste arquivo, ou "scripts\build.bat" na pasta do projeto.
setlocal
cd /d "%~dp0\.."

set PYI=pyinstaller
if exist ".venv\Scripts\pyinstaller.exe" set PYI=.venv\Scripts\pyinstaller.exe

%PYI% --noconfirm --clean --onefile --name PocketClient ^
  --icon web\icons\icon.ico ^
  --add-data "web;web" ^
  --add-data "mock\fixtures;mock\fixtures" ^
  --collect-submodules mock ^
  bridge\__main__.py
if errorlevel 1 (
  echo.
  echo O build falhou.
  pause
  exit /b 1
)

REM Atalho para a validacao da Fase 0: abre a ponte e grava os eventos do LoL.
(
  echo @echo off
  echo cd /d "%%~dp0"
  echo PocketClient.exe --record
) > "dist\PocketClient-Gravar.bat"

REM Atalho para testar sem o LoL aberto.
(
  echo @echo off
  echo cd /d "%%~dp0"
  echo PocketClient.exe --mock
) > "dist\PocketClient-Simular.bat"

echo.
echo Pronto: dist\PocketClient.exe
echo Para publicar no site (/download): copie para cloud\downloads\ e faca o push.
endlocal
