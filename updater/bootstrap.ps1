# Windows x64: official embedded Python, no global install or admin required.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$version = '3.14.11'
$sha256 = '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'
$runtime = Join-Path $root "python-$version-amd64"
$exe = Join-Path $runtime 'python.exe'
if (Test-Path -LiteralPath $exe -PathType Leaf) {
    & $exe -c 'import sys, ssl, urllib.request, zipfile, msvcrt; assert sys.version_info >= (3,9)'
    if ($LASTEXITCODE -eq 0) { exit 0 }
    throw 'Python local corrompido. Remova a pasta python-* do updater e tente novamente.'
}
if (-not [Environment]::Is64BitOperatingSystem -or ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64')) {
    throw 'Este bootstrap requer Windows x64 (AMD64).'
}
$stage = Join-Path $root ('.python-stage-' + [Guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path $stage | Out-Null
    $zip = Join-Path $stage 'python.zip'
    $extract = Join-Path $stage 'runtime'
    $url = "https://www.python.org/ftp/python/$version/python-$version-embed-amd64.zip"
    Write-Host "[TDT] Preparando Python portatil $version..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    for ($i = 1; $i -le 3; $i++) {
        try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 180; break }
        catch { if ($i -eq 3) { throw }; Start-Sleep -Seconds $i }
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLowerInvariant() -ne $sha256) { throw 'SHA-256 do Python incorreto. Instalacao cancelada.' }
    Expand-Archive -LiteralPath $zip -DestinationPath $extract
    & (Join-Path $extract 'python.exe') -c 'import ssl, urllib.request, zipfile, msvcrt'
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao validar Python portatil.' }
    if (-not (Test-Path -LiteralPath $runtime)) { Move-Item -LiteralPath $extract -Destination $runtime }
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Python portatil indisponivel.' }
    Write-Host '[TDT] Python pronto.'
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
