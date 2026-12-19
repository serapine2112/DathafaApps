$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath 'windows\DathafaApps.ico')) {
    & .\.venv\Scripts\python.exe .\windows\icon.py
    if ($LASTEXITCODE) { throw 'Pembuatan ikon gagal.' }
}
& $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /win32icon:windows\DathafaApps.ico /reference:System.Drawing.dll /reference:System.Windows.Forms.dll /out:dist\DathafaApps\DathafaApps.exe windows\DathafaApps.cs
if ($LASTEXITCODE) { throw 'Kompilasi DathafaApps.exe gagal.' }
Write-Output "Siap di $root\dist\DathafaApps\DathafaApps.exe"
