<# : CorregIA - instalador e atualizador (arquivo .bat com PowerShell embutido)
@echo off
setlocal
chcp 65001 >nul
title CorregIA - instalador
set "CORREGIA_INSTALADOR=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText($env:CORREGIA_INSTALADOR, [Text.Encoding]::UTF8))"
set "CODIGO=%errorlevel%"
if "%CODIGO%"=="3" exit /b 0
if not defined CORREGIA_REEXEC (echo. & pause)
exit /b %CODIGO%
#>
# As linhas acima (parte do cmd) não devem mudar: o atalho "Atualizar" troca este arquivo enquanto o cmd o lê.
# =====================================================================================================================
#  CorregIA para Windows: instala tudo na pasta do usuário (%LOCALAPPDATA%\CorregIA), sem administrador e sem Docker.
#  Rodar de novo: atualiza para a versão mais recente do repositório (mantendo conversas, documentos e modelo),
#  troca o modelo, repara uma instalação incompleta ou desinstala.
#  Cada etapa é pulada se já foi feita e cada download tem alternativa (fallback).
# =====================================================================================================================
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # a barra de progresso do Invoke-WebRequest o deixa 10x mais lento
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$REPO       = 'Croncl/previdIA_MBA'
$RAMO       = 'correicional'
$TAG_DADOS  = 'corregia-windows'        # release do GitHub com este instalador e a base de normas pronta
$BASE       = Join-Path $env:LOCALAPPDATA 'CorregIA'
$PROG       = Join-Path $BASE 'programa'
$FERR       = Join-Path $BASE 'ferramentas'
$CACHE      = Join-Path $BASE 'cache'
$LOGS       = Join-Path $BASE 'logs'
$ARQ_ESTADO = Join-Path $BASE 'estado.json'
$VPY        = Join-Path $PROG '.venv\Scripts\python.exe'
$VPYW       = Join-Path $PROG '.venv\Scripts\pythonw.exe'
$OLLAMA_URL = 'http://127.0.0.1:11434'
$EMBEDDING  = 'bge-m3'
$RERANKER   = 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'
$BASE_GB    = 9    # Python e bibliotecas, Ollama, base de normas, bge-m3 e arquivos temporários (sem o modelo)

# Modelos avaliados no projeto (docs/MODELOS.md, gabarito de 71 perguntas). O primeiro é o padrão recomendado.
$MODELOS = @(
    [pscustomobject]@{ Nome = 'qwen3.5:4b'; Titulo = 'Qwen 3.5 4B (recomendado)'; GB = 3.4; RamMin = 8; RamRec = 16
        Nota = 'O mais rápido (~7 s por resposta); agente 9/10; acerto 49%. Roda bem sem placa de vídeo.' },
    [pscustomobject]@{ Nome = 'gemma4:12b'; Titulo = 'Gemma 4 12B'; GB = 8.1; RamMin = 16; RamRec = 24
        Nota = 'Acerta um pouco mais (55%); agente 10/10; cerca de 2x mais lento.' },
    [pscustomobject]@{ Nome = 'qwen3.5:9b-mtp-q8_0'; Titulo = 'Qwen 3.5 9B Q8 (MTP)'; GB = 11; RamMin = 24; RamRec = 32
        Nota = 'Maior acerto na busca (58%); agente 7/10; pede muita memória.' }
)

# ---------------------------------------------------------------------------------------------------- utilidades
function Titulo($t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Info($t)   { Write-Host "    $t" }
function Aviso($t)  { Write-Host "    AVISO: $t" -ForegroundColor Yellow }
function Falha($t) {
    Write-Host ''; Write-Host "ERRO: $t" -ForegroundColor Red
    Write-Host 'Rode o instalador de novo: ele continua de onde parou.'
    Write-Host "Registro da instalação: $LOGS\instalacao.log"
    Desligar-Ollama
    try { Stop-Transcript | Out-Null } catch {}
    exit 1
}
function SimNao($texto, [bool]$padrao = $true) {
    $d = if ($padrao) { 'S/n' } else { 's/N' }
    $r = Read-Host "$texto [$d]"
    if ([string]::IsNullOrWhiteSpace($r)) { return $padrao }
    return $r.Trim().ToLower().StartsWith('s')
}
function Pasta($p) { New-Item -ItemType Directory -Force -Path $p | Out-Null }

function Ler-Estado {
    $h = @{}
    if (Test-Path $ARQ_ESTADO) {
        try {
            $o = Get-Content $ARQ_ESTADO -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = $p.Value }
        } catch { Aviso "estado.json ilegível; seguindo como instalação nova ($($_.Exception.Message))" }
    }
    return $h
}
function Salvar-Estado {
    Pasta $BASE
    $script:estado | ConvertTo-Json -Depth 5 | Set-Content -Path $ARQ_ESTADO -Encoding UTF8
}

# Download com alternativas: várias URLs, 3 tentativas cada; curl.exe (retoma download interrompido) -> BITS -> Invoke-WebRequest
function Baixar([string[]]$urls, [string]$destino) {
    Pasta (Split-Path $destino)
    $parcial = "$destino.parcial"
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    foreach ($u in $urls) {
        if (Test-Path $parcial) { Remove-Item $parcial -Force }
        for ($i = 1; $i -le 3; $i++) {
            Info "baixando $u$(if ($i -gt 1) { " (tentativa $i)" })"
            try {
                if (Test-Path $curl) {
                    & $curl -L --fail --retry 3 --retry-delay 5 --connect-timeout 30 -C - -o $parcial $u | Out-Host
                    if ($LASTEXITCODE -ne 0) { throw "curl saiu com código $LASTEXITCODE" }
                } else {
                    Invoke-WebRequest -Uri $u -OutFile $parcial -UseBasicParsing
                }
                Move-Item $parcial $destino -Force
                return $true
            } catch {
                Aviso $_.Exception.Message
                try {
                    Start-BitsTransfer -Source $u -Destination $parcial -ErrorAction Stop
                    Move-Item $parcial $destino -Force
                    return $true
                } catch {}
                Start-Sleep -Seconds (5 * $i)
            }
        }
    }
    if (Test-Path $parcial) { Remove-Item $parcial -Force }
    return $false
}

