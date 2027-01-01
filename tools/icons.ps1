# Saves the icon that Windows shows for each file as a PNG. ASCII only: PowerShell 5.1 reads this file as ANSI.
param([string]$List)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$code = @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class HomeDeskIcon {
  [StructLayout(LayoutKind.Sequential)] public struct SIZE { public int cx, cy; }
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr bmp); }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr ctx, [In] ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory item);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  public static void Save(string src, string dst, int px) {
    Guid iid = new Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b");
    IShellItemImageFactory f;
    SHCreateItemFromParsingName(src, IntPtr.Zero, ref iid, out f);
    SIZE s; s.cx = px; s.cy = px;
    IntPtr h;
    int hr = f.GetImage(s, 4, out h);
    if (hr != 0) Marshal.ThrowExceptionForHR(hr);
    try {
      using (Bitmap raw = Image.FromHbitmap(h)) {
        Rectangle r = new Rectangle(0, 0, raw.Width, raw.Height);
        bool alpha = false;
        if (Image.GetPixelFormatSize(raw.PixelFormat) == 32) {
          BitmapData d = raw.LockBits(r, ImageLockMode.ReadOnly, raw.PixelFormat);
          try {
            byte[] b = new byte[Math.Abs(d.Stride) * d.Height];
            // A bottom-up bitmap has a negative stride: Scan0 is then the last row in memory, so start from the first one.
            Marshal.Copy(d.Stride < 0 ? new IntPtr(d.Scan0.ToInt64() + (long)d.Stride * (d.Height - 1)) : d.Scan0, b, 0, b.Length);
            for (int i = 3; i < b.Length; i += 4) if (b[i] != 0) { alpha = true; break; }
            if (alpha) using (Bitmap p = new Bitmap(d.Width, d.Height, d.Stride, PixelFormat.Format32bppPArgb, d.Scan0)) p.Save(dst, ImageFormat.Png);
          } finally { raw.UnlockBits(d); }
        }
        if (!alpha) raw.Save(dst, ImageFormat.Png);
      }
    } finally { DeleteObject(h); }
  }
}
'@
Add-Type -TypeDefinition $code -ReferencedAssemblies System.Drawing
function Save-Icon($src, $out) {
  try { [HomeDeskIcon]::Save($src, $out, 96); return $true } catch { $script:why = $_.Exception.Message }
  try {
    $i = [System.Drawing.Icon]::ExtractAssociatedIcon($src)
    $b = $i.ToBitmap(); $b.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $b.Dispose(); $i.Dispose()
    return $true
  } catch { $script:why = $_.Exception.Message; return $false }
}
$rows = Get-Content -LiteralPath $List -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($row in $rows) {
  $try = @($row.src)
  if ($row.src -like '*.lnk') {
    try {
      $l = (New-Object -ComObject WScript.Shell).CreateShortcut($row.src)
      $f = [Environment]::ExpandEnvironmentVariables(($l.IconLocation -replace ',-?\d+$', ''))
      foreach ($x in @($f, $l.TargetPath)) { if ($x -and (Test-Path -LiteralPath $x -PathType Leaf)) { $try += $x } }
    } catch { }
  }
  $ok = $false
  foreach ($x in $try) { if (Save-Icon $x $row.out) { $ok = $true; break } }
  if (-not $ok) { Write-Output ('skip: ' + $row.src + ' ' + $script:why) }
}
exit 0
