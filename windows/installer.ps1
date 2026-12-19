$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$tools = Join-Path (Get-Location) '.venv\win-build'
$compiler = Join-Path $tools 'Inno\ISCC.exe'
$vc = Join-Path $tools 'vc_redist.x64.exe'
$signature = Get-AuthenticodeSignature -LiteralPath $vc
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Microsoft Corporation') {
    throw 'Tanda tangan VC++ tidak sesuai.'
}
if (!(Test-Path -LiteralPath $compiler)) { throw 'Pasang Inno Setup 7 portabel di .venv\win-build\Inno.' }
& $compiler /Qp .\windows\DathafaApps.iss
if ($LASTEXITCODE -ne 0) { throw 'Kompilasi installer gagal.' }
Get-Item .\dist\DathafaApps-Setup.exe | Select-Object FullName, Length
Get-FileHash .\dist\DathafaApps-Setup.exe | Format-List Hash
