param([string]$SteamRoot = "${env:ProgramFiles(x86)}\Steam", [string]$Library = $SteamRoot)
$ErrorActionPreference = 'Stop'
$apps = Join-Path $Library steamapps
$manifest = Get-Content -Raw (Join-Path $apps appmanifest_1465360.acf)
function Read-ManifestValue($key) {
    if ($manifest -match ('"' + $key + '"\s+"([^"]+)"')) { return $Matches[1] }
    throw "Missing Steam manifest field $key"
}
$bin = Join-Path $apps ("common\{0}\Sources\Bin" -f (Read-ManifestValue installdir))
$exe = Get-Item (Join-Path $bin SnowRunner.exe)
$libraries = 'steam_api64.dll','EOSSDK-Win64-Shipping.dll','msvcr120.dll','tbb.dll'
foreach ($name in $libraries) {
    if (!(Test-Path -LiteralPath (Join-Path $bin $name))) { throw "Missing $name" }
}
$profiles = @(Get-ChildItem (Join-Path $SteamRoot userdata) -Directory | Where-Object {
    Test-Path -LiteralPath (Join-Path $_.FullName '1465360\remote')
})
[ordered]@{
    steam_app = 1465360
    build_id = Read-ManifestValue buildid
    version = $exe.VersionInfo.ProductVersion
    executable_sha256 = (Get-FileHash $exe.FullName).Hash
    libraries_present = $libraries
    steam_remote_directories = $profiles.Count
} | ConvertTo-Json
