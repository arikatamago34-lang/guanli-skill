[CmdletBinding()]
param([string]$Package, [switch]$Preview)
$ErrorActionPreference = 'Stop'
$version = '1.0.2535.41'
$expected = 'C9C5518E4D7EFA9079AD87BAFB64F3C8E8EDCA0E95D34DF878034B880A7AF56B'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { throw 'The 64-bit .NET Framework compiler is required.' }
if (-not $Package) {
    $cache = Join-Path $PSScriptRoot 'build'
    [void](New-Item -ItemType Directory -Path $cache -Force)
    $Package = Join-Path $cache "webview2-$version.nupkg"
    if (-not (Test-Path -LiteralPath $Package)) {
        $url = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $Package
    }
}
$Package = (Resolve-Path -LiteralPath $Package).Path
if ((Get-FileHash -LiteralPath $Package -Algorithm SHA256).Hash -ne $expected) {
    throw 'Unexpected WebView2 package hash. Check the package before rebuilding.'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$files = [ordered]@{
    'lib/net462/Microsoft.Web.WebView2.Core.dll' = 'Microsoft.Web.WebView2.Core.dll'
    'lib/net462/Microsoft.Web.WebView2.WinForms.dll' = 'Microsoft.Web.WebView2.WinForms.dll'
    'runtimes/win-x64/native/WebView2Loader.dll' = 'WebView2Loader.dll'
    'LICENSE.txt' = 'WebView2.LICENSE.txt'
    'NOTICE.txt' = 'WebView2.NOTICE.txt'
}
$archive = [IO.Compression.ZipFile]::OpenRead($Package)
try {
    foreach ($name in $files.Keys) {
        $entry = $archive.GetEntry($name)
        if (-not $entry) {throw "Missing component $name"}
        $target = Join-Path $PSScriptRoot $files[$name]
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
    }
} finally { $archive.Dispose() }
Push-Location -LiteralPath $PSScriptRoot
try {
    $binary = if ($Preview) {'SkillHub.Check.exe'} else {'SkillHub.exe'}
    & $csc /nologo /target:winexe /platform:x64 /codepage:65001 /win32icon:hub.ico "/out:$binary" /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.WinForms.dll /reference:System.Web.Extensions.dll Hub.cs Studio.cs OriginalView.cs Upkeep.cs
    if ($LASTEXITCODE -ne 0) {throw 'Compile failed'}
    Write-Output "Built $binary"
} finally { Pop-Location }
