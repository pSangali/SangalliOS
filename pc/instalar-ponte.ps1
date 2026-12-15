# Instala a ponte do PC do SangalliOS (Spotify, Monitor do PC, Atalhos, Discord).
# Rode no PowerShell, dentro da pasta "pc" do repositorio:
#     powershell -ExecutionPolicy Bypass -File .\instalar-ponte.ps1
# O que ele faz:
#   1. instala as bibliotecas do Python (pip)
#   2. cria o config.json (se nao existir) com o IP da placa que voce digitar
#   3. libera a porta 8765 no Firewall do Windows (so rede privada)
#   4. cria um atalho na pasta Inicializar, para a ponte abrir sozinha com o Windows
#   5. abre a ponte agora
$ErrorActionPreference = "Stop"
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "Python nao encontrado. Instale o Python 3.11+ (python.org ou: winget install Python.Python.3.11)" -ForegroundColor Red
    Write-Host "Marque 'Add python.exe to PATH' na instalacao e rode este script de novo."
    exit 1
}
$pyw = Join-Path (Split-Path $py.Source) "pythonw.exe"

Write-Host "1/5 Instalando bibliotecas do Python..." -ForegroundColor Cyan
python -m pip install --upgrade -r (Join-Path $aqui "requirements.txt")

$cfg = Join-Path $aqui "config.json"
if (-not (Test-Path $cfg)) {
    Write-Host "2/5 Criando config.json" -ForegroundColor Cyan
    $ip = Read-Host "IP da placa (aparece na tela: Sistema > Rede; Enter = aceitar qualquer IP da rede de casa)"
    $modelo = Get-Content (Join-Path $aqui "config.exemplo.json") -Raw | ConvertFrom-Json
    $modelo.placa_ip = $ip
    $modelo | ConvertTo-Json -Depth 5 | Set-Content $cfg -Encoding UTF8
} else {
    Write-Host "2/5 config.json ja existe (mantido)" -ForegroundColor Cyan
}

Write-Host "3/5 Liberando a porta 8765 no Firewall (pede administrador)..." -ForegroundColor Cyan
$regra = 'New-NetFirewallRule -DisplayName "SangalliOS ponte" -Direction Inbound -Protocol TCP -LocalPort 8765 -Profile Private -Action Allow'
if (-not (Get-NetFirewallRule -DisplayName "SangalliOS ponte" -ErrorAction SilentlyContinue)) {
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile", "-Command", $regra
}

Write-Host "4/5 Criando atalho na inicializacao do Windows..." -ForegroundColor Cyan
$startup = [Environment]::GetFolderPath("Startup")
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $startup "Ponte SangalliOS.lnk"))
$lnk.TargetPath = $pyw
$lnk.Arguments = '"' + (Join-Path $aqui "spotify_ponte.pyw") + '"'
$lnk.WorkingDirectory = $aqui
$lnk.Save()

Write-Host "5/5 Abrindo a ponte..." -ForegroundColor Cyan
Start-Process $pyw -ArgumentList ('"' + (Join-Path $aqui "spotify_ponte.pyw") + '"') -WorkingDirectory $aqui
Start-Sleep 5
try {
    $r = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8765/estado -TimeoutSec 5
    Write-Host "Ponte funcionando! Resposta: $($r.Content.Substring(0, [Math]::Min(120, $r.Content.Length)))" -ForegroundColor Green
} catch {
    Write-Host "A ponte nao respondeu. Veja o arquivo spotify_ponte.log nesta pasta." -ForegroundColor Yellow
}
$meuip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -eq "Dhcp" } | Select-Object -First 1).IPAddress
Write-Host ""
Write-Host "Agora, na placa, coloque o IP deste PC em /etc/sangallios.conf:  PC_IP=$meuip" -ForegroundColor Green