function Extrair($zip, $destino) {
    Pasta $destino
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'   # bem mais rápido que o Expand-Archive em arquivos grandes
    if (Test-Path $tar) {
        & $tar -xf $zip -C $destino | Out-Host
        if ($LASTEXITCODE -eq 0) { return }
    }
    Expand-Archive -Path $zip -DestinationPath $destino -Force
}

function Rodar([string]$exe, [string[]]$argumentos, [int]$tentativas = 1) {
    for ($i = 1; $i -le $tentativas; $i++) {
        & $exe @argumentos | Out-Host
        if ($LASTEXITCODE -eq 0) { return $true }
        if ($i -lt $tentativas) { Aviso "falhou (código $LASTEXITCODE); nova tentativa em $(10 * $i) s"; Start-Sleep -Seconds (10 * $i) }
    }
    return $false
}

function Parar-CorregIA {
    $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($BASE, [StringComparison]::OrdinalIgnoreCase)) -or
        ($_.CommandLine -and $_.CommandLine -like '*iniciar_corregia.py*') })
    if ($procs.Count) {
        Info 'fechando o CorregIA que estava aberto'
        foreach ($p in $procs) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop } catch {} }
        Start-Sleep -Seconds 2
    }
}

# ---------------------------------------------------------------------------------------------------- versão
function Versao-Remota {
    try {
        $r = Invoke-RestMethod "https://api.github.com/repos/$REPO/commits/$RAMO" -Headers @{ 'User-Agent' = 'CorregIA-instalador' } -TimeoutSec 20
        $data = ''
        try { $data = ([datetime]$r.commit.committer.date).ToString('yyyy-MM-dd HH:mm') } catch {}
        return [pscustomobject]@{ Sha = $r.sha; Data = $data; Mensagem = ($r.commit.message -split "`n")[0] }
    } catch {}
    try {   # a API tem limite de 60 consultas/hora por IP (rede corporativa atrás de um IP só): o feed Atom não tem
        $c = (Invoke-WebRequest "https://github.com/$REPO/commits/$RAMO.atom" -UseBasicParsing -TimeoutSec 20).Content
        if ($c -is [byte[]]) { $c = [Text.Encoding]::UTF8.GetString($c) }
        $e = ([xml]$c).feed.entry | Select-Object -First 1
        if ($e -and "$($e.id)" -match 'Commit/([0-9a-f]{40})') {
            $data = ''
            try { $data = ([datetime]"$($e.updated)").ToString('yyyy-MM-dd HH:mm') } catch {}
            return [pscustomobject]@{ Sha = $Matches[1]; Data = $data; Mensagem = "$($e.title)".Trim() }
        }
    } catch {}
    if (Get-Command git -ErrorAction SilentlyContinue) {
        try {
            $l = & git ls-remote "https://github.com/$REPO.git" "refs/heads/$RAMO"
            if ($LASTEXITCODE -eq 0 -and $l) { return [pscustomobject]@{ Sha = ("$l" -split '\s+')[0]; Data = ''; Mensagem = '' } }
        } catch {}
    }
    return $null
}
function Curto($sha) { if ($sha) { return "$sha".Substring(0, [Math]::Min(7, "$sha".Length)) } return '?' }

# ---------------------------------------------------------------------------------------------------- máquina
function Ler-Maquina {
    $m = [ordered]@{ RamGB = 0; DiscoGB = 0; Win64 = [Environment]::Is64BitOperatingSystem; Windows = '?'; Build = 0; Cpu = '?'; Gpus = ''; Avx2 = $null }
    try { $m.RamGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1) } catch {}
    try { $m.DiscoGB = [math]::Round((Get-PSDrive ($env:LOCALAPPDATA.Substring(0, 1))).Free / 1GB, 1) } catch {}
    try { $os = Get-CimInstance Win32_OperatingSystem; $m.Windows = $os.Caption; $m.Build = [int]$os.BuildNumber } catch {}
    try { $m.Cpu = ((Get-CimInstance Win32_Processor | Select-Object -First 1).Name).Trim() } catch {}
    try { $m.Gpus = (@(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }) -join '; ') } catch {}
    try {
        Add-Type -Namespace CorregIA -Name Cpu -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool IsProcessorFeaturePresent(uint f);'
        $m.Avx2 = [CorregIA.Cpu]::IsProcessorFeaturePresent(40)   # PF_AVX2_INSTRUCTIONS_AVAILABLE
    } catch {}
    return [pscustomobject]$m
}

# RAM informada pelo Windows vem menor que a nominal (parte fica com o vídeo integrado): 16 GB aparecem como ~15,7.
function Ram-Atende($maq, $gb) { return ($maq.RamGB + 1) -ge $gb }

function Linha($item, $requisito, $maquina, $situacao) {
    $cor = switch ($situacao) { 'OK' { 'Green' } 'ATENÇÃO' { 'Yellow' } 'INSUFICIENTE' { 'Red' } default { 'Gray' } }
    Write-Host ('  {0,-14} {1,-40} {2,-34} ' -f $item, $requisito, $maquina) -NoNewline
    Write-Host $situacao -ForegroundColor $cor
}

