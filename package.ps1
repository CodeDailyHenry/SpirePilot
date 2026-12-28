$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot "build\pyinstaller-cache"
    $version = & .\.venv\Scripts\python.exe -c "import spirepilot; print(spirepilot.__version__)"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid desktop version" }
    $destination = Join-Path $PSScriptRoot "dist\v$version"
    & .\.venv\Scripts\python.exe -m PyInstaller -y --windowed --onedir --name SpirePilot --specpath build `
        --distpath $destination `
        --add-data "$PSScriptRoot\spirepilot\cards.json;spirepilot" `
        --add-data "$PSScriptRoot\spirepilot\style.qss;spirepilot" `
        --add-data "$PSScriptRoot\examples;examples" "$PSScriptRoot\desktop.py"
    if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
    Copy-Item -LiteralPath LICENSE -Destination (Join-Path $destination "SpirePilot\LICENSE.txt")
    Write-Output (Resolve-Path -LiteralPath (Join-Path $destination "SpirePilot\SpirePilot.exe")).Path
} finally {
    Pop-Location
}
