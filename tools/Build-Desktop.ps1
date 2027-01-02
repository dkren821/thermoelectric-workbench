param([Parameter(Mandatory=$true)][string]$Sdk)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'Desktop.cs'
$key = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.Substring(0,16).ToLowerInvariant()
$dest = Join-Path $env:LOCALAPPDATA "TEWorkbench\V3\$key"
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) { throw 'Requires Windows x64 and .NET Framework 4.8' }
if (Test-Path -LiteralPath $dest) { throw "Build directory exists. Kept original: $dest" }
# Microsoft.Web.WebView2 1.0.3856.49, .NET Framework and Win-x64. Never ship these binaries.
$expected = @{
    'Microsoft.Web.WebView2.Core.dll' = '8219A3135436C147F8EB02FB831E99596103EEBC18B6D7B794CA93F4C67018A2'
    'Microsoft.Web.WebView2.WinForms.dll' = 'C48F8D729DC531288D2C53A6241EFFE7922ED1B947850B2442008A945C098C48'
    'WebView2Loader.dll' = 'EB5335EDEAA6F2122C044E82AAB2351DC8C9B4E0FE5E578C71922FB61BE285E7'
}
$libraries = foreach ($name in $expected.Keys) {
    $found = Get-ChildItem -LiteralPath $Sdk -Filter $name -File -Recurse |
        Where-Object { (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash -eq $expected[$name] } |
        Select-Object -First 1
    if (!$found) { throw "Missing or unverified $name. Supply the extracted WebView2 SDK directory." }
    $found.FullName
}
$stage = Join-Path $env:LOCALAPPDATA ('TEWorkbench\V3\build-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
foreach ($lib in $libraries) { Copy-Item -LiteralPath $lib -Destination $stage }
& $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:$stage\Desktop.exe" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$stage\Microsoft.Web.WebView2.Core.dll" `
    "/r:$stage\Microsoft.Web.WebView2.WinForms.dll" $source
if ($LASTEXITCODE) { throw 'Desktop compilation failed' }
Rename-Item -LiteralPath $stage -NewName $key
Write-Output "Desktop V3 built: $dest"
