@echo off
rem Parar CorregIA: fecha o CorregIA instalado (servidor e Ollama portatil) na hora, sem esperar os 30 s.
rem Nao usa Docker. Para abrir de novo, use o atalho CorregIA.
title Parar CorregIA
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b = Join-Path $env:LOCALAPPDATA 'CorregIA'; $p = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($b, [StringComparison]::OrdinalIgnoreCase)) -or ($_.CommandLine -and $_.CommandLine -like '*iniciar_corregia.py*') }); foreach ($x in $p) { try { Stop-Process -Id $x.ProcessId -Force -ErrorAction Stop } catch {} }; if ($p.Count) { Write-Host 'CorregIA parado.' } else { Write-Host 'O CorregIA nao estava aberto.' }"
timeout /t 3 >nul
