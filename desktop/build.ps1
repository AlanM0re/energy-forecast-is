# Run from Windows PowerShell or pwsh with Python 3.12 x64 in a clean venv.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$env:PYTHONUTF8 = '1'
python -m pip install -r desktop/requirements.txt
if ($LASTEXITCODE) { throw 'Desktop dependencies could not be installed' }
python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx `
    --name GridTensor --icon desktop/grid.ico `
    --add-data "db/001_schema.sql:db" --add-data "desktop/grid.png:desktop" `
    --add-data "examples/history.csv:examples" --add-data "examples/fact.csv:examples" `
    --collect-data tzdata --collect-submodules sklearn.ensemble._hist_gradient_boosting `
    --hidden-import sklearn.utils._cython_blas --hidden-import sklearn.utils._typedefs `
    --hidden-import sklearn.utils._heap --hidden-import sklearn.utils._sorting `
    --hidden-import sklearn.utils._vector_sentinel --hidden-import sklearn.tree._utils `
    --exclude-module psycopg --exclude-module matplotlib --exclude-module tkinter `
    --exclude-module pytest --exclude-module IPython GridTensor.py
if ($LASTEXITCODE) { throw 'PyInstaller failed' }

# Exercise the generated executable in an empty working directory.
$check = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("GridTensor-" + [guid]::NewGuid()))
$binary = Copy-Item dist/GridTensor.exe $check.FullName -PassThru
$process = Start-Process -FilePath $binary.FullName -WorkingDirectory $check.FullName `
    -ArgumentList '--self-test check.json' -PassThru
if (-not $process.WaitForExit(180000)) {
    Stop-Process -Id $process.Id -ErrorAction SilentlyContinue
    throw 'EXE self-test timed out'
}
$log = Join-Path $check.FullName 'check.log'
if (Test-Path $log) { Get-Content -Encoding UTF8 $log }
$report = Join-Path $check.FullName 'check.json'
if ($process.ExitCode -ne 0 -or !(Test-Path $report)) { throw "EXE failed: $($process.ExitCode)" }
Get-Content $report
if ((Get-Content $report -Raw | ConvertFrom-Json).status -ne 'passed') { throw 'Check failed' }
Copy-Item $report dist/
Copy-Item (Join-Path $check.FullName '*.png') dist/
$hash = (Get-FileHash dist/GridTensor.exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne (Get-FileHash $binary.FullName -Algorithm SHA256).Hash) { throw 'EXE hash mismatch' }
Write-Host "GridTensor.exe SHA256 $hash"
Write-Host "GridTensor.exe size $($binary.Length)"
"$hash  GridTensor.exe" | Set-Content -Encoding ascii dist/GridTensor.exe.sha256
Remove-Item -Recurse -Force -LiteralPath $check.FullName
