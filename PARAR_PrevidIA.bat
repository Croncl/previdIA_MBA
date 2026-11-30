@echo off
rem Desliga os containers do PrevidIA (dados, indice e modelos continuam salvos)
cd /d "%~dp0"
docker compose stop
echo PrevidIA desligado.
pause
