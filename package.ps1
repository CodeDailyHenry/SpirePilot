$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot "build\pyinstaller-cache"
    & .\.venv\Scripts\python.exe -m PyInstaller --windowed --onedir --name SpirePilot --specpath build `
        --add-data "$PSScriptRoot\spirepilot\cards.json;spirepilot" `
        --add-data "$PSScriptRoot\spirepilot\style.qss;spirepilot" `
        --add-data "$PSScriptRoot\examples;examples" "$PSScriptRoot\desktop.py"
    if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
    Copy-Item -LiteralPath LICENSE -Destination dist\SpirePilot\LICENSE.txt
    Write-Output (Resolve-Path -LiteralPath dist\SpirePilot\SpirePilot.exe).Path
} finally {
    Pop-Location
}
