param(
    [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9.-]*$')][string]$Server,
    [Parameter(Mandatory)][ValidatePattern('^[a-z_][a-z0-9_-]*$')][string]$Login,
    [Parameter(Mandatory)][string]$IdentityFile,
    [Parameter(Mandatory)][string]$KnownHostsFile,
    [ValidateRange(1,65535)][int]$Port = 22,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$revision = git -C $repo rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $revision -notmatch '^[0-9a-f]{40}$') { throw 'Cannot identify local checkout' }
$origin = git -C $repo ls-remote --exit-code origin refs/heads/main
if ($LASTEXITCODE -ne 0 -or ($origin -split '\s+')[0] -ne $revision) {
    throw 'Push the tested revision to main before deployment.'
}
$key = (Resolve-Path -LiteralPath $IdentityFile).Path
$pins = (Resolve-Path -LiteralPath $KnownHostsFile).Path
$options = @('-p', $Port, '-i', $key, '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
    '-o', 'ForwardAgent=no', '-o', 'StrictHostKeyChecking=yes', '-o', "UserKnownHostsFile=`"$pins`"")
if ($CheckOnly) {
    $command = 'cd snowrunner-server && . ./deployment/compose.sh && compose exec -T server python deployment/healthcheck.py && compose exec -T server printenv SR_GIT_REVISION'
} else {
    $command = "cd snowrunner-server && sh deployment/deploy.sh $revision"
}
& ssh @options "$Login@$Server" $command
if ($LASTEXITCODE -ne 0) { throw "Remote deployment check returned $LASTEXITCODE" }