function Mostrar-Requisitos($maq) {
    Titulo 'Requisitos do sistema'
    Write-Host ('  {0,-14} {1,-40} {2,-34} {3}' -f '', 'Requisito', 'Esta máquina', '') -ForegroundColor DarkGray
    $sitWin = if (-not $maq.Win64) { 'INSUFICIENTE' } elseif ($maq.Build -ge 17763) { 'OK' } else { 'ATENÇÃO' }
    Linha 'Sistema' 'Windows 10 (1809+) ou 11, 64 bits' ("$($maq.Windows)".Replace('Microsoft ', '')) $sitWin
    $sitRam = if (Ram-Atende $maq 16) { 'OK' } elseif (Ram-Atende $maq 8) { 'ATENÇÃO' } else { 'INSUFICIENTE' }
    Linha 'Memória RAM' 'mínimo 8 GB; recomendado 16 GB' "$($maq.RamGB) GB" $sitRam
    $precisa = $BASE_GB + $MODELOS[0].GB
    $sitDisco = if ($maq.DiscoGB -ge $precisa + 5) { 'OK' } elseif ($maq.DiscoGB -ge $precisa) { 'ATENÇÃO' } else { 'INSUFICIENTE' }
    Linha 'Disco livre' "~$([math]::Ceiling($precisa)) GB (com o modelo recomendado)" "$($maq.DiscoGB) GB livres" $sitDisco
    $sitCpu = if ($maq.Avx2 -eq $true) { 'OK' } elseif ($maq.Avx2 -eq $false) { 'ATENÇÃO' } else { '' }
    $cpu = "$($maq.Cpu)"; if ($cpu.Length -gt 33) { $cpu = $cpu.Substring(0, 33) }
    Linha 'Processador' 'x64 com AVX2 (de 2015 em diante)' $cpu $sitCpu
    $gpu = "$($maq.Gpus)"; if ($gpu.Length -gt 33) { $gpu = $gpu.Substring(0, 33) }
    Linha 'Placa de vídeo' 'opcional (NVIDIA acelera as respostas)' $gpu ''
    Linha 'Internet' 'só na instalação (~6 a 15 GB, conforme' 'o modelo)' ''
    Linha 'Permissão' 'não precisa de administrador' '' ''
    if ($maq.Avx2 -eq $false) { Aviso 'processador sem AVX2 detectado: os modelos podem ficar muito lentos.' }
    return @{ Ram = $sitRam; Disco = $sitDisco; Windows = $sitWin }
}

function Escolher-Modelo($maq, $atual) {
    Titulo 'Modelo de linguagem (pode trocar depois pelo atalho "Atualizar CorregIA")'
    Write-Host ('  {0,-3} {1,-28} {2,-10} {3,-17} {4}' -f '#', 'Modelo', 'Download', 'RAM mín./recom.', 'Nesta máquina') -ForegroundColor DarkGray
    for ($i = 0; $i -lt $MODELOS.Count; $i++) {
        $m = $MODELOS[$i]
        $sit = if (Ram-Atende $maq $m.RamRec) { 'adequado' } elseif (Ram-Atende $maq $m.RamMin) { 'funciona, mais lento' } else { 'memória insuficiente' }
        $cor = if ($sit -eq 'adequado') { 'Green' } elseif ($sit -like 'funciona*') { 'Yellow' } else { 'Red' }
        $marca = if ($atual -and $m.Nome -eq $atual) { ' (atual)' } else { '' }
        Write-Host ('  {0,-3} {1,-28} {2,-10} {3,-17} ' -f ($i + 1), ($m.Titulo + $marca), ("~{0} GB" -f $m.GB), ("{0} / {1} GB" -f $m.RamMin, $m.RamRec)) -NoNewline
        Write-Host $sit -ForegroundColor $cor
        Write-Host "      $($m.Nota)" -ForegroundColor DarkGray
    }
    $n = $MODELOS.Count + 1
    Write-Host ('  {0,-3} Outro modelo do Ollama (digite o nome; precisa suportar ferramentas/"tools")' -f $n)
    Write-Host '      Também é preciso o bge-m3 (~1,2 GB), baixado sempre: é o que faz a busca nas normas.' -ForegroundColor DarkGray
    while ($true) {
        $r = Read-Host 'Escolha o modelo [1]'
        if ([string]::IsNullOrWhiteSpace($r)) { $r = '1' }
        $k = 0
        if (-not [int]::TryParse($r.Trim(), [ref]$k) -or $k -lt 1 -or $k -gt $n) { Write-Host '    Digite um dos números da lista.'; continue }
        if ($k -eq $n) {
            $nome = (Read-Host 'Nome do modelo no Ollama (ex.: qwen3:8b)').Trim()
            if (-not $nome) { continue }
            Aviso 'modelo não avaliado no projeto: a qualidade das respostas pode ser bem pior.'
            return $nome
        }
        $m = $MODELOS[$k - 1]
        if (-not (Ram-Atende $maq $m.RamMin)) {
            Aviso "esta máquina tem $($maq.RamGB) GB de RAM; o $($m.Titulo) pede no mínimo $($m.RamMin) GB."
            if (-not (SimNao '    Escolher mesmo assim?' $false)) { continue }
        }
        return $m.Nome
    }
}

function Tamanho-Modelo($nome) {
    $m = $MODELOS | Where-Object { $_.Nome -eq $nome } | Select-Object -First 1
    if ($m) { return $m.GB } return 5
}

