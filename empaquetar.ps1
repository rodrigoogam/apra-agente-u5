# Empaqueta APRA U5, genera hashes y lo instala en una carpeta limpia para verificarlo.
# Uso (desde apra_agente, con el .venv activo):  .\empaquetar.ps1
$ErrorActionPreference = "Stop"
$raiz = $PSScriptRoot
$dist = Join-Path $raiz "dist"
New-Item -ItemType Directory -Force $dist | Out-Null

# 1) Paquete = exactamente lo que está en git (sin .env, modelos, logs ni memoria)
$zip = Join-Path $dist "apra-u5.zip"
git -C $raiz archive --format zip -o $zip HEAD
Write-Host "Paquete: $zip"

# 2) Hashes: paquete + SBOM + modelo (el modelo NO va en el paquete; su hash permite verificar la descarga)
$modelo = Join-Path $HOME "models\OpenVINO\Qwen3-4B-int4-ov\openvino_model.bin"
$archivos = @($zip, (Join-Path $raiz "sbom.json"))
if (Test-Path $modelo) { $archivos += $modelo }
$lineas = foreach ($a in $archivos) { "{0}  {1}" -f (Get-FileHash $a -Algorithm SHA256).Hash.ToLower(), (Split-Path $a -Leaf) }
$lineas | Set-Content (Join-Path $raiz "SHA256SUMS.txt") -Encoding utf8
Get-Content (Join-Path $raiz "SHA256SUMS.txt")

# 3) Instalación en carpeta limpia + verificación
$limpia = Join-Path $env:TEMP ("apra-limpia-" + (Get-Date -Format "HHmmss"))
Expand-Archive $zip -DestinationPath $limpia
Write-Host "`nInstalando en carpeta limpia: $limpia"
$esperado = ((Get-Content (Join-Path $raiz "SHA256SUMS.txt"))[0] -split "\s+")[0]
$actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
if ($esperado -ne $actual) { throw "El hash del paquete NO coincide" }
Write-Host "Hash del paquete verificado: $actual"
Push-Location $limpia
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
& .\.venv\Scripts\python.exe -m pytest -q
$env:PYTHONPATH = "src"
& .\.venv\Scripts\python.exe -m apra.politica
Remove-Item Env:PYTHONPATH
Pop-Location
Write-Host "`nPaquete verificado en carpeta limpia."
