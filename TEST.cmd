@echo off
cd /d "%~dp0"
docker compose exec -T api python tests.py --export && docker compose cp api:/app/protocol.html protocol.html && start "" protocol.html
pause
