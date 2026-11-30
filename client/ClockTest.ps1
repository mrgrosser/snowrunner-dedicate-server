$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$steam = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam').SteamPath
$accounts = @(Get-ChildItem -LiteralPath (Join-Path $steam 'userdata') -Directory | ForEach-Object {
    $remote = Join-Path $_.FullName '1465360\remote'
    if (Test-Path -LiteralPath (Join-Path $remote 'CompleteSave.cfg')) { $remote }
})
if ($accounts.Count -ne 1) { throw 'Expected a single Steam account with a SnowRunner campaign.' }
$remote = $accounts[0]
$file = Join-Path $remote 'CompleteSave2.cfg'
$reservation = Join-Path $PSScriptRoot 'reserved-slot-three.txt'
if (Get-Process SnowRunner -ErrorAction SilentlyContinue) { throw 'Exit SnowRunner, then run this tool.' }
if (!(Test-Path -LiteralPath $reservation)) {
    if ((Test-Path -LiteralPath $file) -or (Get-ChildItem -LiteralPath $remote -Filter '2_*')) {
        throw 'Slot 3 already has campaign data. Choose another test arrangement.'
    }
    Set-Content -LiteralPath $reservation -Value $remote
    Write-Host 'Slot 3 was empty. In SnowRunner start a New Campaign in slot 3. Once outside in Black River, return to the main menu, exit the game, and run this tool again.'
    return
}
if ((Get-Content -LiteralPath $reservation -Raw).Trim() -ne $remote) { throw 'Test account changed.' }
if (!(Test-Path -LiteralPath $file)) { throw 'The reserved campaign has not been created.' }
$digest = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
& (Join-Path $PSScriptRoot 'JoinWorld.exe') --kit $PSScriptRoot --remote $remote --slot 3 --clock-test-sha256 $digest
if ($LASTEXITCODE -ne 0) { throw 'Clock preparation failed.' }
Write-Host 'Launch SnowRunner and load slot 3. Check the time on the native map.'
