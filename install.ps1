#Requires -Version 5.1
[CmdletBinding()]
param([string]$Target, [switch]$NoLaunch, [switch]$InstallDependencies)
$ErrorActionPreference='Stop'
# A clone contains no binary. Use the network bootstrap in that case.
$opts=@{NoLaunch=$NoLaunch;InstallDependencies=$InstallDependencies}
if ($Target) { $opts.Target=$Target }
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'SkillHub\SkillHub.exe')) {
    $opts.FromFolder=$true
}
& (Join-Path $PSScriptRoot 'setup.ps1') @opts
