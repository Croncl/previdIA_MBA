@echo off
rem ============================================================================================
rem  PrevidIA - instalador de um clique. Baixe SO este arquivo, coloque numa pasta e de dois cliques.
rem  1a vez: baixa o projeto (git clone; sem Git, baixa o ZIP do GitHub) para .\previdIA_MBA
rem  Proximas: atualiza (git pull) e sobe. Depois chama o INICIAR_PrevidIA.bat do projeto.
rem ============================================================================================
setlocal
title PrevidIA - instalador
cd /d "%~dp0"
set "REPO=https://github.com/Croncl/previdIA_MBA"
set "DEST=%~dp0previdIA_MBA"

where git >nul 2>nul
if %errorlevel%==0 (set "TEMGIT=1") else (set "TEMGIT=0")

if exist "%DEST%\.git" (
    if "%TEMGIT%"=="1" (
        echo ==^> Atualizando o projeto ^(git pull^)...
        git -C "%DEST%" pull --ff-only || echo Aviso: nao foi possivel atualizar; seguindo com a versao local.
    )
    goto iniciar
)
if exist "%DEST%\INICIAR_PrevidIA.bat" goto iniciar

if "%TEMGIT%"=="1" (
    echo ==^> Baixando o projeto com git clone...
    git clone "%REPO%.git" "%DEST%" || goto erro
) else (
    echo ==^> Git nao encontrado: baixando o projeto em ZIP...
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference='Stop'; $z=Join-Path $env:TEMP 'previdia.zip'; $t=Join-Path $env:TEMP 'previdia_zip';" ^
      "[Net.ServicePointManager]::SecurityProtocol='Tls12';" ^
      "Invoke-WebRequest '%REPO%/archive/refs/heads/main.zip' -OutFile $z -UseBasicParsing;" ^
      "if (Test-Path $t) { Remove-Item $t -Recurse -Force }; Expand-Archive $z $t;" ^
      "Move-Item (Join-Path $t 'previdIA_MBA-main') '%DEST%'; Remove-Item $z, $t -Recurse -Force" || goto erro
)

:iniciar
echo.
call "%DEST%\INICIAR_PrevidIA.bat"
exit /b

:erro
echo.
echo ERRO ao baixar o projeto. Verifique a internet e tente de novo.
pause
exit /b 1