# ---------------------------------------------------------------------------------------------------- etapas
function Codigo-Zip($remoto) {
    $zip = Join-Path $CACHE 'codigo.zip'
    if (Test-Path $zip) { Remove-Item $zip -Force }
    $ok = Baixar @("https://codeload.github.com/$REPO/zip/refs/heads/$RAMO", "https://github.com/$REPO/archive/refs/heads/$RAMO.zip") $zip
    if (-not $ok) { Falha 'não foi possível baixar o programa. Verifique a internet (ou o proxy da rede).' }
    $tmp = Join-Path $CACHE 'codigo'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Extrair $zip $tmp
    $raiz = Get-ChildItem $tmp -Directory | Select-Object -First 1
    Pasta $PROG
    # sem /PURGE: os dados do usuário (conversas, índice, documentos ingeridos) não estão no ZIP e ficam intactos
    & robocopy $raiz.FullName $PROG /E /NFL /NDL /NJH /NJS /NP /R:2 /W:2 | Out-Null
    if ($LASTEXITCODE -ge 8) { Falha "não foi possível copiar os arquivos do programa (robocopy $LASTEXITCODE)" }
    $global:LASTEXITCODE = 0
    Remove-Item $tmp -Recurse -Force
    Remove-Item $zip -Force
    $script:estado.versao = if ($remoto) { $remoto.Sha } else { '' }
    $script:estado.versao_data = if ($remoto) { $remoto.Data } else { (Get-Date -Format 'yyyy-MM-dd HH:mm') }
}

function Etapa-Codigo([bool]$atualizar, $remoto) {
    Titulo 'Programa (código do CorregIA)'
    $fontes = Join-Path $PROG 'data_corr\fontes.toml'
    if ((Test-Path $fontes) -and $atualizar) { Pasta $CACHE; Copy-Item $fontes (Join-Path $CACHE 'fontes.toml.antes') -Force }
    $git = Get-Command git -ErrorAction SilentlyContinue
    $temGit = Test-Path (Join-Path $PROG '.git')
    $instalado = Test-Path (Join-Path $PROG 'app\iniciar_corregia.py')
    if ($instalado -and -not $atualizar) { Info 'já instalado'; return }
    if ($temGit -and $git) {
        & git -C $PROG fetch --depth 1 origin $RAMO | Out-Host
        if ($LASTEXITCODE -eq 0) { & git -C $PROG reset --hard FETCH_HEAD | Out-Host }
        if ($LASTEXITCODE -ne 0) { Aviso 'o git falhou; atualizando pelo ZIP'; Codigo-Zip $remoto }
    } elseif ($instalado) {
        Codigo-Zip $remoto
    } elseif ($git) {
        & git clone --depth 1 -b $RAMO "https://github.com/$REPO.git" $PROG | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Aviso 'o git clone falhou; baixando o ZIP do GitHub'
            if (Test-Path $PROG) { Remove-Item $PROG -Recurse -Force }
            Codigo-Zip $remoto
        }
    } else {
        Codigo-Zip $remoto
    }
    if (Test-Path (Join-Path $PROG '.git')) {
        $script:estado.versao = (& git -C $PROG rev-parse HEAD).Trim()
        $script:estado.versao_data = (& git -C $PROG log -1 '--format=%cd' '--date=format:%Y-%m-%d %H:%M').Trim()
    }
    Info "versão $(Curto $script:estado.versao) ($($script:estado.versao_data))"
    Salvar-Estado
}

