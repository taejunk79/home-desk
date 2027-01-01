# Builds app\HomeDesk.exe with the C# compiler that ships with Windows. Exit code 0: built, 1: failed.
$root = Split-Path -Parent $PSScriptRoot
$app = Join-Path $root 'app'
$exe = Join-Path $app 'HomeDesk.exe'
Get-ChildItem -LiteralPath $app -File | Unblock-File -ErrorAction SilentlyContinue
$csc = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { Write-Output "csc.exe not found: $csc"; exit 1 }
Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath $exe) { Write-Output 'HomeDesk.exe is in use. Close Home Desk and try again.'; exit 1 }
Push-Location -LiteralPath $app
try {
  $out = & $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /win32icon:..\web\homedesk.ico /win32manifest:app.manifest /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.WinForms.dll /out:HomeDesk.exe HomeDesk.cs 2>&1
  $code = $LASTEXITCODE
} finally { Pop-Location }
if ($code -ne 0 -or -not (Test-Path -LiteralPath $exe)) { $out | ForEach-Object { Write-Output "$_" }; exit 1 }
exit 0
