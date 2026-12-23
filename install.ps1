$ErrorActionPreference = "Stop"

$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Dir ".venv"

Write-Host "Instalando ResoNexuz en $Dir..."
# $ErrorActionPreference no detiene el guion cuando falla un programa externo: hay que mirar $LASTEXITCODE.
python -c "import sys; sys.exit(sys.version_info < (3, 11))"
if ($LASTEXITCODE -ne 0) { throw "ResoNexuz necesita Python 3.11 o posterior." }
python -m venv $Venv
if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el entorno virtual en $Venv." }
& "$Venv\Scripts\python.exe" -m pip install --upgrade pip | Out-Null
& "$Venv\Scripts\python.exe" -m pip install -e "${Dir}[audio]"
if ($LASTEXITCODE -ne 0) { throw "Falló la instalación de las dependencias." }

$Launcher = Join-Path $Dir "resonexuz.bat"
# %~dp0 es la carpeta del .bat: así funciona aunque la ruta tenga tildes (el archivo se guarda en ASCII).
"@echo off`r`n`"%~dp0.venv\Scripts\python.exe`" -m resonexuz %*" | Set-Content -Path $Launcher -Encoding ASCII

Write-Host ""
Write-Host "Listo. Ejecuta:"
Write-Host "  .\resonexuz.bat --windowed --with-ui   # visualizador + configurador web"
Write-Host "  .\resonexuz.bat --ui                   # solo configurador web"
Write-Host "  .\resonexuz.bat --wallpaper            # modo fondo en Windows"
