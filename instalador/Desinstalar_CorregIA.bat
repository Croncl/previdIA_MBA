<# : CorregIA - desinstalador (arquivo .bat com PowerShell embutido)
@echo off
setlocal
chcp 65001 >nul
title CorregIA - desinstalar
set "CORREGIA_DESINSTALADOR=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText($env:CORREGIA_DESINSTALADOR, [Text.Encoding]::UTF8))"
set "CODIGO=%errorlevel%"
if "%CODIGO%"=="3" exit /b 0
echo.
pause
exit /b %CODIGO%
#>
# Remove o CorregIA instalado por instalador/Instalar_CorregIA.bat (%LOCALAPPDATA%\CorregIA), os atalhos e o registro em
# "Adicionar ou remover programas". Pergunta antes de apagar conversas e antes de mexer no Ollama/modelos da máquina.
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$BASE       = Join-Path $env:LOCALAPPDATA 'CorregIA'
$PROG       = Join-Path $BASE 'programa'
$ARQ_ESTADO = Join-Path $BASE 'estado.json'
$OLLAMA_URL = 'http://127.0.0.1:11434'
$REGISTRO   = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CorregIA'

function Info($t)  { Write-Host "    $t" }
function Aviso($t) { Write-Host "    AVISO: $t" -ForegroundColor Yellow }
function SimNao($texto, [bool]$padrao = $true) {
    $d = if ($padrao) { 'S/n' } else { 's/N' }
    $r = Read-Host "$texto [$d]"
    if ([string]::IsNullOrWhiteSpace($r)) { return $padrao }
    return $r.Trim().ToLower().StartsWith('s')
}

# Rodando de dentro da pasta da instalação, não daria para apagá-la: continua de uma cópia na pasta temporária.
if ($env:CORREGIA_DESINSTALADOR -and $env:CORREGIA_DESINSTALADOR.StartsWith($BASE, [StringComparison]::OrdinalIgnoreCase)) {
    $copia = Join-Path $env:TEMP 'Desinstalar_CorregIA.bat'
    Copy-Item $env:CORREGIA_DESINSTALADOR $copia -Force
    Start-Process (Join-Path $env:SystemRoot 'System32\cmd.exe') -ArgumentList "/c `"`"$copia`"`"" -WorkingDirectory $env:TEMP
    exit 3
}
Set-Location $env:TEMP

Write-Host ''
Write-Host '  CorregIA - desinstalar' -ForegroundColor White
if (-not (Test-Path $BASE)) { Info "não há instalação em $BASE" }
elseif (-not (SimNao "Remover o CorregIA deste computador ($BASE)?" $false)) { exit 0 }

$estado = @{}
if (Test-Path $ARQ_ESTADO) {
    try { $o = Get-Content $ARQ_ESTADO -Raw -Encoding UTF8 | ConvertFrom-Json; foreach ($p in $o.PSObject.Properties) { $estado[$p.Name] = $p.Value } } catch {}
}

# 1. fecha o que estiver aberto (app e o Ollama portátil)
$procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($BASE, [StringComparison]::OrdinalIgnoreCase)) -or
    ($_.CommandLine -and $_.CommandLine -like '*iniciar_corregia.py*') })
foreach ($p in $procs) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop } catch {} }
if ($procs.Count) { Info 'CorregIA fechado'; Start-Sleep -Seconds 2 }

# 2. conversas: cópia opcional em Documentos
$chats = Join-Path $PROG 'data_corr\historico_chats'
if ((Test-Path $chats) -and @(Get-ChildItem $chats -Recurse -File -ErrorAction SilentlyContinue).Count) {
    if (SimNao 'Guardar uma cópia das suas conversas na pasta Documentos?' $true) {
        $dest = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ('CorregIA - conversas ' + (Get-Date -Format 'yyyy-MM-dd'))
        Copy-Item $chats $dest -Recurse -Force
        Info "cópia em $dest"
    }
}

# 3. Ollama: o portátil sai junto com a pasta; o da máquina só se o usuário quiser
$exe = $estado.ollama_exe
$origem = $estado.ollama_origem
$baixados = @($estado.modelos_baixados | Where-Object { $_ })
if (($origem -in @('existente', 'instalado')) -and $baixados.Count -and $exe -and (Test-Path $exe)) {
    if (SimNao "Remover do Ollama os modelos que o CorregIA baixou ($($baixados -join ', '))?" ($origem -eq 'instalado')) {
        $proc = $null
        try { Invoke-RestMethod "$OLLAMA_URL/api/version" -TimeoutSec 3 | Out-Null }
        catch { $proc = Start-Process $exe -ArgumentList 'serve' -WindowStyle Hidden -PassThru; Start-Sleep -Seconds 5 }
        foreach ($m in $baixados) { & $exe rm $m | Out-Host }
        if ($proc) { try { & taskkill /PID $proc.Id /T /F | Out-Null } catch {} }
    }
}
if ($origem -eq 'instalado') {
    $u = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\unins000.exe'
    if ((Test-Path $u) -and (SimNao 'O Ollama foi instalado junto com o CorregIA. Remover o Ollama também?' $true)) {
        Get-Process 'ollama*' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Process $u -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES' -Wait
        Info 'Ollama removido'
    }
}

# 4. atalhos e registro
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'CorregIA'
$atalho = Join-Path ([Environment]::GetFolderPath('Desktop')) 'CorregIA.lnk'
foreach ($a in @($atalho, $menu)) { if (Test-Path $a) { Remove-Item $a -Recurse -Force -ErrorAction SilentlyContinue } }
if (Test-Path $REGISTRO) { Remove-Item $REGISTRO -Recurse -Force -ErrorAction SilentlyContinue }
Info 'atalhos removidos'

# 5. pasta da instalação (programa, Python, bibliotecas, Ollama portátil, modelos, base de normas, conversas)
if (Test-Path $BASE) {
    for ($i = 1; $i -le 5 -and (Test-Path $BASE); $i++) {
        try { Remove-Item $BASE -Recurse -Force -ErrorAction Stop } catch { Start-Sleep -Seconds 3 }
    }
    if (Test-Path $BASE) {
        Aviso "alguns arquivos estavam em uso e ficaram em $BASE. Reinicie o computador e apague essa pasta."
    } else {
        Info "pasta $BASE removida"
    }
}
Write-Host ''
Write-Host 'CorregIA desinstalado.' -ForegroundColor Green
exit 0
