param([string]$SteamApps = "D:\steam\steamapps", [switch]$BuildIfNeeded)
$ErrorActionPreference = "Stop"
$source = Join-Path $PSScriptRoot "..\build\SpirePilot.jar"
$game = Join-Path ([IO.Path]::GetFullPath($SteamApps)) "common\SlayTheSpire"
$mods = Join-Path $game "mods"
$target = Join-Path $mods "SpirePilot.jar"
$manifest = Join-Path $PSScriptRoot "ModTheSpire.json"
$expected = [version](Get-Content -Raw -Encoding UTF8 -LiteralPath $manifest | ConvertFrom-Json).version
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Get-SpirePilotVersion([string]$Path) {
    $archive = [IO.Compression.ZipFile]::OpenRead($Path)
    try {
        $entry = $archive.GetEntry("ModTheSpire.json")
        if (-not $entry -or $entry.Length -gt 16384 -or
                -not $archive.GetEntry("spirepilot/Collector.class") -or
                -not $archive.GetEntry("spirepilot/Publisher.class")) {
            throw "Unrecognized collector: $Path"
        }
        $reader = [IO.StreamReader]::new($entry.Open())
        try { $meta = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
        if ($meta.modid -cne "spirepilot" -or $meta.name -cne "SpirePilot" -or -not $meta.version) {
            throw "Different Mod: $Path"
        }
        return [version]$meta.version
    } finally {
        $archive.Dispose()
    }
}

foreach ($file in @((Join-Path $game "desktop-1.0.jar"),
        (Join-Path $SteamApps "workshop\content\646570\1605060445\ModTheSpire.jar"),
        (Join-Path $SteamApps "workshop\content\646570\1605833019\BaseMod.jar"))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing: $file" }
}
if ($BuildIfNeeded) {
    $sources = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot "src\spirepilot") -Filter "*.java"
    if (-not (Test-Path -LiteralPath $source) -or (Get-SpirePilotVersion $source) -ne $expected -or
            ($sources | Where-Object LastWriteTimeUtc -gt (Get-Item -LiteralPath $source).LastWriteTimeUtc)) {
        & (Join-Path $PSScriptRoot "build.ps1") -SteamApps $SteamApps
    }
}
if ((Get-SpirePilotVersion $source) -ne $expected) { throw "Rebuild SpirePilot $expected before installing." }

$hash = (Get-FileHash -LiteralPath $source).Hash
$backups = Join-Path $game "SpirePilot-backups"
foreach ($path in @($mods, $target, $backups)) {
    if ((Test-Path -LiteralPath $path) -and
            ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Cannot install through a link: $path"
    }
}
$updating = Test-Path -LiteralPath $target
if ($updating) {
    $previousHash = (Get-FileHash -LiteralPath $target).Hash
    if ($previousHash -eq $hash) {
        Write-Output "Already installed: $target"
        return
    }
    $previous = Get-SpirePilotVersion $target
    if ($previous -gt $expected) { throw "Refusing to downgrade SpirePilot $previous." }
}
if (Get-Process -Name java,javaw,SlayTheSpire -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowTitle -match 'Slay the Spire|ModTheSpire' }) {
    throw "Please close Slay the Spire and ModTheSpire before installing."
}

[IO.Directory]::CreateDirectory($mods) | Out-Null
$token = [Guid]::NewGuid().ToString("N")
$temp = Join-Path $mods "SpirePilot-$token.tmp"
[IO.File]::Copy($source, $temp, $false)
try {
    if ((Get-FileHash -LiteralPath $temp).Hash -ne $hash) { throw "Copy verification failed." }
    if ($updating) {
        [IO.Directory]::CreateDirectory($backups) | Out-Null
        $backup = Join-Path $backups "SpirePilot-$previous-$token.jar"
        if ((Get-FileHash -LiteralPath $target).Hash -ne $previousHash) {
            throw "Installed collector changed during update."
        }
        [IO.File]::Replace($temp, $target, $backup)
        Write-Output "Previous collector saved as: $backup"
    } else {
        [IO.File]::Move($temp, $target)
    }
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
}
Write-Output "Installed SpirePilot $expected at $target"
Write-Output "Enable BaseMod and SpirePilot in ModTheSpire."
