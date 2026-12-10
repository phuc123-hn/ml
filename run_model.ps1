# run_model.ps1 - install deps in a local venv, run all tests, run the dev model harness.
# Usage (any folder):  powershell -ExecutionPolicy Bypass -File .\run_model.ps1
# Optional: -RunPipeline (rebuild records.jsonl/split.csv from .data/ if missing), -SkipInstall
param(
  [string]$Repo = $PSScriptRoot,
  [switch]$RunPipeline,
  [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
function Stop-Run($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; exit 1 }
function Step($msg) { Write-Host ""; Write-Host "== $msg" -ForegroundColor Cyan }

if (-not (Test-Path "$Repo\ml_service\pipeline\config_m1.json")) { Stop-Run "ml_service\pipeline\config_m1.json not found under $Repo" }
Set-Location $Repo

Step "Python"
$pyExe = $null; $pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $pyExe = "py"; $pyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $pyExe = "python" }
else { Stop-Run "Python 3 not found. Install it from python.org and re-run." }
$vpy = "$Repo\.venv-ml\Scripts\python.exe"
if (-not (Test-Path $vpy)) {
  & $pyExe @pyArgs -m venv "$Repo\.venv-ml"
  if ($LASTEXITCODE -ne 0) { Stop-Run "could not create .venv-ml" }
}
& $vpy --version

if (-not $SkipInstall) {
  Step "Install dependencies (numpy, scikit-learn) into .venv-ml"
  & $vpy -m pip install --quiet --upgrade pip
  & $vpy -m pip install --quiet -r "ml_service\requirements-model.txt"
  if ($LASTEXITCODE -ne 0) { Stop-Run "pip install failed (check the network and re-run)" }
}
& $vpy -c "import sklearn, numpy; print('scikit-learn', sklearn.__version__, '| numpy', numpy.__version__)"

# .venv-ml must never be committed
if (Test-Path ".gitignore") {
  if (-not (Select-String -Path ".gitignore" -Pattern "^\.venv-ml/?$" -Quiet)) { Add-Content ".gitignore" "`n.venv-ml/" }
} else { Set-Content ".gitignore" ".venv-ml/" }

Step "M1 inputs"
$need = @("ml_service\data\interim\records.jsonl", "ml_service\data\processed\split.csv", "ml_service\data\processed\split_manifest.json")
$missing = @($need | Where-Object { -not (Test-Path $_) })
if ($missing.Count -gt 0) {
  if (-not $RunPipeline) { Stop-Run ("missing: " + ($missing -join ", ") + ". Re-run with -RunPipeline (needs the downloaded datasets in .data\).") }
  $cfg = "ml_service\pipeline\config_m1.json"
  & $vpy ml_service\pipeline\prepare_raw.py; if ($LASTEXITCODE -ne 0) { Stop-Run "prepare_raw failed" }
  & $vpy ml_service\pipeline\step1_ingest.py --config $cfg; if ($LASTEXITCODE -ne 0) { Stop-Run "step1_ingest failed" }
  & $vpy ml_service\pipeline\step2_audit.py --config $cfg
  & $vpy ml_service\pipeline\step3_split.py --config $cfg; if ($LASTEXITCODE -ne 0) { Stop-Run "step3_split failed" }
}
Write-Host "inputs present"

Step "Tests"
& $vpy ml_service\tests\test_pipeline_m1.py; if ($LASTEXITCODE -ne 0) { Stop-Run "pipeline tests FAILED" }
& $vpy ml_service\tests\test_model.py;       if ($LASTEXITCODE -ne 0) { Stop-Run "model tests FAILED" }

Step "Dev model run (train + val only; the test split stays locked)"
& $vpy ml_service\model\train_eval.py --root $Repo
if ($LASTEXITCODE -eq 2) { Stop-Run "inputs differ from split_manifest.json: re-run with -RunPipeline after deleting ml_service\data\interim\records.jsonl" }
if ($LASTEXITCODE -ne 0) { Stop-Run "train_eval failed" }

Step "Report"
Get-Content "ml_service\reports\model_dev_report.md"
Step "Output files (SHA-256)"
Get-FileHash ml_service\reports\results\model_dev_metrics.csv, ml_service\reports\results\source_probe.csv, ml_service\reports\results\model_dev_run.json, ml_service\reports\model_dev_report.md | Format-Table Hash, @{n="File";e={Split-Path $_.Path -Leaf}} -AutoSize
Write-Host ""
Write-Host "DONE. Send back: model_dev_metrics.csv, source_probe.csv, model_dev_run.json (counts only, no request text)." -ForegroundColor Green
