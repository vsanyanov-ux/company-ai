@echo off
chcp 65001 > nul
title Company AI — Единое окно
echo ============================================
echo   Company AI — Запуск системы
echo ============================================
echo.

cd /d "%~dp0"

echo [0/3] Освобождение портов 8011 и 5180 (если заняты)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8011 " ^| findstr "LISTENING"') do taskkill /F /T /PID %%a > nul 2>&1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5180 " ^| findstr "LISTENING"') do taskkill /F /T /PID %%a > nul 2>&1
timeout /t 1 /nobreak > nul

echo [1/3] Проверка Ollama...
curl --noproxy "*" -s http://127.0.0.1:11434/api/tags > nul 2>&1
if errorlevel 1 (
    echo ВНИМАНИЕ: Ollama не отвечает на 127.0.0.1:11434. Запустите Ollama перед работой в локальном режиме.
) else (
    echo OK: Ollama запущена.
)

echo [2/3] Запуск Backend (FastAPI :8011)...
start "Company AI Backend" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8011 --reload"

echo [3/3] Запуск Frontend (Vite :5180)...
start "Company AI Frontend" /D "%~dp0frontend" cmd /k "npm run dev"

timeout /t 4 /nobreak > nul
explorer "http://127.0.0.1:5180"
echo.
echo Готово! Интерфейс открыт: http://127.0.0.1:5180
pause
