# Puts a "Home Desk" shortcut on the desktop. Uses app\HomeDesk.exe when it was built, otherwise the browser window.
$root = Split-Path -Parent $PSScriptRoot
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Home Desk.lnk'))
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
