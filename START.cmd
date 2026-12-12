@echo off
cd /d "%~dp0"
docker compose up -d --build --wait || goto end
docker compose ps
start "" http://127.0.0.1:8000/docs
:end
pause
