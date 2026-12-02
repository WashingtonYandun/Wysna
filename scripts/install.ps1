# Copyright 2026 WySofia S.A.S. (Apache-2.0)
# Wysna one-line installer for Windows (PowerShell 5.1+ and 7+).
# Usage:
#   irm https://wysna.wysofia.com/install.ps1 | iex
# Optional overrides (env vars or parameters):
#   WYSNA_VERSION=v1.2.0   WYSNA_DIST=native|seed   WYSNA_INSTALL_DIR=...
#   WYSNA_NO_PATH=1        WYSNA_UNINSTALL=1        WYSNA_QUIET=1

[CmdletBinding()]
param(
    [string]$Version = $(if ($env:WYSNA_VERSION) { $env:WYSNA_VERSION } else { "latest" }),
    [ValidateSet("native", "seed")]
    [string]$Distribution = $(if ($env:WYSNA_DIST) { $env:WYSNA_DIST } else { "native" }),
    [string]$InstallDir = $(if ($env:WYSNA_INSTALL_DIR) { $env:WYSNA_INSTALL_DIR } else { "" }),
    [switch]$NoPath = ($env:WYSNA_NO_PATH -eq "1"),
    [switch]$Uninstall = ($env:WYSNA_UNINSTALL -eq "1"),
    [switch]$Quiet = ($env:WYSNA_QUIET -eq "1")
)

$ErrorActionPreference = "Stop"
# Disable PowerShell's slow UI progress bar rendering (causes 5-10x slowdown in PS 5.1).
$script:SavedProgressPreference = $ProgressPreference
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Repo = if ($env:WYSNA_REPO) { $env:WYSNA_REPO } else { "WashingtonYandun/Wysna" }
$BaseUrlOverride = if ($env:WYSNA_BASE_URL) { $env:WYSNA_BASE_URL.TrimEnd("/") } else { "" }

if (-not $InstallDir) {
    $LocalAppData = [Environment]::GetFolderPath("LocalApplicationData")
    if (-not $LocalAppData) { $LocalAppData = $env:LOCALAPPDATA }
    $InstallDir = Join-Path $LocalAppData "Programs\Wysna"
}

function Write-Step {
    param([string]$Tag, [string]$Message, [string]$Color = "Cyan")
    if ($Quiet) { return }
    try {
        Write-Host -NoNewline "$Tag " -ForegroundColor $Color
        Write-Host $Message
    } catch {
        Write-Host "$Tag $Message"
    }
}

