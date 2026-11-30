param([ValidateSet('startup','menu','private-host','guest-joined','guest-left','host-exit')][string]$Phase = 'menu')
$ErrorActionPreference = 'Stop'
$game = @(Get-Process -Name SnowRunner -ErrorAction SilentlyContinue)
if (!$game.Count) {
    if ($Phase -ne 'host-exit') { throw 'SnowRunner is not visible in this process session.' }
}
if ($game.Count -gt 1) { throw 'Select a Windows session containing a single game client.' }
$modules = @()
$udpCount = 0
$tcp = @()
if ($game.Count) {
    $modules = @($game[0].Modules | Where-Object ModuleName -in 'steam_api64.dll','EOSSDK-Win64-Shipping.dll' | ForEach-Object ModuleName)
    $udpCount = @(Get-NetUDPEndpoint | Where-Object OwningProcess -eq $game[0].Id).Count
    $tcp = @(Get-NetTCPConnection | Where-Object OwningProcess -eq $game[0].Id | Group-Object State | Select-Object Name,Count)
}
[ordered]@{phase=$Phase; utc=[datetime]::UtcNow.ToString('o'); running=[bool]$game.Count; loaded_libraries=$modules; udp_bindings=$udpCount; tcp_states=$tcp} | ConvertTo-Json -Depth 4
