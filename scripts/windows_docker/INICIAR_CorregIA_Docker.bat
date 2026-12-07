@echo off
rem SO PARA QUEM USA DOCKER DESKTOP (o instalado pelo Instalar_CorregIA.bat usa o atalho CorregIA). Duplo clique: sobe o CorregIA (Docker Desktop), abre http://localhost:7861 e desliga tudo ao fechar a janela
title CorregIA - feche esta janela para desligar
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\iniciar_windows.ps1"
if errorlevel 1 pause
