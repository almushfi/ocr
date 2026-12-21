param([Parameter(Mandatory=$true)][string]$Destination,[Parameter(Mandatory=$true)][string]$DatabaseUrl,[Parameter(Mandatory=$true)][string]$StorageRoot)
$ErrorActionPreference='Stop'
$target=[IO.Path]::GetFullPath($Destination);New-Item -ItemType Directory -Path $target -Force | Out-Null
$storage=[IO.Path]::GetFullPath($StorageRoot);if(-not (Test-Path -LiteralPath $storage -PathType Container)){throw 'Storage root not found'}
& pg_dump --format=custom --file (Join-Path $target 'database.dump') --dbname $DatabaseUrl
if($LASTEXITCODE -ne 0){throw 'pg_dump failed'}
tar -czf (Join-Path $target 'storage.tar.gz') -C $storage .
if($LASTEXITCODE -ne 0){throw 'storage backup failed'}
Get-FileHash (Join-Path $target 'database.dump'),(Join-Path $target 'storage.tar.gz') -Algorithm SHA256 | ForEach-Object {"$($_.Hash.ToLower())  $([IO.Path]::GetFileName($_.Path))"} | Set-Content (Join-Path $target 'SHA256SUMS')