# O instalador também vem do repositório: se a versão nova dele for diferente desta, continua com a nova.
function Reexecutar-Se-Mudou {
    $novo = Join-Path $PROG 'instalador\Instalar_CorregIA.bat'
    if ($env:CORREGIA_REEXEC -or -not (Test-Path $novo) -or -not $env:CORREGIA_INSTALADOR) { return }
    if ((Get-FileHash $novo).Hash -eq (Get-FileHash $env:CORREGIA_INSTALADOR).Hash) { return }
    Info 'o instalador também foi atualizado; continuando com a versão nova'
    $copia = Join-Path $CACHE 'Instalar_CorregIA.novo.bat'
    Copy-Item $novo $copia -Force
    $env:CORREGIA_REEXEC = '1'; $env:CORREGIA_ACAO = 'continuar'
    try { Stop-Transcript | Out-Null } catch {}
    & cmd.exe /c "`"$copia`""
    exit $LASTEXITCODE
}

function Achar-Uv {
    $uv = Join-Path $FERR 'uv\uv.exe'
    if (Test-Path $uv) { return $uv }
    $zip = Join-Path $CACHE 'uv.zip'
    if (Baixar @('https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip') $zip) {
        Extrair $zip (Join-Path $FERR 'uv')
        Remove-Item $zip -Force
        $achado = Get-ChildItem (Join-Path $FERR 'uv') -Recurse -Filter 'uv.exe' | Select-Object -First 1
        if ($achado) {
            if ($achado.FullName -ne $uv) { Move-Item $achado.FullName $uv -Force }
            return $uv
        }
    }
    try {
        Aviso 'tentando o instalador oficial do uv'
        $env:UV_INSTALL_DIR = Join-Path $FERR 'uv'; $env:UV_NO_MODIFY_PATH = '1'
        Invoke-Expression (Invoke-RestMethod 'https://astral.sh/uv/install.ps1') | Out-Host
        if (Test-Path $uv) { return $uv }
    } catch { Aviso $_.Exception.Message }
    $g = Get-Command uv -ErrorAction SilentlyContinue
    if ($g) { return $g.Source }
    return $null
}

function Achar-Python {
    foreach ($v in '3.12', '3.13', '3.11') {
        try {
            $p = & py "-$v" -c 'import sys; print(sys.executable)'
            if ($LASTEXITCODE -eq 0 -and $p) { return "$p".Trim() }
        } catch {}
    }
    $local = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    if (Test-Path $local) { return $local }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Aviso 'instalando o Python 3.12 pelo winget (só para este usuário)'
        & winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
        if (Test-Path $local) { return $local }
    }
    return $null
}

function Etapa-Python {
    Titulo 'Python e bibliotecas (~2 GB na primeira vez)'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $FERR 'python'
    $env:UV_CACHE_DIR = Join-Path $CACHE 'uv'
    $env:UV_LINK_MODE = 'copy'
    $env:UV_HTTP_TIMEOUT = '180'
    $req = Join-Path $PROG 'requirements-app.txt'
    $uv = Achar-Uv
    if ($uv) {
        $ok = $true
        if (-not (Test-Path $VPY)) { $ok = Rodar $uv @('venv', (Join-Path $PROG '.venv'), '--python', '3.12', '--seed') 3 }
        if ($ok) {
            $ok = Rodar $uv @('pip', 'install', '--python', $VPY, 'torch', '--index-url', 'https://download.pytorch.org/whl/cpu') 2
            if (-not $ok) { $ok = Rodar $uv @('pip', 'install', '--python', $VPY, 'torch') 3 }   # no Windows o torch do PyPI já é CPU
        }
        if ($ok) { $ok = Rodar $uv @('pip', 'install', '--python', $VPY, '-r', $req) 3 }
        if ($ok) { return }
        Aviso 'o uv não conseguiu; tentando com o Python e o pip'
    } else {
        Aviso 'não foi possível obter o uv; tentando com o Python e o pip'
    }
    if (-not (Test-Path $VPY)) {
        $py = Achar-Python
        if (-not $py) { Falha 'não foi possível obter o Python 3.12. Instale-o em python.org (marque "Add to PATH") e rode de novo.' }
        if (-not (Rodar $py @('-m', 'venv', (Join-Path $PROG '.venv')))) { Falha 'não foi possível criar o ambiente Python' }
    }
    $null = Rodar $VPY @('-m', 'pip', 'install', '--upgrade', 'pip') 2
    $ok = Rodar $VPY @('-m', 'pip', 'install', 'torch', '--index-url', 'https://download.pytorch.org/whl/cpu') 2
    if (-not $ok) { $ok = Rodar $VPY @('-m', 'pip', 'install', 'torch') 3 }
    if ($ok) { $ok = Rodar $VPY @('-m', 'pip', 'install', '-r', $req) 3 }
    if (-not $ok) { Falha 'não foi possível instalar as bibliotecas do Python' }
}

function Etapa-Juntar {
    $copia = Join-Path $CACHE 'fontes.toml.antes'
    if (-not (Test-Path $copia)) { return }
    & $VPY (Join-Path $PROG 'instalador\apoio.py') 'juntar-fontes' $copia (Join-Path $PROG 'data_corr\fontes.toml')
    if ($LASTEXITCODE -eq 0) { Remove-Item $copia -Force } else { Aviso "não consegui juntar o fontes.toml; a cópia antiga ficou em $copia" }
}

function Ollama-NoAr {
    try { Invoke-RestMethod "$OLLAMA_URL/api/version" -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

function Etapa-Ollama {
    Titulo 'Ollama (servidor dos modelos de linguagem)'
    $exe = $null
    $origem = $script:estado.ollama_origem
    $candidatos = @($script:estado.ollama_exe, (Join-Path $BASE 'ollama\ollama.exe'), (Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'))
    $g = Get-Command ollama -ErrorAction SilentlyContinue
    if ($g) { $candidatos += $g.Source }
    foreach ($c in $candidatos) { if ($c -and (Test-Path $c)) { $exe = $c; break } }
    if ($exe) {
        if (-not $origem) { $origem = if ($exe.StartsWith($BASE, [StringComparison]::OrdinalIgnoreCase)) { 'portatil' } else { 'existente' } }
        Info "usando $exe"
    } elseif (Ollama-NoAr) {
        $origem = 'existente'
        Info 'já há um Ollama rodando nesta máquina; ele será usado'
    } else {
        $zip = Join-Path $CACHE 'ollama.zip'
        Info 'baixando o Ollama portátil (~1,5 GB; fica só dentro da pasta do CorregIA)'
        if (Baixar @('https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip') $zip) {
            Extrair $zip (Join-Path $BASE 'ollama')
            Remove-Item $zip -Force
            $exe = Join-Path $BASE 'ollama\ollama.exe'
            $origem = 'portatil'
        }
        if (-not $exe -or -not (Test-Path $exe)) {
            Aviso 'o Ollama portátil falhou; usando o instalador oficial (instala só para este usuário)'
            $setup = Join-Path $CACHE 'OllamaSetup.exe'
            if (Baixar @('https://ollama.com/download/OllamaSetup.exe', 'https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe') $setup) {
                Start-Process $setup -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES' -Wait
                Remove-Item $setup -Force -ErrorAction SilentlyContinue
                $exe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
                $origem = 'instalado'
            }
        }
        if (-not $exe -or -not (Test-Path $exe)) { Falha 'não foi possível instalar o Ollama' }
    }
    $script:estado.ollama_exe = $exe
    $script:estado.ollama_origem = $origem
    $script:estado.ollama_modelos = if ($origem -eq 'portatil') { Join-Path $BASE 'modelos' } else { '' }
    Salvar-Estado
}

$script:procOllama = $null
function Ligar-Ollama {
    if (Ollama-NoAr) { return }
    if (-not $script:estado.ollama_exe) { Falha 'o Ollama não está rodando e não foi encontrado' }
    if ($script:estado.ollama_modelos) { $env:OLLAMA_MODELS = $script:estado.ollama_modelos }
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    $script:procOllama = Start-Process $script:estado.ollama_exe -ArgumentList 'serve' -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 60; $i++) { if (Ollama-NoAr) { return }; Start-Sleep -Seconds 1 }
    Falha 'o Ollama não respondeu'
}
function Desligar-Ollama {
    if ($script:procOllama) { try { & taskkill /PID $script:procOllama.Id /T /F | Out-Null } catch {}; $script:procOllama = $null }
}

function Modelos-Presentes {
    try { return @((Invoke-RestMethod "$OLLAMA_URL/api/tags" -TimeoutSec 10).models | ForEach-Object { $_.name }) } catch { return @() }
}
function Com-Tag($nome) { if ($nome -like '*:*') { return $nome } return "${nome}:latest" }

function Baixar-Modelo($nome) {
    if ((Modelos-Presentes) -contains (Com-Tag $nome)) { Info "$nome já está baixado"; return $true }
    Info "baixando $nome"
    $ok = $false
    if ($script:estado.ollama_exe) { $ok = Rodar $script:estado.ollama_exe @('pull', $nome) 3 }
    else {
        try { Invoke-RestMethod "$OLLAMA_URL/api/pull" -Method Post -Body (@{ model = $nome; stream = $false } | ConvertTo-Json) -TimeoutSec 7200 | Out-Null; $ok = $true } catch { Aviso $_.Exception.Message }
    }
    if ($ok) {
        $lista = @($script:estado.modelos_baixados | Where-Object { $_ })
        if ($lista -notcontains $nome) { $script:estado.modelos_baixados = @($lista + $nome) }
        Salvar-Estado
    }
    return $ok
}

function Etapa-Modelos {
    Titulo "Modelos: $EMBEDDING (busca) e $($script:estado.modelo) (respostas)"
    if (-not (Baixar-Modelo $EMBEDDING)) { Falha "não foi possível baixar o $EMBEDDING (necessário para a busca)" }
    if (Baixar-Modelo $script:estado.modelo) { return }
    $padrao = $MODELOS[0].Nome
    if ($script:estado.modelo -ne $padrao) {
        Aviso "não foi possível baixar o $($script:estado.modelo); usando o padrão $padrao"
        if (Baixar-Modelo $padrao) { $script:estado.modelo = $padrao; Salvar-Estado; return }
    }
    Falha "não foi possível baixar o modelo $($script:estado.modelo)"
}

function Etapa-Reranker {
    Titulo 'Reordenador da busca (~500 MB)'
    $env:HF_HOME = Join-Path $CACHE 'hf'
    if ($script:estado.reranker_ok) { Info 'já baixado'; return }
    $apoio = Join-Path $PROG 'instalador\apoio.py'
    $p = Start-Process $VPY -ArgumentList "`"$apoio`" baixar-hf $RERANKER" -NoNewWindow -PassThru
    $null = $p.Handle   # sem isto o ExitCode volta vazio no PowerShell 5.1
    $ok = $p.WaitForExit(15 * 60 * 1000)   # o download pelo Python às vezes trava: limite de 15 min
    if (-not $ok) { try { & taskkill /PID $p.Id /T /F | Out-Null } catch {} }
    $script:estado.reranker_ok = ($ok -and $p.ExitCode -eq 0)
    if (-not $script:estado.reranker_ok) { Aviso 'não baixou: o CorregIA funciona sem ele (busca sem reordenar). Use "Reparar" depois para tentar de novo.' }
    Salvar-Estado
}