function Normalize-PathEntry {
    param([string]$Entry)
    $trimmed = $Entry.Trim().Trim('"')
    if ($trimmed.Length -gt 3) {
        $trimmed = $trimmed.TrimEnd('\')
    }
    return $trimmed.ToLowerInvariant()
}

function Send-EnvironmentChange {
    try {
        if (-not ("WysnaNativeEnv.Win32" -as [type])) {
            Add-Type -Namespace "WysnaNativeEnv" -Name "Win32" -MemberDefinition @"
[System.Runtime.InteropServices.DllImport("user32.dll", SetLastError = true, CharSet = System.Runtime.InteropServices.CharSet.Auto)]
public static extern System.IntPtr SendMessageTimeout(
    System.IntPtr hWnd, uint Msg, System.UIntPtr wParam, string lParam,
    uint fuFlags, uint uTimeout, out System.UIntPtr lpdwResult);
"@ -ErrorAction Stop | Out-Null
        }
        $WM_SETTINGCHANGE = 0x001A
        $SMTO_ABORTIFHUNG = 0x0002
        $result = [UIntPtr]::Zero
        [void][WysnaNativeEnv.Win32]::SendMessageTimeout(
            [IntPtr]0xffff,
            $WM_SETTINGCHANGE,
            [UIntPtr]::Zero,
            "Environment",
            $SMTO_ABORTIFHUNG,
            2000,
            [ref]$result
        )
    } catch {
        # Ignore broadcast failures on locked-down or headless sessions.
    }
}

function Update-UserPath {
    param(
        [string]$BinDir,
        [switch]$Remove
    )
    $envKey = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey("Environment")
    try {
        $current = $envKey.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        if ($null -eq $current) { $current = "" }
        $targetNorm = Normalize-PathEntry $BinDir
        $parts = New-Object System.Collections.Generic.List[string]
        $found = $false
        foreach ($item in ($current -split ";")) {
            $trimmed = $item.Trim()
            if (-not $trimmed) { continue }
            if ((Normalize-PathEntry $trimmed) -eq $targetNorm) {
                $found = $true
                if (-not $Remove) {
                    $parts.Add($trimmed)
                }
            } else {
                $parts.Add($trimmed)
            }
        }
        if (-not $Remove -and -not $found) {
            $parts.Add($BinDir)
        }
        $updated = ($parts -join ";")
        if ($updated -cne $current) {
            $envKey.SetValue("Path", $updated, [Microsoft.Win32.RegistryValueKind]::ExpandString)
            Send-EnvironmentChange
        }
    } finally {
        $envKey.Dispose()
    }

    $procNorms = ($env:Path -split ";") | Where-Object { $_ -and $_.Trim() } | ForEach-Object { Normalize-PathEntry $_ }
    if ($Remove) {
        $kept = ($env:Path -split ";") | Where-Object { $_ -and (Normalize-PathEntry $_) -ne $targetNorm }
        $env:Path = ($kept -join ";")
    } elseif ($procNorms -notcontains $targetNorm) {
        $env:Path = "$BinDir;$env:Path"
    }
}

function Resolve-LatestTag {
    $latestUrl = "https://github.com/$Repo/releases/latest"
    try {
        $req = [System.Net.HttpWebRequest]::Create($latestUrl)
        $req.Method = "HEAD"
        $req.AllowAutoRedirect = $false
        $req.Timeout = 15000
        $resp = $req.GetResponse()
        $loc = $resp.Headers["Location"]
        $resp.Close()
        if ($loc -match "/releases/tag/([^/?#]+)") {
            return $Matches[1]
        }
    } catch [System.Net.WebException] {
        $resp = $_.Exception.Response
        if ($null -ne $resp) {
            $loc = $resp.Headers["Location"]
            $resp.Close()
            if ($loc -match "/releases/tag/([^/?#]+)") {
                return $Matches[1]
            }
        }
    }
    $apiHeaders = @{ "User-Agent" = "wysna-installer/2.0" }
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" -Headers $apiHeaders -TimeoutSec 15
    if (-not $release.tag_name) {
        throw "Could not resolve latest Wysna release tag from GitHub."
    }
    return [string]$release.tag_name
}

function Invoke-FastDownload {
    param(
        [string]$Uri,
        [string]$OutFile,
        [switch]$ShowProgress
    )
    $curlExe = Join-Path $env:SystemRoot "System32\curl.exe"
    if (Test-Path -LiteralPath $curlExe) {
        $curlArgs = @("--fail", "--location", "--retry", "3", "--retry-delay", "1", "--output", $OutFile)
        $canBar = $ShowProgress -and (-not $Quiet)
        if ($canBar) {
            try {
                $canBar = (-not [Console]::IsOutputRedirected) -and (-not [Console]::IsErrorRedirected)
            } catch {
                $canBar = $false
            }
        }
        if ($canBar) {
            $curlArgs += "--progress-bar"
        } else {
            $curlArgs += @("--silent", "--show-error")
        }
        $curlArgs += $Uri
        & $curlExe @curlArgs
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $OutFile)) {
            return
        }
    }
    Invoke-WebRequest -Uri $Uri -OutFile $OutFile -UseBasicParsing -TimeoutSec 120
}

function Expand-FastArchive {
    param(
        [string]$ArchivePath,
        [string]$DestinationPath
    )
    New-Item -ItemType Directory -Path $DestinationPath -Force | Out-Null
    $tarExe = Join-Path $env:SystemRoot "System32\tar.exe"
    if (Test-Path -LiteralPath $tarExe) {
        & $tarExe -xf $ArchivePath -C $DestinationPath
        if ($LASTEXITCODE -eq 0) {
            return
        }
    }
    try {
        Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction Stop
        [System.IO.Compression.ZipFile]::ExtractToDirectory($ArchivePath, $DestinationPath)
        return
    } catch {
        Expand-Archive -Path $ArchivePath -DestinationPath $DestinationPath -Force
    }
}

function Get-ExpectedChecksum {
    param(
        [string]$SumsPath,
        [string]$AssetName
    )
    foreach ($line in (Get-Content -Path $SumsPath -Encoding UTF8)) {
        if ($line -match "^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$") {
            if ($Matches[2] -eq $AssetName) {
                return $Matches[1].ToLowerInvariant()
            }
        }
    }
    return ""
}

