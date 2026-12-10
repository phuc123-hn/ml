# ml_tools.ps1 - helper for the ML test UI (Windows PowerShell 5.1 or newer). ASCII only on purpose.
#   -Action setup : create .venv-ml, install requirements, download the two public datasets into .data\
#   -Action run   : start the local test UI and open it in the browser
# Normally you do not call this file yourself: double-click ml_setup.bat or ml_run.bat.
param(
  [ValidateSet('setup', 'run')][string]$Action = 'run',
  [int]$Port = 8000,
  [switch]$Yes
)
$ErrorActionPreference = 'Stop'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if ((Split-Path -Leaf $Root) -eq 'tools') { $Root = Split-Path -Parent $Root }   # allow keeping this file in a tools folder
Set-Location $Root

function Info($m) { Write-Host $m }
function Ok($m)   { Write-Host ('[ok] ' + $m) -ForegroundColor Green }
function Warn($m) { Write-Host ('[!]  ' + $m) -ForegroundColor Yellow }
function Stop-With($m) { Write-Host ('[x]  ' + $m) -ForegroundColor Red; exit 1 }

# Returns @{ Exe = ...; Args = ... } for a working Python 3.10+, or $null.
function Get-Python {
  $cands = @()
  $venv = Join-Path $Root '.venv-ml\Scripts\python.exe'
  if (Test-Path -LiteralPath $venv) { $cands += , @($venv) }
  $cands += , @('py', '-3')
  $cands += , @('python')
  foreach ($c in $cands) {
    try {
      $exe = $c[0]
      $rest = @()
      if ($c.Count -gt 1) { $rest = $c[1..($c.Count - 1)] }
      $out = & $exe @rest -c "import sys; print(sys.version_info[:2] >= (3, 10))" 2>$null
      if ($LASTEXITCODE -eq 0 -and ("$out".Trim() -eq 'True')) { return @{ Exe = $exe; Args = $rest } }
    } catch {}
  }
  return $null
}

# Download a file with a progress bar (curl.exe ships with Windows 10 and 11). Returns $true on success.
function Get-File([string]$url, [string]$dest) {
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
  $part = $dest + '.part'
  if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force }
  $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
  if ($curl) {
    & $curl.Source -L --fail --retry 3 -o $part $url
    if ($LASTEXITCODE -ne 0) {
      if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force }
      return $false
    }
  } else {
    try {
      $ProgressPreference = 'SilentlyContinue'
      Invoke-WebRequest -Uri $url -OutFile $part -UseBasicParsing
    } catch {
      if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force }
      return $false
    }
  }
  Move-Item -LiteralPath $part -Destination $dest -Force
  return $true
}

function Test-Looks-Like-Csv([string]$path) {
  if (-not (Test-Path -LiteralPath $path)) { return $false }
  if ((Get-Item -LiteralPath $path).Length -lt 100KB) { return $false }
  $first = Get-Content -LiteralPath $path -TotalCount 1
  return ("$first".Contains(','))
}