function Montar-Base-Local {
    Aviso 'pacote pronto indisponível: a base será montada nesta máquina (baixa as normas e calcula o índice; pode levar mais de 1 hora)'
    Ligar-Ollama
    Push-Location $PROG
    try {
        foreach ($s in @(@('scripts\baixar_cgu.py', '--copiar-previdenciario'), @('scripts\baixar_corpus.py'), @('scripts\construir_indice.py'))) {
            if (-not (Rodar $VPY $s 2)) { Falha "a etapa $($s[0]) falhou" }
        }
    } finally { Pop-Location }
    $script:estado.dados_versao = 'local-' + (Get-Date -Format 'yyyyMMdd-HHmm')
}

function Etapa-Dados([bool]$atualizar) {
    Titulo 'Base de normas e índice de busca (~400 MB)'
    $meta = Join-Path $PROG 'index_corr\indice_meta.json'
    $man = $null
    try {
        $c = (Invoke-WebRequest "https://github.com/$REPO/releases/download/$TAG_DADOS/corregia-dados.json" -UseBasicParsing -TimeoutSec 30).Content
        if ($c -is [byte[]]) { $c = [Text.Encoding]::UTF8.GetString($c) }
        $man = $c | ConvertFrom-Json
    }
    catch { Aviso "não consegui consultar o pacote de dados publicado ($($_.Exception.Message))" }
    if (Test-Path $meta) {
        if (-not $man -or $man.versao -eq $script:estado.dados_versao -or -not $atualizar) { Info 'já instalada'; return }
        Write-Host "    Há uma base de normas mais nova ($($man.versao); a instalada é $($script:estado.dados_versao))."
        Write-Host '    Documentos que você incluiu pela aba Ingestão precisarão ser incluídos de novo.'
        if (-not (SimNao '    Atualizar a base?' $true)) { return }
    }
    if ($man) {
        $zip = Join-Path $CACHE $man.arquivo
        if (Baixar @("https://github.com/$REPO/releases/download/$TAG_DADOS/$($man.arquivo)") $zip) {
            if ((Get-FileHash $zip -Algorithm SHA256).Hash -eq "$($man.sha256)".ToUpper()) {
                $tmp = Join-Path $CACHE 'dados'
                if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
                Extrair $zip $tmp
                # extrai à parte e só então copia por cima: um download corrompido nunca estraga o índice em uso
                & robocopy $tmp $PROG /E /NFL /NDL /NJH /NJS /NP /R:2 /W:2 | Out-Null
                if ($LASTEXITCODE -ge 8) { Falha "não foi possível copiar a base (robocopy $LASTEXITCODE)" }
                $global:LASTEXITCODE = 0
                Remove-Item $tmp -Recurse -Force
                Remove-Item $zip -Force
                $script:estado.dados_versao = $man.versao
                Salvar-Estado
                return
            }
            Aviso 'o arquivo baixado veio corrompido (soma de verificação diferente)'
            Remove-Item $zip -Force
        }
    }
    Montar-Base-Local
    Salvar-Estado
}

