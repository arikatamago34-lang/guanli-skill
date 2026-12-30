#Requires -Version 5.1
<#
.SYNOPSIS
    Set up guanli-skill and Skill Hub from the latest GitHub release.
.DESCRIPTION
    Save setup.ps1 and maintenance.py from the same commit in a clean directory.
    -CheckOnly is read-only. -InstallDependencies permits installation of
    missing prerequisites using signed installers from Python and Microsoft.
    -Package selects a local release ZIP with its adjacent .zip.sha256 file.
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$FromFolder,
    [switch]$InstallDependencies,
    [string]$Target,
    [string]$Package,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or
    -not [Environment]::Is64BitProcess -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'Use a 64-bit PowerShell on Windows x64.'
}

function Find-SkillHubPython {
    # Match the desktop app's discovery order. Skip Store aliases and relative paths.
    $candidates = @()
    if ($env:SKILLHUB_PYTHON) {
        $candidates += $env:SKILLHUB_PYTHON.Trim().Trim('"')
    } else {
        foreach ($base in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'), $env:ProgramFiles)) {
            $candidates += @(Get-ChildItem -LiteralPath $base -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })
        }
        foreach ($part in $env:PATH.Split(';')) {
            $dir = $part.Trim().Trim('"')
            if ($dir -match '^[a-z]:[\\/]') { $candidates += [IO.Path]::Combine($dir, 'python.exe') }
        }
        $candidates += Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    }
    foreach ($file in ($candidates | Select-Object -Unique)) {
        if ($file -notmatch '^[a-z]:[\\/]' -or $file -like '*\WindowsApps\*' -or
            -not [IO.File]::Exists($file)) { continue }
        $path = [IO.Path]::GetFullPath($file)
        if ($path.StartsWith($PSScriptRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or
            [IO.Path]::GetDirectoryName($path) -eq $PWD.Path) { continue }
        try {
            & $path -I -B -c 'import sys, sqlite3, _winapi; sys.exit(0 if sys.version_info >= (3,12) and sys.maxsize > 2**32 else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) { return $path }
        } catch { continue }
    }
}

function Get-SkillHubWebViewVersion {
    # The WebView2 Evergreen client has its own ID, separate from Edge.
    $accessDenied = $false
    $id = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    foreach ($hive in @('HKCU:\Software','HKLM:\SOFTWARE\WOW6432Node','HKLM:\SOFTWARE')) {
        $key = "$hive\Microsoft\EdgeUpdate\Clients\$id"
        try { $pv = Get-ItemPropertyValue -LiteralPath $key -Name pv -ErrorAction Stop }
        catch [System.Management.Automation.ItemNotFoundException] { continue }
        catch [System.Management.Automation.PSArgumentException] { continue }
        catch [System.Security.SecurityException] { $accessDenied = $true; continue }
        catch [System.UnauthorizedAccessException] { $accessDenied = $true; continue }
        $version = $null
        if ([version]::TryParse([string]$pv, [ref]$version) -and $version -gt [version]'0.0.0.0') {
            return $version.ToString()
        }
    }
    if ($accessDenied) { throw 'WebView2 registry check was blocked. Retry in an ordinary user terminal.' }
}

