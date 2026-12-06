@echo off
chcp 65001 >nul
title Tradutor de Manhwas e Mangas
cd /d "%~dp0"

echo ==========================================
echo   Tradutor de Manhwas e Mangas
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
rem Versao montada da interface, que vai para o site na internet (se falhar, o app abre mesmo assim)
call npm run build >nul 2>&1 || echo Aviso: nao deu para montar a versao do site; o app abre normalmente.
popd

echo Ligando o backend...
start "Tradutor - Backend (nao feche)" /min cmd /k "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"

echo Ligando a interface...
start "Tradutor - Interface (nao feche)" /min cmd /k "cd /d "%~dp0frontend" && npm run dev -- --port 5173 --strictPort"

echo Abrindo o navegador...
timeout /t 6 /nobreak >nul
start "" http://localhost:5173

echo.
echo Pronto! O app esta aberto no navegador.
echo Para desligar, feche as duas janelas "Tradutor - Backend" e "Tradutor - Interface".
echo.
timeout /t 10 >nul
exit /b 0

:erro
echo.
echo Algo deu errado ao preparar o app. Copie a mensagem acima e mostre ao Claude.
pause
exit /b 1
