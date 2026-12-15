# Run from Windows PowerShell or pwsh with Python 3.12 x64 in a clean venv.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$env:PYTHONUTF8 = '1'
python -m pip install -r desktop/requirements.txt
if ($LASTEXITCODE) { throw 'Desktop dependencies could not be installed' }
python desktop/notices.py
if ($LASTEXITCODE) { throw 'Notices failed' }
python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx `
    --name GridTensor --icon desktop/grid.ico `
    --add-data "build/ThirdPartyNotices.txt:desktop" `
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
    $failureLog = Join-Path $check.FullName 'check.log'
    if (Test-Path $failureLog) { Get-Content -Encoding UTF8 $failureLog }
    throw 'EXE self-test timed out'
}
$log = Join-Path $check.FullName 'check.log'
if (Test-Path $log) { Get-Content -Encoding UTF8 $log }
$report = Join-Path $check.FullName 'check.json'
if ($process.ExitCode -ne 0 -or !(Test-Path $report)) { throw "EXE failed: $($process.ExitCode)" }
Get-Content $report
if ((Get-Content $report -Raw | ConvertFrom-Json).status -ne 'passed') { throw 'Check failed' }
Copy-Item $report dist/
Copy-Item build/ThirdPartyNotices.txt dist/
Copy-Item (Join-Path $check.FullName '*.png') dist/
$hash = (Get-FileHash dist/GridTensor.exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne (Get-FileHash $binary.FullName -Algorithm SHA256).Hash) { throw 'EXE hash mismatch' }
Write-Host "GridTensor.exe SHA256 $hash"
Write-Host "GridTensor.exe size $($binary.Length)"
"$hash  GridTensor.exe" | Set-Content -Encoding ascii dist/GridTensor.exe.sha256
# Confirm the plain double-click path also creates a window and a persistent database.
$localData = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = (New-Item -ItemType Directory -Path (Join-Path $check.FullName 'Local Data')).FullName
    $launch = Start-Process -FilePath $binary.FullName -WorkingDirectory $check.FullName -PassThru
    $deadline = (Get-Date).AddSeconds(75)
    do {
        Start-Sleep -Milliseconds 500
        $window = Get-Process -Name GridTensor -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -eq $binary.FullName -and $_.MainWindowTitle -eq 'GridTensor' } |
            Select-Object -First 1
    } until ($window -or $launch.HasExited -or (Get-Date) -gt $deadline)
    if (!$window) { throw 'No GridTensor window found' }
    if (!(Test-Path (Join-Path $env:LOCALAPPDATA 'GridTensor/example/demo.sqlite'))) {
        throw 'First start did not create its data'
    }
    Start-Sleep -Seconds 1
    if (!$window.CloseMainWindow() -or !$launch.WaitForExit(30000) -or $launch.ExitCode -ne 0) {
        throw 'Normal close failed'
    }
    Write-Host 'Normal Windows launch and close passed'
} finally {
    $env:LOCALAPPDATA = $localData
}
Remove-Item -Recurse -Force -LiteralPath $check.FullName
