# Chạy toàn bộ bộ kiểm thử song song ổn định trên Windows (pytest-xdist)
# Tự động chọn tối ưu tối đa 6 worker (theo số luồng CPU thực tế) + khóa BLAS 1 luồng/worker để tránh tràn RAM & timeout Streamlit AppTest
param(
    [int]$Workers = 0,
    [string[]]$ExtraArgs = @()
)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PytestExe = Join-Path $RepoRoot "venv\Scripts\pytest.exe"

if ($Workers -le 0) {
    $cpuCount = [Environment]::ProcessorCount
    $Workers = [Math]::Min(6, [Math]::Max(2, [int]($cpuCount / 2)))
}

$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:NUMEXPR_NUM_THREADS = "1"

Write-Host "Running parallel pytest (-n $Workers --dist worksteal, BLAS=1 thread/worker)..." -ForegroundColor Cyan
& $PytestExe -n $Workers --dist worksteal -q @ExtraArgs
exit $LASTEXITCODE
