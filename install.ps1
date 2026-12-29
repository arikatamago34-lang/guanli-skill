[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {throw 'Skill Hub requires Windows.'}

function Find-SkillHubPython {
    $candidates = @()
    if ($env:SKILLHUB_PYTHON) {
        $candidates += $env:SKILLHUB_PYTHON.Trim('"')
    } else {
        $candidates += @(Get-Command python.exe -All -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
        $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($launcher -and $launcher.Source -notlike '*\WindowsApps\*') {
            $candidates += @(& $launcher.Source -3 -I -B -c 'import sys; print(sys.executable)' 2>$null)
        }
        foreach ($folder in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'),$env:ProgramFiles)) {
            $candidates += @(Get-ChildItem -LiteralPath $folder -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })
        }
        $candidates += Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    }
    foreach ($file in $candidates) {
        if ($file -notmatch '^[a-zA-Z]:[\\/]' -or $file -like '*\WindowsApps\*' -or -not (Test-Path -LiteralPath $file -PathType Leaf)) {continue}
        $full=[IO.Path]::GetFullPath($file)
        if ($full.StartsWith($PSScriptRoot+'\',[StringComparison]::OrdinalIgnoreCase)) {continue}
        & $full -I -B -c 'import sys, sqlite3; sys.exit(0 if sys.version_info >= (3,12) else 1)' 2>$null
        if ($LASTEXITCODE -eq 0) {return $full}
    }
    throw 'Install 64-bit Python 3.12+ with SQLite, or set SKILLHUB_PYTHON to a trusted absolute path to python.exe.'
}
$python=Find-SkillHubPython
$package=Join-Path $PSScriptRoot 'guanli-skill'
foreach ($file in @('SkillHub\bridge.py','guanli-skill\SKILL.md','guanli-skill\scripts\guanli.py','guanli-skill\references\director.md')) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $file) -PathType Leaf)) {throw "Please extract the entire package. Missing $file"}
}
$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
if ($codexRoot -notmatch '^[a-zA-Z]:[\\/]') {throw 'CODEX_HOME must be an absolute local path.'}
$skills = Join-Path $codexRoot 'skills'
$dest=Join-Path $skills 'guanli-skill'
if ($env:SKILLHUB_HOME) {
    & $python -I -B -c 'from pathlib import Path;import sys;sys.exit(0 if Path(sys.argv[1]).samefile(sys.argv[2]) else 1)' $env:SKILLHUB_HOME (Join-Path $PSScriptRoot 'SkillHub')
    if ($LASTEXITCODE -ne 0) {throw 'SKILLHUB_HOME points to a different install. No changes made.'}
}
if (-not (Test-Path -LiteralPath $skills -PathType Container)) {[void](New-Item -ItemType Directory -Path $skills -Force)}
$existing = Get-ChildItem -Force -LiteralPath $skills | Where-Object Name -eq 'guanli-skill'
if ($existing) {
    if (-not (Test-Path -LiteralPath (Join-Path $dest 'SKILL.md'))) {throw "Conflict at $dest. Existing entry kept."}
    & $python -I -B -c 'from pathlib import Path;import sys;sys.exit(0 if Path(sys.argv[1]).samefile(sys.argv[2]) else 1)' $package $dest
    if ($LASTEXITCODE -ne 0) {throw "A different installation exists at $dest. No changes made."}
    Write-Output 'This installation is already linked.'
} else {
    [void](New-Item -ItemType Junction -Path $dest -Target $package)
}
$entry = Join-Path $dest 'SKILL.md'
if ((Get-FileHash -LiteralPath $entry).Hash -ne (Get-FileHash -LiteralPath (Join-Path $package 'SKILL.md')).Hash) {throw 'Skill entry verification failed.'}
$report = & $python -I -B -X utf8 (Join-Path $dest 'scripts\guanli.py') status
if ($LASTEXITCODE -ne 0) {throw 'Skill Hub status failed. Check Python and the paths above.'}
$info = $report | ConvertFrom-Json
if ($info.version -ne '3.0') {throw 'Unexpected Skill Hub version.'}
Write-Output "Guanli Skill $($info.version) installed and verified. Start a new chat and type: use guanli-skill"
Write-Output "Skill: $entry"
Write-Output "Python: $python"
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'SkillHub\SkillHub.exe'))) {
    Write-Output 'Source package detected. Command-line mode is ready. For the desktop interface, see BUILD.md.'
}
