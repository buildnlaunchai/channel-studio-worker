# Channel Studio: install the agent on this Windows PC in one go (PowerShell).
#   $t='<agent token>'; irm https://raw.githubusercontent.com/buildnlaunchai/channel-studio-worker/main/install-agent.ps1 | iex
# It gets a private Node.js when the PC has none, the agent, signs it in with the token, gets its render tools once
# and starts it at every logon. Running it again updates the agent.
$ErrorActionPreference = 'Stop'
$HubUrl = 'https://vlriwrwboanzghwydvuu.supabase.co/functions/v1/ytch-worker'
$RepoZip = 'https://codeload.github.com/buildnlaunchai/channel-studio-worker/zip/refs/heads/main'
$NodeVersion = 'v22.12.0'
$Dir = Join-Path $env:APPDATA 'channel-studio-render-agent'
$App = Join-Path $Dir 'app'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null

function Say($m) { Write-Host ''; Write-Host $m -ForegroundColor Cyan }

$Node = $null
$have = Get-Command node -ErrorAction SilentlyContinue
if ($have) {
  $v = (& node -e "process.stdout.write(process.versions.node)").Split('.')
  if ([int]$v[0] -gt 18 -or ([int]$v[0] -eq 18 -and [int]$v[1] -ge 17)) { $Node = $have.Source }
}
if (-not $Node) {
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
  Say "Getting Node.js $NodeVersion (once, only for Channel Studio)..."
  $zip = Join-Path $env:TEMP 'cs-node.zip'
  Invoke-WebRequest "https://nodejs.org/dist/$NodeVersion/node-$NodeVersion-win-$arch.zip" -OutFile $zip -UseBasicParsing
  $tmp = Join-Path $Dir 'node.new'
  if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
  Expand-Archive $zip -DestinationPath $tmp
  $inner = Get-ChildItem $tmp | Select-Object -First 1
  $nodeDir = Join-Path $Dir 'node'
  if (Test-Path $nodeDir) { Remove-Item $nodeDir -Recurse -Force }
  Move-Item $inner.FullName $nodeDir
  Remove-Item $tmp -Recurse -Force; Remove-Item $zip -Force
  $Node = Join-Path $nodeDir 'node.exe'
}

Say 'Getting the Channel Studio agent...'
$zip = Join-Path $env:TEMP 'cs-agent.zip'
Invoke-WebRequest $RepoZip -OutFile $zip -UseBasicParsing
$tmp = Join-Path $Dir 'repo.new'
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive $zip -DestinationPath $tmp
if (Test-Path $App) { Remove-Item $App -Recurse -Force }
Move-Item (Join-Path $tmp 'channel-studio-worker-main\ytch-render-agent') $App
Remove-Item $tmp -Recurse -Force; Remove-Item $zip -Force
Set-Location $App

$token = if ($t) { $t } else { $null }
if (-not $token -and -not (Test-Path (Join-Path $Dir 'token'))) {
  $s = Read-Host -AsSecureString 'Paste your agent token from Channel Studio'
  $token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}
if ($token) { $token | & $Node bin\agent.mjs login --url $HubUrl; Remove-Variable token; Remove-Variable t -ErrorAction SilentlyContinue }

Say 'Getting the render tools (once, a few minutes)...'
& $Node bin\agent.mjs prepare
Say 'Starting it at every logon...'
& $Node bin\agent.mjs install-service
& $Node bin\agent.mjs status
Say 'Done. Your PC is connected to Channel Studio. You can close this window.'