# ------------------------------------------------------------------------------------------------
if ($Action -eq 'setup') {
  Info '=== ML setup: Python environment and public datasets ==='
  $py = Get-Python
  if (-not $py) { Stop-With 'Python 3.10 or newer was not found. Install it from python.org (tick "Add python.exe to PATH"), then run this again.' }
  Ok ('Python: ' + $py.Exe)

  $vpy = Join-Path $Root '.venv-ml\Scripts\python.exe'
  if (-not (Test-Path -LiteralPath $vpy)) {
    Info 'Creating .venv-ml ...'
    & $py.Exe @($py.Args) -m venv (Join-Path $Root '.venv-ml')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $vpy)) { Stop-With 'Could not create .venv-ml.' }
  }
  $req = Join-Path $Root 'ml_service\requirements-model.txt'
  if (Test-Path -LiteralPath $req) {
    Info 'Installing requirements (this can take a minute) ...'
    & $vpy -m pip install --disable-pip-version-check -r $req
    if ($LASTEXITCODE -ne 0) { Warn 'pip reported a problem. The test UI still runs without it; training and some tests need it.' } else { Ok 'Requirements installed.' }
  } else {
    Warn 'ml_service\requirements-model.txt not found, skipping pip.'
  }

  $hp = Join-Path $Root '.data\HttpParams\payload_full.csv'
  $sr = Join-Path $Root '.data\SR-BH 2020\data_capec_multilabel.csv'
  $needHp = -not (Test-Path -LiteralPath $hp)
  $needSr = -not (Test-Path -LiteralPath $sr)

  if (-not ($needHp -or $needSr)) {
    Ok 'Both datasets are already in .data\ .'
  } else {
    Info ''
    Info 'The datasets are NOT part of this repository. They come from their original publishers:'
    Info '  HttpParams  github.com/Morzeux/HttpParamsDataset   license: MIT (see the LICENSE file there)'
    Info '  SR-BH 2020  doi.org/10.7910/DVN/OGOIXX              license: CC0 1.0 per a university listing; confirm on the Dataverse page'
    Info 'SR-BH 2020 is large (can be several hundred MB). The files are saved only inside .data\ , which git ignores.'
    Info 'Details: ml_service\model\DATA_AND_LICENSE.md'
    if (-not $Yes) {
      $a = Read-Host 'Download the missing dataset(s) now? [Y/n]'
      if ($a -match '^(n|no)$') { Info 'Skipped. Run ml_setup.bat again whenever you want the data.'; $needHp = $false; $needSr = $false }
    }
  }

  if ($needHp) {
    Info 'Downloading HttpParams ...'
    $url = 'https://raw.githubusercontent.com/Morzeux/HttpParamsDataset/master/payload_full.csv'
    if ((Get-File $url $hp) -and (Test-Looks-Like-Csv $hp)) { Ok 'HttpParams saved.' }
    else { Warn ('HttpParams download failed. Download payload_full.csv by hand from github.com/Morzeux/HttpParamsDataset and put it in ' + $hp) }
  }

  if ($needSr) {
    Info 'Looking up SR-BH 2020 on Harvard Dataverse ...'
    try {
      $api = 'https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/OGOIXX'
      $meta = Invoke-RestMethod -Uri $api
      $files = @($meta.data.latestVersion.files)
      $hit = $files | Where-Object { ("{0} {1} {2}" -f $_.label, $_.dataFile.originalFileName, $_.dataFile.filename) -match 'capec_multilabel' } | Select-Object -First 1
      if (-not $hit) {
        Warn 'The data file was not found in the dataset listing. Files seen:'
        $files | ForEach-Object { Info ('   ' + $_.label) }
        Warn ('Download it by hand from doi.org/10.7910/DVN/OGOIXX and save it as ' + $sr)
      } else {
        $id = $hit.dataFile.id
        Info ('Downloading ' + $hit.label + ' ...')
        $base = 'https://dataverse.harvard.edu/api/access/datafile/' + $id
        $done = Get-File ($base + '?format=original') $sr
        if (-not $done) { $done = Get-File $base $sr }
        if ($done -and (Test-Looks-Like-Csv $sr)) { Ok 'SR-BH 2020 saved.' }
        else { Warn ('SR-BH 2020 download failed. Download it by hand from doi.org/10.7910/DVN/OGOIXX and save it as ' + $sr) }
      }
    } catch {
      Warn ('Could not reach Harvard Dataverse: ' + $_.Exception.Message)
      Warn ('Download it by hand from doi.org/10.7910/DVN/OGOIXX and save it as ' + $sr)
    }
  }

  Info ''
  Info 'Next steps:'
  Info '  - Double-click ml_run.bat to open the local test UI (it does not need the datasets).'
  Info '  - To rebuild the split and the model from the data, follow ml_service\pipeline\README.md and ml_service\model\README.md.'
  exit 0
}

# ------------------------------------------------------------------------------------------------
if ($Action -eq 'run') {
  Info '=== ML local test UI ==='
  $py = Get-Python
  if (-not $py) { Stop-With 'Python 3.10 or newer was not found. Install it from python.org (tick "Add python.exe to PATH"), then run this again.' }
  $server = Join-Path $Root 'ml_service\web\server.py'
  if (-not (Test-Path -LiteralPath $server)) { Stop-With ('Not found: ' + $server + '. Run this from the repository folder.') }

  $card = Join-Path $Root 'ml_service\model\artifacts\b3_dev.json'
  if (Test-Path -LiteralPath $card) {
    $env:ML_WEB_MODEL = '1'
    Ok 'Model weights found: advisory model is ON (scores never block anything).'
  } else {
    Remove-Item Env:ML_WEB_MODEL -ErrorAction SilentlyContinue
    Warn 'Model weights not found: the page will say "no model" but the pipeline view still works.'
  }

  try {
    $l = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $Port)
    $l.Start(); $l.Stop()
  } catch {
    Stop-With ("Port $Port is already in use. Close the other server, or run: powershell -File ml_tools.ps1 -Action run -Port 8001")
  }

  $argList = @() + $py.Args + @('ml_service\web\server.py', '--port', "$Port")
  $p = Start-Process -FilePath $py.Exe -ArgumentList $argList -NoNewWindow -PassThru
  $up = $false
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    if ($p.HasExited) { break }
    try { Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; $up = $true; break } catch {}
  }
  if ($up) {
    Ok "Open http://127.0.0.1:$Port (opening your browser). Press Ctrl+C or close this window to stop."
    Start-Process "http://127.0.0.1:$Port"
  } elseif ($p.HasExited) {
    Stop-With 'The server stopped right after starting. Read the message above.'
  } else {
    Warn "The server is slow to answer. Try http://127.0.0.1:$Port in your browser."
  }
  Wait-Process -Id $p.Id
  Info 'Server stopped.'
  exit 0
}
