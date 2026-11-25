# Prepare the offline payload for the Jarvis Lite installer:
#   packaging\payload\OllamaSetup.exe          official Ollama installer
#   packaging\payload\ollama-models\...         the light model (manifest + blobs)
#
# The model is copied from this PC's Ollama store, so it must be pulled once:
#   ollama pull qwen3:4b
# Nothing is downloaded unless -Download is given (then only the official
# OllamaSetup.exe from ollama.com).  build_windows.ps1 bundles the payload
# automatically when both parts exist.
param(
    [string]$Model = "qwen3:4b",
    [string]$OllamaSetup = "",
    [switch]$Download
)
$ErrorActionPreference = "Stop"
$payload = Join-Path $PSScriptRoot "payload"
$modelsOut = Join-Path $payload "ollama-models"
New-Item -ItemType Directory -Force $payload | Out-Null

# --- Ollama installer -------------------------------------------------------
$setupOut = Join-Path $payload "OllamaSetup.exe"
if ($OllamaSetup) {
    Copy-Item -LiteralPath $OllamaSetup -Destination $setupOut -Force
} elseif ($Download) {
    Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $setupOut
} elseif (-not (Test-Path -LiteralPath $setupOut)) {
    throw "No OllamaSetup.exe: pass -OllamaSetup <path> or -Download."
}
$signature = Get-AuthenticodeSignature -LiteralPath $setupOut
if ($signature.Status -ne "Valid") {
    throw "OllamaSetup.exe signature is $($signature.Status); refusing to bundle it."
}
Write-Host "Ollama installer: $setupOut ($([math]::Round((Get-Item $setupOut).Length / 1MB)) MB, signed by $($signature.SignerCertificate.Subject))"

# --- Model ------------------------------------------------------------------
$store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $env:USERPROFILE ".ollama\models" }
$name, $tag = $Model.Split(":", 2)
if (-not $tag) { $tag = "latest" }
$manifestRel = "manifests\registry.ollama.ai\library\$name\$tag"
$manifestPath = Join-Path $store $manifestRel
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "Model $Model is not in $store. Run: ollama pull $Model"
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$digests = @($manifest.config.digest) + @($manifest.layers | ForEach-Object { $_.digest })

if (Test-Path -LiteralPath $modelsOut) { Remove-Item -LiteralPath $modelsOut -Recurse -Force }
$manifestOut = Join-Path $modelsOut $manifestRel
New-Item -ItemType Directory -Force (Split-Path -Parent $manifestOut) | Out-Null
Copy-Item -LiteralPath $manifestPath -Destination $manifestOut
New-Item -ItemType Directory -Force (Join-Path $modelsOut "blobs") | Out-Null
$total = 0
foreach ($digest in $digests) {
    $blobName = $digest -replace ":", "-"
    $blob = Join-Path $store "blobs\$blobName"
    if (-not (Test-Path -LiteralPath $blob)) { throw "Missing blob $blobName for $Model" }
    Copy-Item -LiteralPath $blob -Destination (Join-Path $modelsOut "blobs\$blobName")
    $total += (Get-Item -LiteralPath $blob).Length
}
Write-Host "Model $Model copied: $($digests.Count) files, $([math]::Round($total / 1GB, 2)) GB"
Write-Host "Payload ready in $payload. Run packaging\build_windows.ps1 to build the offline installer."