try {
    if ($Uninstall) {
        Write-Step "[Wysna]" "Uninstalling from $InstallDir..." "Yellow"
        Update-UserPath -BinDir (Join-Path $InstallDir "bin") -Remove
        Update-UserPath -BinDir $InstallDir -Remove
        if (Test-Path -LiteralPath $InstallDir) {
            try {
                Remove-Item -LiteralPath $InstallDir -Recurse -Force
            } catch {
                throw "Failed to remove $InstallDir (close active terminals or editors using wysna.exe and retry): $($_.Exception.Message)"
            }
        }
        Write-Step "[OK]" "Uninstalled cleanly." "Green"
    } else {
        $arch = $null
        try {
            $arch = [string][System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
        } catch {
            $arch = $env:PROCESSOR_ARCHITECTURE
        }
        if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
        if ($arch -ne "X64" -and $env:PROCESSOR_ARCHITECTURE -ne "AMD64") {
            throw "Unsupported Windows architecture ($arch). Wysna currently provides x86_64 builds."
        }

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $tag = if ($Version -eq "latest") { Resolve-LatestTag } elseif ($Version.StartsWith("v")) { $Version } else { "v$Version" }
    $verNum = $tag.TrimStart("v")

    if ($Distribution -eq "native") {
        $assetName = "wysna-$verNum-native-x86_64-windows.zip"
        $rootSubdir = "wysna-native"
        $binSubdir = "bin"
    } else {
        $assetName = "wysna-windows-x64-portable.zip"
        $rootSubdir = ""
        $binSubdir = ""
    }

    $downloadBase = if ($BaseUrlOverride) { $BaseUrlOverride } else { "https://github.com/$Repo/releases/download/$tag" }
    $assetUrl = "$downloadBase/$assetName"
    $sumsUrl = "$downloadBase/SHA256SUMS"

    $InstallDir = [System.IO.Path]::GetFullPath($InstallDir)
    $parentDir = Split-Path -Parent $InstallDir
    if ($parentDir) {
        New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
    }
    # Stage on the exact same volume as $InstallDir so the final activation move is instant and atomic.
    $stageBase = if ($parentDir) { $parentDir } else { [System.IO.Path]::GetTempPath() }
    $tmpDir = Join-Path $stageBase (".wysna-install-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null
    $backupDir = ""

    try {
        $archivePath = Join-Path $tmpDir $assetName
        $sumsPath = Join-Path $tmpDir "SHA256SUMS"
        $extractPath = Join-Path $tmpDir "extract"

        Write-Step "[1/4]" "Downloading Wysna $tag ($Distribution, windows-x64)..."
        Invoke-FastDownload -Uri $sumsUrl -OutFile $sumsPath
        Invoke-FastDownload -Uri $assetUrl -OutFile $archivePath -ShowProgress

        Write-Step "[2/4]" "Verifying SHA-256 checksum..."
        $expectedHash = Get-ExpectedChecksum -SumsPath $sumsPath -AssetName $assetName
        if (-not $expectedHash) {
            throw "Checksum entry for '$assetName' not found in SHA256SUMS."
        }
        $actualHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $expectedHash) {
            throw "SHA-256 verification failed for $assetName (expected $expectedHash, got $actualHash)."
        }

        Write-Step "[3/4]" "Extracting SDK archive..."
        Expand-FastArchive -ArchivePath $archivePath -DestinationPath $extractPath
        $payloadDir = if ($rootSubdir -and (Test-Path -LiteralPath (Join-Path $extractPath $rootSubdir))) {
            Join-Path $extractPath $rootSubdir
        } else {
            $extractPath
        }

        $stagedBinDir = if ($binSubdir) { Join-Path $payloadDir $binSubdir } else { $payloadDir }
        $stagedExe = Join-Path $stagedBinDir "wysna.exe"
        if (-not (Test-Path -LiteralPath $stagedExe)) {
            throw "Archive incomplete: $stagedExe not found."
        }

        Write-Step "[4/4]" "Activating installation in $InstallDir..."
        if (Test-Path -LiteralPath $InstallDir) {
            $backupDir = Join-Path $stageBase (".wysna-backup-" + [Guid]::NewGuid().ToString("N"))
            try {
                Move-Item -LiteralPath $InstallDir -Destination $backupDir
            } catch {
                throw "Cannot replace existing installation at $InstallDir (close active terminals or IDE sessions using wysna.exe and retry): $($_.Exception.Message)"
            }
        }
        try {
            Move-Item -LiteralPath $payloadDir -Destination $InstallDir
        } catch {
            if ($backupDir -and (Test-Path -LiteralPath $backupDir) -and (-not (Test-Path -LiteralPath $InstallDir))) {
                Move-Item -LiteralPath $backupDir -Destination $InstallDir -ErrorAction SilentlyContinue
            }
            throw
        }

        if ($backupDir -and (Test-Path -LiteralPath $backupDir)) {
            Remove-Item -LiteralPath $backupDir -Recurse -Force -ErrorAction SilentlyContinue
        }

        $binDir = if ($binSubdir) { Join-Path $InstallDir $binSubdir } else { $InstallDir }
        $exePath = Join-Path $binDir "wysna.exe"
        if (-not (Test-Path -LiteralPath $exePath)) {
            throw "Installation incomplete: $exePath not found."
        }

        if (-not $NoPath) {
            Update-UserPath -BinDir $binDir
        }

        $verOut = & $exePath --version 2>&1
        $sw.Stop()
        if (-not $Quiet) {
            Write-Host ""
            Write-Step "[OK]" ("Installed $verOut in {0:F1}s" -f $sw.Elapsed.TotalSeconds) "Green"
            Write-Host "     Location : $InstallDir"
            Write-Host "     Binary   : $exePath"
            if (-not $NoPath) {
                Write-Host "     PATH     : Updated user PATH (ready in new terminals)."
            }
            Write-Host ""
            Write-Host "Next steps:"
            Write-Host "  wysna --version"
            Write-Host "  wysna project new hello && cd hello && wysna project run"
        }
        } finally {
            if (Test-Path -LiteralPath $tmpDir) {
                Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
} finally {
    $ProgressPreference = $script:SavedProgressPreference
}
