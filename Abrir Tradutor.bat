@echo off
chcp 65001 >nul
title Manga Lab
cd /d "%~dp0"

echo ==========================================
echo   Manga Lab
echo ==========================================
echo.

rem --- Prepara o backend ---
if not exist "backend\.venv\Scripts\python.exe" (
    echo Preparando o backend pela primeira vez. Isso pode levar alguns minutos...
    py -3.12 -m venv "backend\.venv" || goto erro
)
echo Conferindo as pecas do backend...
"backend\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r "backend\requirements.txt" || goto erro

rem --- Prepara a interface ---
echo Conferindo as pecas da interface...
pushd frontend
call npm install --no-audit --no-fund --loglevel=error || (popd & goto erro)
popd

echo Ligando o backend...
start "Manga Lab - Backend (nao feche)" /min cmd /k "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"

echo Ligando a interface...
start "Manga Lab - Interface (nao feche)" /min cmd /k "cd /d "%~dp0frontend" && npm run dev -- --port 5173 --strictPort"

echo Abrindo o navegador...
timeout /t 6 /nobreak >nul
start "" http://localhost:5173

echo.
echo Pronto! O app esta aberto no navegador.
echo Para desligar, feche as duas janelas "Manga Lab - Backend" e "Manga Lab - Interface".
echo.
timeout /t 10 >nul
exit /b 0

:erro
echo.
echo Algo deu errado ao preparar o app. Copie a mensagem acima e mostre ao Claude.
pause
exit /b 1
