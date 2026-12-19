#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$python = Join-Path $root '.venv\Scripts\python.exe'
$base = & $python -I -c "import sys; assert sys.maxsize > 2**32 and sys.version_info[:2] == (3, 14); print(sys.base_prefix)"
if ($LASTEXITCODE -ne 0) { throw 'Gunakan .venv Python 3.14 x64.' }
& $python -I -B -c "import xlwt"
if ($LASTEXITCODE -ne 0) { throw 'Pasang requirements.txt di .venv agar ekspor XLS tersedia.' }
$dest = Join-Path $root 'dist\DathafaApps'
$runtime = Join-Path $dest 'runtime'
$app = Join-Path $dest 'app'
foreach ($folder in @($runtime, $app)) {
    $null = New-Item -ItemType Directory -Path $folder -Force
}

function Copy-RuntimeFolder([string]$source, [string]$target, [string[]]$skip = @()) {
    $ignore = @('__pycache__', '.cache') + $skip
    & robocopy.exe $source $target /E /MT:8 /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS /XD $ignore /XF '*.pyc' '*.pyo'
    if ($LASTEXITCODE -ge 8) { throw "Gagal menyalin $source" }
}

foreach ($file in 'python.exe','python314.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt') {
    Copy-Item -LiteralPath (Join-Path $base $file) -Destination $runtime
}
Copy-RuntimeFolder "$base\DLLs" "$runtime\DLLs"
Copy-RuntimeFolder "$base\Lib" "$runtime\Lib" @('site-packages','test','idlelib','ensurepip','turtledemo')
$site = Join-Path $root '.venv\Lib\site-packages'
Copy-RuntimeFolder $site "$runtime\Lib\site-packages" @('pip','pip-*.dist-info','playwright','playwright-*.dist-info','xlrd','xlrd-*.dist-info','tests','test',"$site\torch\include")
foreach ($file in 'app.py','flock.py','excelreport.py','evidence.py','language.py','model.pt','windows\desktop.py') {
    Copy-Item -LiteralPath (Join-Path $root $file) -Destination $app
}
foreach ($dir in 'static','templates','contoh','models\qwen') {
    Copy-RuntimeFolder "$root\$dir" "$app\$dir"
}
Copy-Item -LiteralPath "$root\LICENSE" -Destination $dest
Copy-Item -LiteralPath "$PSScriptRoot\README.md" -Destination $dest
Copy-Item -LiteralPath "$root\README.md" -Destination "$app\README.md"
foreach ($item in @{
    'model.pt'='4fe84fa1aa3459a288ecc2408ad7da9218b629561b57eb4e38465500c5ce2fb6'
    'models\qwen\model.safetensors'='fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe'
}.GetEnumerator()) {
    if ((Get-FileHash -LiteralPath (Join-Path $app $item.Key)).Hash -ne $item.Value) {
        throw "Checksum tidak cocok untuk $($item.Key)"
    }
}
Write-Output "Runtime dan model siap di $dest"
