# Closes the Home Desk window of this folder, then stops python processes that listen on port 5077 and run server.py.
# Exit code 1: nothing was running.
$n = 0
$exe = Join-Path (Split-Path -Parent $PSScriptRoot) 'app\HomeDesk.exe'
foreach ($p in @(Get-Process -Name HomeDesk -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe })) {
  [void]$p.CloseMainWindow()
  if (-not $p.WaitForExit(4000)) { Stop-Process -Id $p.Id -Force; $killed = $true }
  $n++
}
# A killed window could leave the Windows taskbar hidden, so show it again.
if ($killed) {
  Add-Type -Namespace HD -Name Bar -MemberDefinition '[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowEx(IntPtr p, IntPtr a, string c, string t); [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);'
  foreach ($c in 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd') {
    $h = [IntPtr]::Zero
    while (($h = [HD.Bar]::FindWindowEx([IntPtr]::Zero, $h, $c, [NullString]::Value)) -ne [IntPtr]::Zero) { [void][HD.Bar]::ShowWindow($h, 8) }
  }
}
$ids = Get-NetTCPConnection -LocalPort 5077 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
foreach ($id in $ids) {
  $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
  if ($p -and $p.Name -like 'python*' -and $p.CommandLine -match 'server\.py') { Stop-Process -Id $id -Force; $n++ }
}
if ($n -eq 0) { exit 1 }
exit 0
