@echo off
cd /d "%~dp0"
set "PYTHON=py"
where py >nul 2>&1
if errorlevel 1 set "PYTHON=python"
if not exist .venv\Scripts\python.exe (
  %PYTHON% -m venv .venv
  if errorlevel 1 goto erro
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto erro
if not exist .env copy .env.example .env >nul
echo.
echo Abra http://127.0.0.1:8001 no navegador.
echo Para encerrar, pressione Ctrl+C.
echo.
.venv\Scripts\python.exe app.py
pause
exit /b 0
:erro
echo Nao foi possivel preparar o ambiente. Confira se o Python 3.10 ou superior esta instalado.
pause
exit /b 1
