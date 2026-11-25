# Code signing for Jarvis builds (publisher: Tandem Marketing).
#
# Dot-sourced by build_windows.ps1.  Nothing is signed unless a certificate is
# configured, so developer builds keep working without one.
#
# Configure ONE of:
#   $env:JARVIS_SIGN_THUMBPRINT = "<SHA1 thumbprint>"   # certificate in CurrentUser\My
#                                                       # (also EV certificates on a USB token)
#   $env:JARVIS_SIGN_PFX = "C:\secure\tandem-marketing.pfx"
#   $env:JARVIS_SIGN_PFX_PASSWORD = "..."               # set in the session, never in a file
# Optional:
#   $env:JARVIS_SIGN_TIMESTAMP = "http://timestamp.digicert.com"   (RFC 3161 server)
#   $env:JARVIS_SIGN_REQUIRED = "1"   # release builds: fail instead of building unsigned
#   $env:JARVIS_SIGN_PUBLISHER = "Tandem Marketing"  # expected name in the certificate
#
# The certificate itself must be bought from a CA (OV or EV code signing) in
# the name of Tandem Marketing; a self-signed certificate signs the files but
# Windows SmartScreen will still show "Unknown publisher".

function Find-JarvisSignTool {
    $command = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $kits = Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"
    if (Test-Path -LiteralPath $kits) {
        $found = Get-ChildItem -LiteralPath $kits -Directory |
            Sort-Object { try { [version]$_.Name } catch { [version]"0.0" } } -Descending |
            ForEach-Object { Join-Path $_.FullName "x64\signtool.exe" } |
            Where-Object { Test-Path -LiteralPath $_ } |
            Select-Object -First 1
        if ($found) { return $found }
    }
    return $null
}

function Get-JarvisSigningConfig {
    $publisher = if ($env:JARVIS_SIGN_PUBLISHER) { $env:JARVIS_SIGN_PUBLISHER } else { "Tandem Marketing" }
    $timestamp = if ($env:JARVIS_SIGN_TIMESTAMP) { $env:JARVIS_SIGN_TIMESTAMP } else { "http://timestamp.digicert.com" }
    $required = $env:JARVIS_SIGN_REQUIRED -eq "1"
    $certArgs = $null
    $subject = ""
    if ($env:JARVIS_SIGN_THUMBPRINT) {
        $thumb = ($env:JARVIS_SIGN_THUMBPRINT -replace "\s", "").ToUpperInvariant()
        $cert = Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Thumbprint -eq $thumb } | Select-Object -First 1
        if (-not $cert) { throw "Signing certificate $thumb was not found in CurrentUser\My." }
        $subject = $cert.Subject
        $certArgs = @("/sha1", $thumb)
    } elseif ($env:JARVIS_SIGN_PFX) {
        if (-not (Test-Path -LiteralPath $env:JARVIS_SIGN_PFX)) { throw "JARVIS_SIGN_PFX not found: $env:JARVIS_SIGN_PFX" }
        $pfx = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2
        $pfx.Import($env:JARVIS_SIGN_PFX, $env:JARVIS_SIGN_PFX_PASSWORD, "DefaultKeySet")
        $subject = $pfx.Subject
        $certArgs = @("/f", $env:JARVIS_SIGN_PFX)
        if ($env:JARVIS_SIGN_PFX_PASSWORD) { $certArgs += @("/p", $env:JARVIS_SIGN_PFX_PASSWORD) }
    }
    if (-not $certArgs) {
        if ($required) { throw "JARVIS_SIGN_REQUIRED=1 but no signing certificate is configured." }
        Write-Warning "Code signing is not configured: the EXE files and the installer will be UNSIGNED (SmartScreen: Unknown publisher)."
        return $null
    }
    if ($subject -notmatch [regex]::Escape($publisher)) {
        $message = "Signing certificate subject '$subject' does not contain '$publisher'."
        if ($required) { throw $message } else { Write-Warning $message }
    }
    $signtool = Find-JarvisSignTool
    if (-not $signtool) { throw "signtool.exe not found. Install the Windows 10/11 SDK (Signing Tools)." }
    Write-Host "Code signing: $subject"
    return [pscustomobject]@{ SignTool = $signtool; CertArgs = $certArgs; Timestamp = $timestamp; Subject = $subject }
}

function Invoke-JarvisSign {
    param([Parameter(Mandatory)]$Config, [Parameter(Mandatory)][string[]]$Paths)
    foreach ($path in $Paths) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Cannot sign missing file $path" }
        $signArgs = @("sign", "/fd", "sha256", "/tr", $Config.Timestamp, "/td", "sha256", "/d", "Jarvis Assistant") + $Config.CertArgs + @($path)
        & $Config.SignTool @signArgs | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "signtool failed for $path ($LASTEXITCODE)" }
        $signature = Get-AuthenticodeSignature -LiteralPath $path
        if ($signature.Status -notin @("Valid", "UnknownError")) {
            # UnknownError = signed with an untrusted (e.g. self-signed test) root
            throw "Signature check failed for ${path}: $($signature.Status)"
        }
        Write-Host "Signed: $path ($($signature.Status))"
    }
}

function Get-JarvisInnoSignToolArg {
    # Inno Setup signs Setup.exe and the uninstaller through a named SignTool.
    # $f = file to sign, $q = quote character (Inno placeholders).
    param([Parameter(Mandatory)]$Config)
    $parts = @('$q' + $Config.SignTool + '$q', "sign", "/fd", "sha256", "/tr", $Config.Timestamp, "/td", "sha256", "/d", '$qJarvis Assistant$q')
    for ($i = 0; $i -lt $Config.CertArgs.Count; $i++) {
        $value = [string]$Config.CertArgs[$i]
        if ($value -match "\s") { $value = '$q' + $value + '$q' }
        $parts += $value
    }
    $parts += '$f'
    return "/Sjarvis=" + ($parts -join " ")
}
