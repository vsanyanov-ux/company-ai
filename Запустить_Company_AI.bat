@echo off
chcp 65001 > nul
title Company AI — Единое окно
echo ============================================
echo   Company AI — Запуск системы
echo ============================================
echo.

cd /d "%~dp0"

echo [1/3] Проверка Ollama...
curl -s http://127.0.0.1:11434/api/tags > nul 2>&1
if errorlevel 1 (
    echo ВНИМАНИЕ: Ollama не отвечает на 127.0.0.1:11434. Запустите Ollama перед работой в локальном режиме.
) else (
    echo OK: Ollama запущена.
)

echo [2/3] Запуск Backend (FastAPI :8010)...
start "Company AI Backend" cmd /k "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010 --reload"

echo [3/3] Запуск Frontend (Vite :5180)...
start "Company AI Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

timeout /t 3 /nobreak > nul
start http://127.0.0.1:5180
echo.
echo Готово! Интерфейс открыт: http://127.0.0.1:5180
pause
