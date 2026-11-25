# Try the real first start of an installed Jarvis (activation screen, sign-in
# via jarvis-assist.pro, key, guided tour) from the source tree, in an
# isolated profile that never touches your real chats, settings or port 8000.
#
#   powershell -ExecutionPolicy Bypass -File packaging\test_activation_isolated.ps1
#   ... -Reset   # start again from a clean, not-activated profile
param([switch]$Reset)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$profileDir = Join-Path $root "workspace\activation-test-profile"
if ($Reset -and (Test-Path -LiteralPath $profileDir)) {
    Remove-Item -LiteralPath $profileDir -Recurse -Force
}
foreach ($sub in @("data", "config")) { New-Item -ItemType Directory -Force (Join-Path $profileDir $sub) | Out-Null }

$env:JARVIS_REQUIRE_ACTIVATION = "1"
$env:JARVIS_DATA_HOME = Join-Path $profileDir "data"
$env:JARVIS_CONFIG_HOME = Join-Path $profileDir "config"
$env:JARVIS_STATE_DB_PATH = Join-Path $profileDir "data\jarvis_state.sqlite3"
$env:JARVIS_UI_SETTINGS_FILE = Join-Path $profileDir "ui_settings.ini"
$env:JARVIS_API_PORT = "8799"
$env:JARVIS_API_BASE_URL = "http://127.0.0.1:8799"

$python = Join-Path $root "backend\jarvis_env\Scripts\python.exe"
Write-Host "Isolated activation test profile: $profileDir (port 8799)"
& $python (Join-Path $root "frontend\launch_jarvis.py")
