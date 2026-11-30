@echo off
rem ============================================================================================
rem  PrevidIA - remove tudo: containers, imagens, modelos, a pasta do projeto e o Docker Desktop.
rem ============================================================================================
setlocal
title PrevidIA - desinstalar
set "PASTA=%~dp0"
set "PASTA=%PASTA:~0,-1%"
cd /d "%PASTA%"
if not exist "%PASTA%\docker-compose.yml" (
    echo Este arquivo precisa estar dentro da pasta do PrevidIA. Nada foi apagado.
    pause & exit /b 1
)

echo Isto vai APAGAR:
echo   - containers, imagens e modelos do PrevidIA
echo   - a pasta "%PASTA%" (normas baixadas e indice)
echo   - o Docker Desktop, se voce confirmar depois
echo.
set /p "OK=Continuar? (S/N) "
if /i not "%OK%"=="S" (echo Cancelado. & pause & exit /b 0)

where docker >nul 2>nul
if %errorlevel%==0 (
    echo.
    echo ==^> Removendo containers, imagens e modelos do PrevidIA...
    docker compose --profile setup down -v --rmi all --remove-orphans
)

echo.
set /p "DOCKER=Desinstalar tambem o Docker Desktop? (S/N) "
if /i "%DOCKER%"=="S" (
    echo ==^> Desinstalando o Docker Desktop ^(vai pedir permissao de administrador^)...
    taskkill /im "Docker Desktop.exe" /f >nul 2>nul
    winget uninstall -e --id Docker.DockerDesktop
    rmdir /s /q "%APPDATA%\Docker" 2>nul
    rmdir /s /q "%LOCALAPPDATA%\Docker" 2>nul
    rmdir /s /q "%USERPROFILE%\.docker" 2>nul
)

rem instalador de um clique, se estiver na pasta de cima
for %%I in ("%PASTA%\..") do set "PAI=%%~fI"
if exist "%PAI%\Instalar_PrevidIA.bat" del /q "%PAI%\Instalar_PrevidIA.bat"

echo.
echo ==^> Apagando a pasta do projeto...
echo PrevidIA removido. Esta janela vai fechar.
timeout /t 3 >nul
cd /d "%PAI%"
rem a pasta e apagada por outro processo depois que este .bat termina (ele esta dentro dela)
start "" /min cmd /c "timeout /t 2 >nul & rmdir /s /q "%PASTA%""
exit