function Etapa-Config {
    Titulo 'Configuração'
    & $VPY (Join-Path $PROG 'instalador\apoio.py') 'gravar-env' (Join-Path $PROG '.env') (Join-Path $PROG '.env.example') `
        "LLM_MODEL=$($script:estado.modelo)" "LLM_MODEL_RESERVA=$($script:estado.modelo)" "LLM_BASE_URL=$OLLAMA_URL" `
        'WEB_HOST=127.0.0.1' 'WEB_PORTA=7861' 'DESLIGAR_SEM_ABA=30'
    if ($LASTEXITCODE -ne 0) { Falha 'não foi possível gravar o .env' }
    Info "modelo: $($script:estado.modelo)"
}

function Criar-Atalho($arquivo, $alvo, $argumentos, $descricao, $pasta = $PROG) {
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($arquivo)
    $s.TargetPath = $alvo
    $s.Arguments = $argumentos
    $s.WorkingDirectory = $pasta
    $s.IconLocation = Join-Path $PROG 'instalador\corregia.ico'
    $s.Description = $descricao
    $s.Save()
}

function Etapa-Atalhos {
    Titulo 'Atalhos e "Adicionar ou remover programas"'
    foreach ($b in 'Instalar_CorregIA.bat', 'Desinstalar_CorregIA.bat', 'Parar_CorregIA.bat') {
        $origem = Join-Path $PROG "instalador\$b"
        if (Test-Path $origem) { Copy-Item $origem (Join-Path $BASE $b) -Force }
    }
    $cmd = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $abrir = "`"$(Join-Path $PROG 'app\iniciar_corregia.py')`""
    $menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'CorregIA'
    Pasta $menu
    Criar-Atalho (Join-Path ([Environment]::GetFolderPath('Desktop')) 'CorregIA.lnk') $VPYW $abrir 'Abrir o CorregIA'
    Criar-Atalho (Join-Path $menu 'CorregIA.lnk') $VPYW $abrir 'Abrir o CorregIA'
    Criar-Atalho (Join-Path $menu 'Parar CorregIA.lnk') $cmd "/c `"`"$BASE\Parar_CorregIA.bat`"`"" 'Fechar o CorregIA agora (sem esperar os 30 s)' $env:TEMP
    Criar-Atalho (Join-Path $menu 'Atualizar CorregIA.lnk') $cmd "/c `"`"$BASE\Instalar_CorregIA.bat`"`"" 'Atualizar, trocar o modelo ou reparar o CorregIA' $env:TEMP
    Criar-Atalho (Join-Path $menu 'Desinstalar CorregIA.lnk') $cmd "/c `"`"$BASE\Desinstalar_CorregIA.bat`"`"" 'Remover o CorregIA deste computador' $env:TEMP
    # registro por usuário (HKCU): aparece em "Adicionar ou remover programas" sem precisar de administrador
    $k = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CorregIA'
    New-Item -Path $k -Force | Out-Null
    $tamanho = 0
    try { $tamanho = [int]((Get-ChildItem $BASE -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1KB) } catch {}
    $props = @{
        DisplayName = 'CorregIA'; DisplayVersion = (Curto $script:estado.versao); Publisher = 'CorregIA'
        InstallLocation = $BASE; DisplayIcon = (Join-Path $PROG 'instalador\corregia.ico')
        UninstallString = "`"$cmd`" /c `"`"$BASE\Desinstalar_CorregIA.bat`"`""
    }
    foreach ($p in $props.Keys) { New-ItemProperty -Path $k -Name $p -Value $props[$p] -PropertyType String -Force | Out-Null }
    foreach ($p in 'NoModify', 'NoRepair') { New-ItemProperty -Path $k -Name $p -Value 1 -PropertyType DWord -Force | Out-Null }
    New-ItemProperty -Path $k -Name 'EstimatedSize' -Value $tamanho -PropertyType DWord -Force | Out-Null
    Info 'atalho "CorregIA" na área de trabalho e no menu Iniciar'
}

function Executar([string]$modo, $remoto) {
    if (-not $script:estado.modelo) { $script:estado.modelo = $MODELOS[0].Nome }
    # modo: instalar | atualizar | continuar (depois de reexecutar o instalador novo) | reparar
    Parar-CorregIA
    if ($modo -ne 'continuar') {
        Etapa-Codigo ($modo -eq 'atualizar') $remoto
        if ($modo -eq 'atualizar') { Reexecutar-Se-Mudou }
    }
    Etapa-Python
    Etapa-Juntar
    Etapa-Ollama
    Ligar-Ollama
    Etapa-Modelos
    Etapa-Reranker
    Etapa-Dados ($modo -in 'atualizar', 'continuar')
    Desligar-Ollama
    Etapa-Config
    Etapa-Atalhos
    $script:estado.concluido = $true
    $script:estado.atualizado_em = (Get-Date -Format 'yyyy-MM-dd HH:mm')
    if (-not $script:estado.instalado_em) { $script:estado.instalado_em = $script:estado.atualizado_em }
    Salvar-Estado
    Write-Host ''
    Write-Host 'CorregIA pronto.' -ForegroundColor Green
    Write-Host '  Para abrir: atalho "CorregIA" na área de trabalho ou no menu Iniciar.'
    Write-Host '  Ele abre numa janela própria; ao fechá-la, o CorregIA se encerra sozinho em 30 segundos.'
    Write-Host '  Para atualizar, trocar o modelo ou desinstalar: menu Iniciar > CorregIA.'
    if (SimNao 'Abrir o CorregIA agora?' $true) { Start-Process $VPYW -ArgumentList $abrir -WorkingDirectory $PROG }
}

# ---------------------------------------------------------------------------------------------------- início
Pasta $BASE; Pasta $CACHE; Pasta $LOGS
try { Start-Transcript -Path (Join-Path $LOGS 'instalacao.log') -Append | Out-Null } catch {}
$abrir = "`"$(Join-Path $PROG 'app\iniciar_corregia.py')`""
Write-Host ''
Write-Host '  CorregIA - assistente de consulta a normas correicionais (roda localmente, sem enviar dados)' -ForegroundColor White
Write-Host "  Instalação em: $BASE" -ForegroundColor DarkGray

$script:estado = Ler-Estado
$instalado = (Test-Path (Join-Path $PROG 'app\iniciar_corregia.py')) -and $script:estado.Count -gt 0
$acao = $env:CORREGIA_ACAO
$remoto = $null
if ($acao -ne 'continuar') { $remoto = Versao-Remota }

if (-not $acao -and $instalado -and -not $script:estado.concluido) {
    Aviso 'a instalação anterior não terminou: continuando de onde parou'
    $acao = 'reparar'
}
if (-not $acao -and $instalado) {
    Titulo 'CorregIA já instalado'
    Info "Versão instalada : $(Curto $script:estado.versao) ($($script:estado.versao_data))"
    if ($remoto) {
        $novidade = if ($remoto.Sha -eq $script:estado.versao) { 'já é a mais recente' } else { 'HÁ ATUALIZAÇÃO' }
        Info "Versão disponível: $(Curto $remoto.Sha) ($($remoto.Data)) - $novidade"
        if ($remoto.Mensagem -and $remoto.Sha -ne $script:estado.versao) { Info "                   $($remoto.Mensagem)" }
    } else {
        Info 'Versão disponível: não foi possível consultar o repositório (sem internet?)'
    }
    Info "Modelo           : $($script:estado.modelo)"
    Write-Host ''
    Write-Host '  1  Atualizar para a versão mais recente (mantém conversas, documentos incluídos e modelo)'
    Write-Host '  2  Trocar o modelo de linguagem'
    Write-Host '  3  Reparar (refaz o que faltar: bibliotecas, modelos, atalhos)'
    Write-Host '  4  Desinstalar'
    Write-Host '  0  Sair'
    $r = Read-Host 'Escolha [1]'
    $acao = switch ("$r".Trim()) { '' { 'atualizar' } '1' { 'atualizar' } '2' { 'modelo' } '3' { 'reparar' } '4' { 'desinstalar' } default { 'sair' } }
}
if (-not $acao) { $acao = 'instalar' }

switch ($acao) {
    'instalar' {
        $maq = Ler-Maquina
        $sit = Mostrar-Requisitos $maq
        if ($sit.Windows -eq 'INSUFICIENTE') { Falha 'o CorregIA precisa do Windows de 64 bits.' }
        if ($sit.Ram -eq 'INSUFICIENTE') {
            Aviso "esta máquina tem $($maq.RamGB) GB de RAM; o mínimo é 8 GB. O CorregIA pode não abrir ou ficar muito lento."
            if (-not (SimNao 'Instalar mesmo assim?' $false)) { exit 0 }
        }
        $script:estado.modelo = Escolher-Modelo $maq $null
        $total = [math]::Ceiling($BASE_GB + (Tamanho-Modelo $script:estado.modelo))
        if ($maq.DiscoGB -and $maq.DiscoGB -lt $total) { Falha "espaço insuficiente: são precisos ~$total GB livres e há $($maq.DiscoGB) GB." }
        Titulo 'Resumo'
        Info "Pasta          : $BASE (só para este usuário)"
        Info "Modelo         : $($script:estado.modelo) + $EMBEDDING"
        Info "Espaço em disco: ~$total GB"
        Info 'Downloads      : programa, Python e bibliotecas, Ollama (se faltar), modelos e base de normas'
        Info 'Tempo          : de 15 min a 1 h, conforme a internet'
        if (-not (SimNao 'Instalar o CorregIA?' $true)) { exit 0 }
        Salvar-Estado
        Executar 'instalar' $remoto
    }
    'atualizar' { Executar 'atualizar' $remoto }
    'continuar' { Executar 'continuar' $null }
    'reparar'   { Executar 'reparar' $remoto }
    'modelo' {
        $maq = Ler-Maquina
        $script:estado.modelo = Escolher-Modelo $maq $script:estado.modelo
        Salvar-Estado
        Parar-CorregIA
        Etapa-Ollama
        Ligar-Ollama
        Etapa-Modelos
        Desligar-Ollama
        Etapa-Config
        Write-Host ''
        Write-Host "Modelo trocado para $($script:estado.modelo). Abra o CorregIA pelo atalho." -ForegroundColor Green
    }
    'desinstalar' {
        $d = Join-Path $BASE 'Desinstalar_CorregIA.bat'
        if (-not (Test-Path $d)) { $d = Join-Path $PROG 'instalador\Desinstalar_CorregIA.bat' }
        try { Stop-Transcript | Out-Null } catch {}
        & cmd.exe /c "`"$d`""
        exit 3
    }
    default { exit 0 }
}
try { Stop-Transcript | Out-Null } catch {}
exit 0