function Install-SkillHubPrerequisite {
    param([ValidateSet('Python','WebView2')][string]$Product)
    if (-not $InstallDependencies -or $CheckOnly) { throw 'Dependency installation was not requested.' }
    if ($Product -eq 'Python') {
        $name = 'python-3.14.11-amd64.exe'
        $url = "https://www.python.org/ftp/python/3.14.11/$name"
        $publisher = 'Python Software Foundation'
        $expected = '6151191BC5710E215E92EDD214056313415330105E563C8028B78054539DABAE'
        $options = '/quiet InstallAllUsers=0 Include_launcher=0 Include_test=0 PrependPath=0 AssociateFiles=0'
    } else {
        # The Evergreen bootstrapper installs per machine when elevated.
        $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
        if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
            throw 'Run setup from a non-administrator terminal for a per-user WebView2 installation.'
        }
        $name = 'MicrosoftEdgeWebview2Setup.exe'
        $url = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703'
        $publisher = 'Microsoft Corporation'
        $expected = $null
        $options = '/silent /install'
    }

    $temp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $folder = Join-Path $temp ('SkillHub-' + [guid]::NewGuid().ToString('N'))
    $file = Join-Path $folder $name
    $null = New-Item -ItemType Directory -Path $folder
    try {
        Write-Host "Fetching the official $Product installer..."
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing -TimeoutSec 180
        if ($expected -and (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $expected) {
            throw 'The Python installer checksum differs from the tested release.'
        }
        $sig = Get-AuthenticodeSignature -LiteralPath $file
        if ($sig.Status -ne 'Valid' -or
            $sig.SignerCertificate.GetNameInfo([Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false) -ne $publisher) {
            throw "Could not verify the $publisher signature. Installation stopped."
        }
        if ($Product -eq 'WebView2' -and (Get-Item -LiteralPath $file).VersionInfo.OriginalFilename -ne 'MicrosoftEdgeUpdateSetup.exe') {
            throw 'Unexpected WebView2 bootstrapper. Check the Microsoft download page.'
        }
        $proc = Start-Process -FilePath $file -WorkingDirectory $folder -ArgumentList $options -WindowStyle Hidden -PassThru -Wait
        if ($proc.ExitCode -ne 0) { throw "$Product installer exited with code $($proc.ExitCode)." }
    } finally {
        # Only remove our own installer. Never recursively remove temp contents.
        try {
            if ((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw 'Unexpected link in temporary directory.'
            }
            if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file }
            [IO.Directory]::Delete($folder, $false)
        } catch { Write-Warning "Inspect the temporary directory at $folder. $($_.Exception.Message)" }
    }
}

if (-not $CheckOnly) {
    $helper = Join-Path $PSScriptRoot 'maintenance.py'
    if (-not (Test-Path -LiteralPath $helper -PathType Leaf)) {
        throw 'Save maintenance.py from the same commit next to setup.ps1 and try again.'
    }
    if ($Target -and $Target -notmatch '^[a-z]:[\\/]') { throw '-Target must be an absolute local path.' }
    if ($Package) {
        $Package = (Get-Item -LiteralPath $Package -ErrorAction Stop).FullName
        if (-not [IO.File]::Exists($Package + '.sha256')) { throw 'Missing local .zip.sha256 file.' }
    }
}

$python = Find-SkillHubPython
$runtime = Get-SkillHubWebViewVersion
if (-not $python -and $env:SKILLHUB_PYTHON) {
    throw 'SKILLHUB_PYTHON must point to a trusted 64-bit Python 3.12+ with SQLite. Check this override first.'
}
if ($InstallDependencies -and -not $CheckOnly) {
    if (-not $python) {
        Install-SkillHubPrerequisite Python
        $python = Find-SkillHubPython
        if (-not $python) { throw 'Python was installed but did not pass the SQLite and version checks.' }
    }
    if (-not $runtime) {
        Install-SkillHubPrerequisite WebView2
        $runtime = Get-SkillHubWebViewVersion
    }
}
if (-not $python -or -not $runtime) {
    $missing = @()
    if (-not $python) { $missing += 'Python 3.12+ x64 with SQLite' }
    if (-not $runtime) { $missing += 'Microsoft Edge WebView2 Runtime' }
    throw "Missing: $($missing -join ', '). Install them or rerun setup.ps1 -InstallDependencies."
}
Write-Host "Python: $python"
Write-Host "WebView2 Runtime: $runtime"
if ($CheckOnly) { return }

# The same downloader and validation logic are used by the desktop updater.
$arguments = @('-I', '-B', '-X', 'utf8', $helper, 'setup')
if ($FromFolder) {
    if ($Package) { throw 'Choose either the local folder or a ZIP.' }
    $arguments = @('-I', '-B', '-X', 'utf8', (Join-Path $PSScriptRoot 'install.py'), 'install')
}
if ($Package) { $arguments += @('--package', $Package) }
if ($Target) { $arguments += @('--target', $Target) }
if ($NoLaunch) { $arguments += '--no-launch' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw "Skill Hub setup failed (exit code $LASTEXITCODE)." }
