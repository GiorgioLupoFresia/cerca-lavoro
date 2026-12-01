# Installazione del programma delle candidature su un PC Windows (01/12/2026).
# Come si lancia: tasto destro su questo file -> "Esegui con PowerShell". Si puo' rilanciare: non cancella nulla di gia' fatto.
# Fa: ambiente Python del programma, cartella dati con il profilo d'esempio, file .env per le chiavi, avvio all'accensione del PC,
# collegamento "Candidature" sul desktop; poi avvia il programma e apre la pagina http://127.0.0.1:8200
$ErrorActionPreference = "Stop"
$cartella = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $cartella

function Trova-Python {
  foreach ($prova in @(@("py", "-3"), @("python"))) {
    try {
      $v = & $prova[0] $prova[1..9] -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
      if ($LASTEXITCODE -eq 0 -and [version]$v -ge [version]"3.10") { return ,$prova }
    } catch { }
  }
  return $null
}

Write-Host "1/5 Cerco Python..."
$py = Trova-Python
if (-not $py) {
  Write-Host ""
  Write-Host "Python non c'e' (serve la versione 3.10 o piu' recente)." -ForegroundColor Yellow
  Write-Host "Scaricalo da https://www.python.org/downloads/ e, nella prima schermata dell'installazione,"
  Write-Host "spunta 'Add python.exe to PATH'. Poi rilancia questo file."
  Read-Host "Premi Invio per chiudere"
  exit 1
}

Write-Host "2/5 Preparo l'ambiente del programma (qualche minuto la prima volta)..."
if (-not (Test-Path "backend\.venv\Scripts\python.exe")) {
  & $py[0] $py[1..9] -m venv backend\.venv
}
& "backend\.venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
& "backend\.venv\Scripts\python.exe" -m pip install --quiet -r backend\requirements.txt

Write-Host "3/5 Cartella dei dati e file delle chiavi..."
New-Item -ItemType Directory -Force "dati" | Out-Null
if (-not (Test-Path "dati\profilo.json")) {
  Copy-Item "backend\profilo.generico.esempio.json" "dati\profilo.json"
  Write-Host "   Creato dati\profilo.json (d'esempio: va adattato, vedi ISTRUZIONI_PER_CLAUDE.md)."
}
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "   Creato .env: qui vanno le chiavi (Jooble, e se vuoi Gmail e Telegram)."
}

Write-Host "4/5 Avvio all'accensione e collegamento sul desktop..."
$avvio = Join-Path ([Environment]::GetFolderPath("Startup")) "Candidature.cmd"
@"
@echo off
rem Avvio del programma delle candidature all'accensione del PC. Per toglierlo: Win+R, shell:startup, cancella questo file.
start "" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "$cartella\avvia-servizio.ps1"
"@ | Set-Content -Encoding ASCII $avvio
$desktop = [Environment]::GetFolderPath("Desktop")
"[InternetShortcut]`r`nURL=http://127.0.0.1:8200/`r`n" | Set-Content -Encoding ASCII (Join-Path $desktop "Candidature.url")

Write-Host "5/5 Avvio il programma..."
Start-Process -WindowStyle Hidden powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$cartella\avvia-servizio.ps1`""
Write-Host ""
Write-Host "Fatto. Tra un minuto apri 'Candidature' sul desktop (oppure http://127.0.0.1:8200 nel browser)." -ForegroundColor Green
Write-Host "Prossimi passi: profilo (dati\profilo.json) e chiave di Jooble (.env), come spiegato in ISTRUZIONI_PER_CLAUDE.md."
Read-Host "Premi Invio per chiudere"
