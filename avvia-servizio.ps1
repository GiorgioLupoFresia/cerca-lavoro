# Avvia il servizio delle candidature (bot Telegram + giro del mattino) e la pagina web (http://127.0.0.1:8200), nascosti,
# con priorita' bassa. Cio' che e' gia' acceso non si riavvia. Lo lancia "Candidature.cmd" nella cartella Esecuzione automatica di Windows.
# Per toglierlo dall'avvio: Win+R, scrivere shell:startup, Invio, e cancellare "Candidature.cmd".
$cartella = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue
$env:PYTHONIOENCODING = "utf-8"
if (-not $python -or -not ($python | Where-Object { $_.CommandLine -match "candidature\.servizio" -or $_.CommandLine -match "candidature\.web" })) {
  Start-Sleep 30  # dopo l'accensione: lascia partire rete e Ollama
}
foreach ($parte in @(@{ modulo = "candidature.servizio"; log = "servizio" }, @{ modulo = "candidature.web"; log = "web" })) {
  if ($python | Where-Object { $_.CommandLine -match [regex]::Escape($parte.modulo) }) {
    Write-Host "$($parte.modulo) gia' acceso."
    continue
  }
  $p = Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory "$cartella\backend" -FilePath "$cartella\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m $($parte.modulo)" -RedirectStandardOutput "$cartella\dati\$($parte.log).log" -RedirectStandardError "$cartella\dati\$($parte.log)-errori.log"
  Start-Sleep 2
  try { $p.PriorityClass = "BelowNormal" } catch { }
  Write-Host "$($parte.modulo) avviato (PID $($p.Id))."
}
