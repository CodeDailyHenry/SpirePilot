param([string]$SteamApps = "D:\steam\steamapps")
$ErrorActionPreference = "Stop"
$source = Join-Path $PSScriptRoot "..\build\SpirePilot.jar"
$game = Join-Path $SteamApps "common\SlayTheSpire"
$mods = Join-Path $game "mods"
$target = Join-Path $mods "SpirePilot.jar"
foreach ($file in @($source, (Join-Path $game "desktop-1.0.jar"),
        (Join-Path $SteamApps "workshop\content\646570\1605060445\ModTheSpire.jar"),
        (Join-Path $SteamApps "workshop\content\646570\1605833019\BaseMod.jar"))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing: $file" }
}
if (Test-Path -LiteralPath $target) {
    if ((Get-FileHash -LiteralPath $target).Hash -eq (Get-FileHash -LiteralPath $source).Hash) {
        Write-Output "Already installed: $target"
        return
    }
    throw "A different file already exists. Back it up before updating: $target"
}
[IO.Directory]::CreateDirectory($mods) | Out-Null
[IO.File]::Copy((Resolve-Path -LiteralPath $source).Path, (Join-Path (Resolve-Path -LiteralPath $mods).Path "SpirePilot.jar"), $false)
Write-Output "Installed: $target"
Write-Output "Enable BaseMod and SpirePilot in ModTheSpire."
