# CorregIA - sobe tudo no Windows com Docker Desktop (chamado pelo INICIAR_CorregIA_Docker.bat).
# Cada etapa e pulada se ja foi feita: na primeira vez demora (downloads); depois sobe em segundos.
$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz

function Etapa($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Falha($t) { Write-Host ""; Write-Host "ERRO: $t" -ForegroundColor Red; exit 1 }
function Rodar([string[]]$a) {
    & docker @a
    if ($LASTEXITCODE -ne 0) { Falha "o comando 'docker $($a -join ' ')' falhou (veja as mensagens acima)." }
}

Write-Host "CorregIA - inicializacao automatica" -ForegroundColor Green

# 1. Docker Desktop instalado e ligado
Etapa "Verificando o Docker Desktop"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    $site = "https://www.docker.com/products/docker-desktop/"
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Falha "Docker Desktop nao encontrado. Instale em $site e rode de novo."
    }
    Write-Host "Docker Desktop nao encontrado. Ele e necessario para rodar o CorregIA." -ForegroundColor Yellow
    Write-Host "A instalacao pede permissao de administrador e, em geral, reiniciar o computador."
    $r = Read-Host "Instalar o Docker Desktop agora? (S/N)"
    if ($r -notmatch "^[sS]") { Falha "instale o Docker Desktop em $site e rode de novo." }
    Etapa "Instalando o Docker Desktop (winget) - pode levar alguns minutos"
    & winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Falha "a instalacao do Docker falhou. Instale em $site e rode de novo." }
    Write-Host ""
    Write-Host "Docker Desktop instalado!" -ForegroundColor Green
    Write-Host "1. REINICIE o computador." -ForegroundColor Yellow
    Write-Host "2. Abra o Docker Desktop, aceite os termos e espere ficar pronto."
    Write-Host "3. De dois cliques no scripts\windows_docker\INICIAR_CorregIA_Docker.bat de novo."
    exit 1
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    $exe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path $exe) { Write-Host "Abrindo o Docker Desktop..."; Start-Process $exe }
    Write-Host "Aguardando o Docker ficar pronto (ate 3 minutos)..."
    $ok = $false
    for ($i = 0; $i -lt 36; $i++) {
        Start-Sleep -Seconds 5
        & docker info *> $null
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    }
    if (-not $ok) { Falha "o Docker nao respondeu. Abra o Docker Desktop, espere ficar verde e rode de novo." }
}

# 2. Configuracao
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Criado .env a partir do .env.example" }

# 3. GPU NVIDIA? usa a sobreposicao de GPU
$compose = @("compose")
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    & nvidia-smi *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "GPU NVIDIA detectada: o modelo de linguagem vai rodar na GPU." -ForegroundColor Green
        $compose += @("-f", "docker-compose.yml", "-f", "docker-compose.gpu.yml")
    }
} else { Write-Host "Sem GPU NVIDIA: tudo roda na CPU (respostas mais lentas)." }

# 4. Imagem do app
Etapa "Preparando a imagem do app (a primeira vez leva alguns minutos)"
Rodar ($compose + @("build", "--build-arg", "NAVEGADOR=1", "app"))  # com Firefox: normas "navegador = true"

# 5. Servidor de modelos + modelos (so o de embedding e o LLM padrao do .env)
Etapa "Subindo o servidor de modelos (Ollama)"
Rodar ($compose + @("up", "-d", "ollama"))
$llm = (Get-Content ".env" | Where-Object { $_ -match "^LLM_MODEL=" } | Select-Object -First 1) -replace "^LLM_MODEL=", ""
if (-not $llm) { $llm = "gemma4:12b" }
$env:MODELOS = "bge-m3 $llm"
Etapa "Baixando os modelos $env:MODELOS (ja baixados sao pulados; a primeira vez sao varios GB)"
Rodar ($compose + @("--profile", "setup", "run", "--rm", "modelos"))

# 6. Corpus e indice (so na primeira vez)
# branch correicional: pastas data_corr / index_corr (o main usa data / index)
if (-not (Test-Path "data_corr\manifesto.json")) {
    Etapa "Baixando a Base de Conhecimento da CGU (manuais, normativos, entendimentos) - 20 a 60 minutos"
    Rodar ($compose + @("run", "--rm", "app", "python", "scripts/baixar_cgu.py", "--copiar-previdenciario"))
    Etapa "Baixando a legislacao do Planalto e extraindo os textos - 10 a 30 minutos"
    Rodar ($compose + @("run", "--rm", "app", "python", "scripts/baixar_corpus.py"))
} else { Write-Host "Corpus ja baixado." }
if (-not (Test-Path "index_corr\faiss.index")) {
    Etapa "Construindo o indice de busca - pode levar de 1 a 4 horas (acervo grande)"
    Rodar ($compose + @("run", "--rm", "app", "python", "scripts/construir_indice.py"))
} else { Write-Host "Indice ja construido." }

# 7. App
Etapa "Subindo o app"
Rodar ($compose + @("up", "-d", "app"))
Write-Host "Aguardando o app responder..."
for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-WebRequest "http://localhost:7861" -UseBasicParsing -TimeoutSec 3 | Out-Null; break }
    catch { Start-Sleep -Seconds 3 }
}
Start-Process "http://localhost:7861"

# 8. Vigia: quando esta janela fechar (X, Enter ou Ctrl+C), desliga os containers para liberar RAM/GPU.
#    Roda num processo escondido separado porque fechar a janela mata este script na hora.
$parar = "Wait-Process -Id $PID -ErrorAction SilentlyContinue; Set-Location '$Raiz'; docker compose stop"
Start-Process powershell -WindowStyle Hidden -ArgumentList @("-NoProfile", "-Command", $parar)

Write-Host ""
Write-Host "Pronto! CorregIA em http://localhost:7861" -ForegroundColor Green
Write-Host "MANTENHA ESTA JANELA ABERTA enquanto usa. Ao fechar, o CorregIA e desligado." -ForegroundColor Yellow
Write-Host "(Para desligar agora, aperte Enter.)"
Read-Host | Out-Null
Write-Host "Desligando o CorregIA..."
& docker compose stop
