@echo off
rem SO PARA QUEM USA DOCKER DESKTOP (o instalado pelo Instalar_CorregIA.bat usa o atalho Parar CorregIA). Desliga os containers do CorregIA (dados, indice e modelos continuam salvos)
cd /d "%~dp0..\.."
docker compose stop
echo CorregIA desligado.
pause
