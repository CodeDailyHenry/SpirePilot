param(
    [string]$SteamApps = "D:\steam\steamapps",
    [string]$Jdk = $env:JAVA_HOME
)
$ErrorActionPreference = "Stop"
$game = Join-Path $SteamApps "common\SlayTheSpire\desktop-1.0.jar"
$mods = Join-Path $SteamApps "workshop\content\646570"
$mts = Join-Path $mods "1605060445\ModTheSpire.jar"
$base = Join-Path $mods "1605833019\BaseMod.jar"
$javac = Join-Path $Jdk "bin\javac.exe"
$jar = Join-Path $Jdk "bin\jar.exe"
foreach ($file in @($game, $base, $mts, $javac, $jar)) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing: $file" }
}
$build = Join-Path $PSScriptRoot "..\build"
$classes = Join-Path $build "classes"
$output = Join-Path $build "SpirePilot.jar"
New-Item -Path $classes -ItemType Directory -Force | Out-Null
$sources = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot "src\spirepilot") -Filter "*.java"
& $javac -proc:none -encoding UTF-8 -source 8 -target 8 -classpath "$game;$mts;$base" -d $classes $sources.FullName
if ($LASTEXITCODE -ne 0) { throw "Collector compilation failed" }
& $jar cf $output -C $classes spirepilot -C $PSScriptRoot ModTheSpire.json
if ($LASTEXITCODE -ne 0) { throw "Collector packaging failed" }
Write-Output (Resolve-Path -LiteralPath $output).Path
