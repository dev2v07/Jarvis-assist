$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
# Optional isolation lets release builds run while the developer copy in dist/
# is still open. Production defaults remain unchanged.
$dist = if ($env:JARVIS_DIST_DIR) { [IO.Path]::GetFullPath($env:JARVIS_DIST_DIR) } else { Join-Path $root "dist" }
$build = if ($env:JARVIS_BUILD_DIR) { [IO.Path]::GetFullPath($env:JARVIS_BUILD_DIR) } else { Join-Path $root "build" }
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

# One pinned interpreter for both artifacts.  The bare "python" on PATH on this
# host is 3.14, which produced cp314 binaries that did not match the project.
$python = $env:JARVIS_PYTHON
if (-not $python) {
    $python = Join-Path $root "backend\jarvis_env\Scripts\python.exe"
}
if (-not (Test-Path -LiteralPath $python)) {
    throw "Project Python 3.11.9 was not found at $python. Set JARVIS_PYTHON or create backend/jarvis_env."
}
$version = (& $python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')").Trim()
if ($version -ne "3.11.9") {
    throw "Jarvis packaging requires Python 3.11.9, got $version from $python"
}
& $python -m PyInstaller --version | Out-Null

# Code signing (publisher Tandem Marketing): resolved before the long build so
# a release build with JARVIS_SIGN_REQUIRED=1 fails fast.  See sign_windows.ps1.
. "$PSScriptRoot\sign_windows.ps1"
$signing = Get-JarvisSigningConfig

New-Item -ItemType Directory -Force $dist | Out-Null

# --clean removes build/ and dist/.  Preserve user-owned mutable state first so
# a developer build never destroys chats, account state or runtime config.
$prebuild = Join-Path $root "backups\prebuild-user-data-$stamp"
New-Item -ItemType Directory -Force $prebuild | Out-Null
$legacyPaths = @(
    (Join-Path $dist "JarvisAssistant\backend_runtime\_internal\data"),
    (Join-Path $dist "JarvisAssistant\backend_runtime\_internal\config"),
    (Join-Path $dist "JarvisAssistant\backend_runtime\data"),
    (Join-Path $dist "JarvisAssistant\backend\data")
)
foreach ($legacy in $legacyPaths) {
    if (Test-Path -LiteralPath $legacy) {
        $target = Join-Path $prebuild ($legacy.Substring($dist.Length).TrimStart('\'))
        New-Item -ItemType Directory -Force (Split-Path -Parent $target) | Out-Null
        Copy-Item -LiteralPath $legacy -Destination $target -Recurse -Force
    }
}
Write-Host "Pre-build user data saved to $prebuild"

$nativePreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $build `
    (Join-Path $root "packaging\specs\JarvisBackend.spec") 2>&1 | Out-Host
$backendCode = $LASTEXITCODE
& $python -m PyInstaller --noconfirm --clean --distpath $dist --workpath $build `
    (Join-Path $root "packaging\specs\JarvisAssistant.spec") 2>&1 | Out-Host
$guiCode = $LASTEXITCODE
$ErrorActionPreference = $nativePreference
if ($backendCode -ne 0) { throw "JarvisBackend PyInstaller build failed ($backendCode)" }
if ($guiCode -ne 0) { throw "JarvisAssistant PyInstaller build failed ($guiCode)" }

$guiDir = Join-Path $dist "JarvisAssistant"
$backendDir = Join-Path $dist "JarvisBackend"
$frozenBackendDir = Join-Path $guiDir "backend_runtime"
New-Item -ItemType Directory -Force $frozenBackendDir | Out-Null
Copy-Item (Join-Path $backendDir "*") $frozenBackendDir -Recurse -Force

# Restore the pre-build user state into the fresh bundle.  The frozen runtime
# migrates it to %LOCALAPPDATA% on first start; keeping it here bridges the
# --clean rebuild without silently losing chats or config.
$restorePairs = @(
    @{ Src = (Join-Path $prebuild "JarvisAssistant\backend_runtime\_internal\data"); Dst = (Join-Path $frozenBackendDir "_internal\data") },
    @{ Src = (Join-Path $prebuild "JarvisAssistant\backend_runtime\_internal\config"); Dst = (Join-Path $frozenBackendDir "_internal\config") },
    @{ Src = (Join-Path $prebuild "JarvisAssistant\backend_runtime\data"); Dst = (Join-Path $frozenBackendDir "data") },
    @{ Src = (Join-Path $prebuild "JarvisAssistant\backend\data"); Dst = (Join-Path $guiDir "backend\data") }
)
foreach ($pair in $restorePairs) {
    if (Test-Path -LiteralPath $pair.Src) {
        if (-not (Test-Path -LiteralPath $pair.Dst)) {
            New-Item -ItemType Directory -Force (Split-Path -Parent $pair.Dst) | Out-Null
            Copy-Item -LiteralPath $pair.Src -Destination $pair.Dst -Recurse -Force
        }
    }
}

# PyInstaller can collect ICU DLLs from the bundled Poppler runtime. Those
# copies are incompatible with Qt6Core and win the Windows DLL search before
# Qt's own runtime. The desktop client does not load Poppler directly.
foreach ($conflictingIcu in @("icuuc.dll", "icudt78.dll")) {
    $conflictingPath = Join-Path $guiDir $conflictingIcu
    if (Test-Path -LiteralPath $conflictingPath) {
        Remove-Item -LiteralPath $conflictingPath -Force
    }
}

# Defensive verification: commands.yaml is required by computer_control at
# import time; fail the build instead of producing a runtime-crashing bundle.
$backendCommands = Join-Path $frozenBackendDir "_internal\voice_engine\commands.yaml"
if (-not (Test-Path -LiteralPath $backendCommands)) {
    throw "Backend bundle is missing _internal/voice_engine/commands.yaml"
}

# Sign our own executables before they are packed into the installer.
if ($signing) {
    $ownExecutables = @(Get-ChildItem -LiteralPath $guiDir -Filter *.exe -File) + @(Get-ChildItem -LiteralPath $frozenBackendDir -Filter *.exe -File)
    Invoke-JarvisSign -Config $signing -Paths ($ownExecutables | ForEach-Object { $_.FullName })
}

$isccPath = $null
$isccCommand = Get-Command iscc -ErrorAction SilentlyContinue
if ($isccCommand) {
    $isccPath = $isccCommand.Source
} else {
    $candidate = Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"
    if (Test-Path -LiteralPath $candidate) {
        $isccPath = $candidate
    }
}
if (-not $isccPath) {
    Write-Warning "Inno Setup compiler (iscc.exe) was not found. The frozen folder was built; install Inno Setup and rerun this script to create Jarvis-Assistant-Setup.exe."
    exit 0
}
$versionLine = Select-String -LiteralPath (Join-Path $root "backend\version.py") -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
if (-not $versionLine) { throw "backend/version.py has no APP_VERSION" }
$appVersion = $versionLine.Matches[0].Groups[1].Value
$isccArgs = @("/DMySourceDir=$guiDir", "/DMyAppVersion=$appVersion")
# Offline Lite installer: bundle Ollama and the light model when the payload
# was prepared by packaging\prepare_offline_payload.ps1.
if ((Test-Path -LiteralPath "$PSScriptRoot\payload\OllamaSetup.exe") -and (Test-Path -LiteralPath "$PSScriptRoot\payload\ollama-models\manifests")) {
    $isccArgs += "/DWithOllama"
    Write-Host "Bundling Ollama and the local model into the installer."
} else {
    Write-Warning "packaging\payload is not prepared: the installer will NOT include Ollama and the model."
}
if ($signing) {
    # Inno Setup signs Jarvis-Assistant-Setup.exe and the uninstaller itself.
    $isccArgs += "/DSignInstaller"
    $isccArgs += (Get-JarvisInnoSignToolArg -Config $signing)
}
& $isccPath @isccArgs "$PSScriptRoot\Jarvis-Assistant.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed ($LASTEXITCODE)" }
if ($signing) {
    $setupExe = Join-Path $root "dist\Jarvis-Assistant-Setup.exe"
    $setupSignature = Get-AuthenticodeSignature -LiteralPath $setupExe
    Write-Host "Installer signature: $($setupSignature.Status) / $($setupSignature.SignerCertificate.Subject)"
}
