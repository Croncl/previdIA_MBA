@echo off
rem Desliga os containers do CorregIA (dados, indice e modelos continuam salvos)
cd /d "%~dp0"
docker compose stop
echo CorregIA desligado.
pause
