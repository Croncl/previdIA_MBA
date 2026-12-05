@echo off
rem Duplo clique: sobe o PrevidIA (Docker Desktop), abre http://localhost:7861 e desliga tudo ao fechar a janela
title PrevidIA - feche esta janela para desligar
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\iniciar_windows.ps1"
if errorlevel 1 pause
