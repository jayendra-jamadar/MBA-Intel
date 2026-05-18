param(
  [string]$Version = "mbaintel-ai-production"
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = Join-Path $Root "dist"
$Stage = Join-Path $Dist $Version
$ZipPath = Join-Path $Dist "$Version.zip"

if (Test-Path -LiteralPath $Stage) {
  Remove-Item -LiteralPath $Stage -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

$excludeNames = @(".git", "_archive", "data", "dist", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", ".env")

Get-ChildItem -LiteralPath $Root -Force | Where-Object { $excludeNames -notcontains $_.Name } | ForEach-Object {
  Copy-Item -LiteralPath $_.FullName -Destination $Stage -Recurse -Force
}

Get-ChildItem -LiteralPath $Stage -Recurse -Force -Directory |
  Where-Object { @("__pycache__", ".pytest_cache", "node_modules", ".venv", "venv") -contains $_.Name } |
  Remove-Item -Recurse -Force

Get-ChildItem -LiteralPath $Stage -Recurse -Force -File |
  Where-Object { $_.Name -like "*.pyc" -or $_.Name -like "*.pyo" -or $_.Name -like "*.sqlite3*" -or $_.Name -eq ".env" } |
  Remove-Item -Force

New-Item -ItemType Directory -Force -Path (Join-Path $Stage "data") | Out-Null
Set-Content -Path (Join-Path $Stage "data/.gitkeep") -Value ""

if (Test-Path -LiteralPath $ZipPath) {
  Remove-Item -LiteralPath $ZipPath -Force
}
$packageItems = Get-ChildItem -LiteralPath $Stage -Force
Compress-Archive -Path $packageItems.FullName -DestinationPath $ZipPath -Force

Write-Output $ZipPath
