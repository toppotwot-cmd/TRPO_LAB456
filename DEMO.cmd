@echo off
cd /d "%~dp0"
docker compose exec -T api python demo.py
pause
