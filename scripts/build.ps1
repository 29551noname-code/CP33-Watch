param([string]$Python = "", [string]$Output = "")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
if (!$Python) { $Python=Join-Path $root ".venv\Scripts\python.exe" }
if (!$Output) { $Output=Join-Path $root "dist" }
$Output=[IO.Path]::GetFullPath($Output)
if (Test-Path -LiteralPath (Join-Path $Output "CP33Watch")) { throw "Use a new output directory to preserve previous builds." }
if (Test-Path -LiteralPath (Join-Path $Output "CP33Watch-Windows-x64.exe")) { throw "Use a new output directory." }
$work=Join-Path $Output "build"
$env:PYTHONPATH=Join-Path $root "src"
$env:PYTHONUTF8="1"
$base=& $Python -c "import sys; print(sys.base_prefix)"
if ($LASTEXITCODE) { throw "Python not ready" }
$env:TCL_LIBRARY=Join-Path $base "tcl\tcl8.6"
$env:TK_LIBRARY=Join-Path $base "tcl\tk8.6"
Push-Location -LiteralPath $root
try {
    & $Python -X utf8 -B -m unittest discover -s tests
    if ($LASTEXITCODE) { throw "Unit tests failed" }
    if ((& $Python -c "import struct; print(struct.calcsize('P')*8)") -ne '64') {throw "Build with x64 Python"}
    $notices=Join-Path $work "notices"
    & $Python -X utf8 -B (Join-Path $root "scripts\notices.py") $notices
    if ($LASTEXITCODE) { throw "Missing license notices" }
    Copy-Item -LiteralPath (Join-Path $root "LICENSE") -Destination (Join-Path $notices "licenses\CP33Watch.txt")
    function Build-CP33Package([string]$Layout,[string]$AppName) {
        & $Python -X utf8 -B -m PyInstaller --name $AppName $Layout --windowed --noupx --log-level WARN --optimize 0 --distpath $Output --workpath $work --specpath $work --paths (Join-Path $root "src") --add-data "$(Join-Path $root 'src\*.js');." --add-data "$(Join-Path $root 'src\panel.html');." --add-data "$(Join-Path $notices 'licenses');licenses" --exclude-module PIL --exclude-module numpy --exclude-module pandas --exclude-module matplotlib --exclude-module IPython --exclude-module pytest (Join-Path $root "src\main.py")
        if ($LASTEXITCODE) { throw "PyInstaller failed" }
    }
    Build-CP33Package "--onedir" "CP33Watch"
    $dest=Join-Path $Output "CP33Watch"
    Copy-Item -LiteralPath (Join-Path $root "LICENSE") -Destination $dest
    foreach($f in ("README.md","THIRD_PARTY.md","QUICKSTART.txt")) {
        $path=Join-Path $root $f
        if (Test-Path -LiteralPath $path){Copy-Item -LiteralPath $path -Destination $dest}
    }
    Get-ChildItem -LiteralPath (Join-Path $root "scripts") -Filter "*.cmd" | Copy-Item -Destination $dest
    Copy-Item -LiteralPath (Join-Path $notices "licenses") -Destination $dest -Recurse
    $test=Start-Process -FilePath (Join-Path $dest "CP33Watch.exe") -WorkingDirectory $dest -ArgumentList "--ui-test" -WindowStyle Hidden -PassThru -Wait
    if ($test.ExitCode -ne 0){throw "Frozen GUI test failed"}
    Build-CP33Package "--onefile" "CP33Watch-Windows-x64"
    $single=Join-Path $Output "CP33Watch-Windows-x64.exe"
    $test=Start-Process -FilePath $single -WorkingDirectory $Output -ArgumentList "--ui-test" -WindowStyle Hidden -PassThru -Wait
    if ($test.ExitCode -ne 0){throw "Single file GUI test failed"}
    Write-Output $dest
    Write-Output $single
} finally { Pop-Location }
