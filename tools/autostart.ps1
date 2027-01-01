# Adds or removes the "Home Desk" shortcut in the Startup folder. ASCII only.
param([string]$mode = 'on')
$root = Split-Path -Parent $PSScriptRoot
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Home Desk.lnk'
if ($mode -eq 'off') {
  if (Test-Path -LiteralPath $lnk) { Remove-Item -LiteralPath $lnk -Force }
  exit 0
}
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$exe = Join-Path $root 'app\HomeDesk.exe'
if (Test-Path -LiteralPath $exe) {
  $s.TargetPath = $exe
  $s.Arguments = ''
} else {
  $s.TargetPath = Join-Path $root '.venv\Scripts\pythonw.exe'
  $s.Arguments = '"' + (Join-Path $root 'server.py') + '" --auto-exit --open-browser'
}
$s.WorkingDirectory = $root
$s.IconLocation = Join-Path $root 'web\homedesk.ico'
$s.Save()
