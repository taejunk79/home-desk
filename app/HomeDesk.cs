// Home Desk 독립 창. 왼쪽(또는 오른쪽) 옆 칸에 Threads와 AI(Gemini·Claude·ChatGPT)를 위아래, 2열, 나란히 가운데 고른 대로, 나머지에 Home Desk를 띄운다.
// 옆 칸은 하나씩 새 창으로 옮겨 다른 모니터에 둘 수 있다.
// YouTube와 Netflix는 Home Desk의 영상 카드 자리에 맞춰 얹는다.
// 설치할 때 이 PC에 들어 있는 .NET Framework 컴파일러로 만들므로 C# 5 문법만 쓴다.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: TargetFramework(".NETFramework,Version=v4.7.2")]
[assembly: AssemblyTitle("Home Desk")]
[assembly: AssemblyProduct("Home Desk")]
[assembly: AssemblyVersion("2.18.0.0")]

static class Native
{
    [DllImport("user32.dll")] static extern bool RedrawWindow(IntPtr h, IntPtr r, IntPtr g, uint f);
    /// <summary>밀린 그리기를 바로 끝낸다. 옮기는 동안 미뤄 두면 윗줄의 글자가 번져 보인다.</summary>
    public static void Paint(Control c) { RedrawWindow(c.Handle, IntPtr.Zero, IntPtr.Zero, 0x180); }
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int value, int size);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, int[] value, int size);

    /// <summary>눈에 보이는 창의 자리. Windows는 창 둘레에 보이지 않는 여백을 두므로 Bounds와 다르다.</summary>
    public static Rectangle Seen(Form f)
    {
        int[] r = new int[4];
        return DwmGetWindowAttribute(f.Handle, 9, r, 16) == 0 && r[2] > r[0] ? Rectangle.FromLTRB(r[0], r[1], r[2], r[3]) : f.Bounds;
    }

    public static float Scale(Control c)
    {
        try { uint d = GetDpiForWindow(c.Handle); return d == 0 ? 1f : d / 96f; }
        catch (Exception) { return 1f; }
    }
    public static void DarkTitle(IntPtr h, bool dark)
    {
        try { int v = dark ? 1 : 0; DwmSetWindowAttribute(h, 20, ref v, 4); } catch (Exception) { }
    }
    public static void Front(IntPtr h)
    {
        if (IsIconic(h)) ShowWindow(h, 9);
        SetForegroundWindow(h);
    }
}

/// <summary>움직임. 빠르게 나와 부드럽게 멎는다. Windows 설정에서 애니메이션 효과를 껐으면 바로 끝낸다.</summary>
public static class Motion
{
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint what, uint n, out bool on, uint flags);
    [DllImport("dwmapi.dll")] static extern int DwmFlush();
    public static void Wait() { DwmFlush(); }   // 방금 바꾼 것이 모니터에 나올 때까지

    public static bool On
    {
        get { bool on; try { return SystemParametersInfo(0x1042, 0, out on, 0) && on; } catch (Exception) { return false; } }
    }

    /// <summary>스프링처럼 천천히 떠나 길게 멎는다. web/app.js의 SPRING과 같은 곡선이라 카드와 옆 칸이 한 몸으로 움직인다.</summary>
    public static double Ease(double t) { t = Math.Max(0, Math.Min(1, t)); const double k = 6.5; return (1 - (1 + k * t) * Math.Exp(-k * t)) / (1 - (1 + k) * Math.Exp(-k)); }

    /// <summary>ms 동안 step에 0에서 1까지를 넘긴다. 돌려준 것을 부르면 그 자리에서 멈춘다(done은 부르지 않는다).</summary>
    public static Action Run(int ms, Action<double> step, Action done)
    {
        Stopwatch w = Stopwatch.StartNew();
        SynchronizationContext ui = SynchronizationContext.Current;
        bool[] live = { true };
        int[] busy = { 0 };
        SendOrPostCallback tick = delegate
        {
            busy[0] = 0;
            if (!live[0]) return;
            double at = w.Elapsed.TotalMilliseconds / ms;
            if (at < 1) { step(Ease(at)); return; }
            live[0] = false;
            step(1);
            if (done != null) done();
        };
        Thread beat = new Thread((ThreadStart)delegate
        {
            while (live[0])
            {
                if (DwmFlush() != 0) Thread.Sleep(8);   // 모니터가 화면을 새로 그리는 때에 맞춰 한 번씩만 옮긴다
                if (live[0] && Interlocked.Exchange(ref busy[0], 1) == 0) ui.Post(tick, null);
            }
        });
        beat.IsBackground = true;
        beat.Start();
        return delegate { live[0] = false; };
    }
}

/// <summary>
/// Windows 작업 표시줄. 다른 프로그램이 앞에 나오면 Windows가 작업 표시줄을 전체 화면 위로 다시 올리므로, 전체 화면인 동안에는 그 모니터의 것을 감춘다.
/// Windows 설정은 바꾸지 않으며, 전체 화면을 끝내거나 프로그램이 꺼지면 다시 보인다(갑자기 꺼지면 서버가 되살린다).
/// </summary>
public static class Taskbar
{
    [StructLayout(LayoutKind.Sequential)] struct Box { public int L, T, R, B; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string title);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Box r);
    static bool used;

    static List<IntPtr> All()
    {
        List<IntPtr> all = new List<IntPtr>();
        foreach (string c in new[] { "Shell_TrayWnd", "Shell_SecondaryTrayWnd" })
            for (IntPtr h = FindWindowEx(IntPtr.Zero, IntPtr.Zero, c, null); h != IntPtr.Zero && all.Count < 16; h = FindWindowEx(IntPtr.Zero, h, c, null)) all.Add(h);
        return all;
    }

    /// <summary>screens: 감출 모니터의 이름들. 비어 있으면 모두 보인다.</summary>
    public static void Hide(params string[] screens)
    {
        if (screens.Length == 0 && !used) return;
        try
        {
            foreach (IntPtr h in All())
            {
                Box b;
                bool hide = screens.Length > 0 && GetWindowRect(h, out b) && Array.IndexOf(screens, Screen.FromRectangle(Rectangle.FromLTRB(b.L, b.T, b.R, b.B)).DeviceName) >= 0;
                if (hide) used = true;
                if (hide == IsWindowVisible(h)) ShowWindow(h, hide ? 0 : 8);
            }
            if (screens.Length == 0) used = false;
        }
        catch (Exception) { }
    }

    /// <summary>지난번에 갑자기 꺼져 감춰진 채 남았을 수도 있으므로 무조건 되살린다.</summary>
    public static void Restore() { used = true; Hide(); }
}

/// <summary>화면에 떠 있는 창 하나.</summary>
public class Win
{
    public IntPtr Id;
    public int Pid;
    public string Exe = "", Title = "";
}

/// <summary>
/// 즐겨찾기에서 켠 프로그램을 앞으로 꺼낸다. 실행은 뒤에서 도는 서버가 하므로, 어떤 프로그램은 Windows가 앞으로 나오는 것을 막아
/// Home Desk 뒤에 열린다. 앞에 있는 이 창이 권한을 넘겨주고, 그래도 뒤에 남으면 직접 꺼낸다.
/// </summary>
public class Raiser
{
    delegate bool Each(IntPtr h, IntPtr p);
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each f, IntPtr p);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint cmd);
    [DllImport("user32.dll")] static extern int GetWindowTextLength(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, out int value, int size);

    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly HashSet<IntPtr> seen = new HashSet<IntPtr>(), done = new HashSet<IntPtr>();
    readonly List<string> names = new List<string>();
    DateTime until;

    public Raiser()
    {
        timer.Interval = 250;
        timer.Tick += delegate { Look(); };
    }

    /// <summary>누른 순간. 지금 떠 있는 창을 기억하고, 새로 켜질 프로그램이 앞으로 나올 수 있게 한다.</summary>
    public void Begin()
    {
        try
        {
            seen.Clear();
            done.Clear();
            names.Clear();
            foreach (Win w in Windows(false)) seen.Add(w.Id);
            AllowSetForegroundWindow(-1);
            until = DateTime.Now.AddSeconds(25);   // 켜지는 데 오래 걸리는 프로그램도 있다
            timer.Start();
        }
        catch (Exception) { timer.Stop(); }
    }

    /// <summary>실행 파일 이름을 안다. 이미 켜져 있던 프로그램의 창도 꺼낼 수 있다.</summary>
    public void Name(IEnumerable<string> exe)
    {
        foreach (string n in exe) if (!string.IsNullOrEmpty(n)) names.Add(n.ToLowerInvariant());
    }

    /// <summary>앞으로 꺼낼 창을 고른다. 새로 뜬 창이 먼저이고, 없으면 같은 프로그램의 떠 있던 창 가운데 맨 앞의 것.</summary>
    public static Win Choose(List<Win> now, HashSet<IntPtr> seen, HashSet<IntPtr> done, List<string> names, int me, bool late)
    {
        Win fresh = null, old = null;
        foreach (Win w in now)
        {
            if (w.Pid == me) continue;
            bool mine = names.Contains(w.Exe);
            if (!seen.Contains(w.Id))
            {
                if (!done.Contains(w.Id) && (fresh == null || mine && !names.Contains(fresh.Exe))) fresh = w;
            }
            else if (mine && old == null) old = w;
        }
        if (fresh != null) return fresh;
        return late && done.Count == 0 ? old : null;   // 새 창이 뜰 틈을 잠깐 준 뒤에만
    }

    void Look()
    {
        try
        {
            if (DateTime.Now > until) { timer.Stop(); return; }
            int pid, me = Process.GetCurrentProcess().Id;
            GetWindowThreadProcessId(GetForegroundWindow(), out pid);
            if (pid != me) return;   // 이미 다른 창이 앞에 있다
            Win w = Choose(Windows(true), seen, done, names, me, DateTime.Now > until.AddSeconds(-23.5));
            if (w == null) return;
            done.Add(w.Id);
            Native.Front(w.Id);
        }
        catch (Exception) { timer.Stop(); }
    }

    /// <summary>작업 표시줄에 나오는 보통 창을 맨 앞의 것부터.</summary>
    public static List<Win> Windows(bool withNames)
    {
        List<Win> all = new List<Win>();
        EnumWindows(delegate(IntPtr h, IntPtr p)
        {
            int cloaked, pid;
            if (h == GetShellWindow() || !IsWindowVisible(h) || GetWindow(h, 4) != IntPtr.Zero || GetWindowTextLength(h) == 0 || (GetWindowLong(h, -20) & 0x80) != 0) return true;
            if (DwmGetWindowAttribute(h, 14, out cloaked, 4) == 0 && cloaked != 0) return true;
            GetWindowThreadProcessId(h, out pid);
            Win w = new Win();
            w.Id = h;
            w.Pid = pid;
            StringBuilder t = new StringBuilder(300);
            GetWindowText(h, t, 300);
            w.Title = t.ToString();
            if (withNames) try { using (Process x = Process.GetProcessById(pid)) w.Exe = x.ProcessName.ToLowerInvariant(); } catch (Exception) { }
            all.Add(w);
            return true;
        }, IntPtr.Zero);
        return all;
    }
}

/// <summary>전체 화면일 때 아래 막대가 하는 일. Windows의 작업 표시줄은 건드리지 않고, 같은 기능을 불러 쓴다.</summary>
public static class Shell
{
    [DllImport("user32.dll")] static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, IntPtr l, uint flags, uint ms, out IntPtr result);
    [DllImport("user32.dll", EntryPoint = "GetClassLongPtrW")] static extern IntPtr GetClassLongPtr(IntPtr h, int i);
    [DllImport("user32.dll")] static extern bool LockWorkStation();
    static readonly Dictionary<IntPtr, string> icons = new Dictionary<IntPtr, string>();

    static readonly Dictionary<string, string> pages = new Dictionary<string, string>
    {
        { "settings", "ms-settings:" }, { "net", "ms-settings:network" }, { "bluetooth", "ms-settings:bluetooth" }, { "sound", "ms-settings:sound" }, { "files", "explorer.exe" },
    };
    static readonly Dictionary<string, byte[]> keys = new Dictionary<string, byte[]>
    {
        { "start", new byte[] { 0x5B } }, { "quick", new byte[] { 0x5B, 0x41 } },   // Win, Win+A
    };

    /// <summary>정해 둔 것만 실행한다. 모르는 이름이면 아무것도 하지 않는다.</summary>
    public static string Plan(string name)
    {
        if (name == null) return "";
        if (pages.ContainsKey(name)) return pages[name];
        if (keys.ContainsKey(name)) return "key";
        return name == "lock" || name == "sleep" || name == "restart" || name == "shutdown" ? "power" : "";
    }

    public static void Do(string name)
    {
        string plan = Plan(name);
        if (plan == "") return;
        if (plan == "key")
        {
            foreach (byte k in keys[name]) keybd_event(k, 0, 0, UIntPtr.Zero);
            for (int i = keys[name].Length - 1; i >= 0; i--) keybd_event(keys[name][i], 0, 2, UIntPtr.Zero);
        }
        else if (plan == "power")
        {
            if (name == "lock") LockWorkStation();
            else if (name == "sleep") Application.SetSuspendState(PowerState.Suspend, false, false);
            else Run(Path.Combine(Environment.SystemDirectory, "shutdown.exe"), name == "restart" ? "/r /t 0" : "/s /t 0");   // 저장하지 않은 문서가 있으면 Windows가 묻는다
        }
        else Run(plan, "");
    }

    static void Run(string file, string args)
    {
        bool page = file.StartsWith("ms-settings:");
        if (file == "explorer.exe") file = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), file);
        ProcessStartInfo p = new ProcessStartInfo(file, args);
        p.UseShellExecute = page;
        p.CreateNoWindow = true;
        Process.Start(p);
    }

    public static void Close(IntPtr h) { PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero); }   // 그 창의 X 단추와 같다

    /// <summary>창의 아이콘을 작은 그림으로. 없으면 빈 글자.</summary>
    static string Picture(IntPtr h)
    {
        string got;
        if (icons.TryGetValue(h, out got)) return got;
        got = "";
        try
        {
            IntPtr i = IntPtr.Zero;
            foreach (int kind in new[] { 1, 2, 0 }) if (i == IntPtr.Zero) SendMessageTimeout(h, 0x7F, new IntPtr(kind), IntPtr.Zero, 2, 100, out i);
            if (i == IntPtr.Zero) i = GetClassLongPtr(h, -14);
            if (i == IntPtr.Zero) i = GetClassLongPtr(h, -34);
            if (i != IntPtr.Zero)
                using (Icon c = Icon.FromHandle(i))
                using (Bitmap b = c.ToBitmap())
                using (Bitmap s = new Bitmap(b, new Size(32, 32)))
                using (MemoryStream m = new MemoryStream())
                {
                    s.Save(m, System.Drawing.Imaging.ImageFormat.Png);
                    got = "data:image/png;base64," + Convert.ToBase64String(m.ToArray());
                }
        }
        catch (Exception) { }
        icons[h] = got;
        return got;
    }

    /// <summary>켜진 창 목록. Home Desk 본창(main)은 뺀다.</summary>
    public static string List(IntPtr main)
    {
        List<object> all = new List<object>();
        HashSet<IntPtr> alive = new HashSet<IntPtr>();
        foreach (Win w in Raiser.Windows(true))
        {
            if (w.Id == main) continue;
            alive.Add(w.Id);
            Dictionary<string, object> d = new Dictionary<string, object>();
            d["id"] = w.Id.ToInt64().ToString();
            d["title"] = w.Title;
            d["exe"] = w.Exe;
            d["icon"] = Picture(w.Id);
            all.Add(d);
        }
        foreach (IntPtr h in new List<IntPtr>(icons.Keys)) if (!alive.Contains(h)) icons.Remove(h);
        return new JavaScriptSerializer { MaxJsonLength = int.MaxValue }.Serialize(all);
    }
}

/// <summary>창 하나의 전체 화면과 자리. 모니터가 여러 대면 지금 놓인 모니터를 쓴다.</summary>
public class Spot
{
    readonly Form f;
    FormWindowState before;
    Rectangle old;
    public bool Full;
    public Spot(Form form) { f = form; }

    public static Rectangle Part(Screen s, int left, int width)
    {
        Rectangle w = s.WorkingArea;
        return new Rectangle(w.X + w.Width * left / 100, w.Y, w.Width * width / 100, w.Height);
    }

    /// <summary>최대화를 풀었을 때의 자리. 그 자리가 지금 모니터 밖이면 지금 모니터 안으로 잡는다.</summary>
    Rectangle Normal()
    {
        if (f.WindowState == FormWindowState.Normal) return f.Bounds;
        Rectangle r = f.RestoreBounds;
        if (f.WindowState == FormWindowState.Minimized) return r;
        Screen s = Screen.FromControl(f);
        if (Screen.FromRectangle(r).DeviceName == s.DeviceName) return r;
        Rectangle w = s.WorkingArea;
        return new Rectangle(w.X + w.Width / 10, w.Y + w.Height / 10, w.Width * 8 / 10, w.Height * 8 / 10);
    }

    public void Set(bool on)
    {
        if (Full == on) return;
        if (on)
        {
            Rectangle all = Screen.FromControl(f).Bounds;
            old = Normal();
            before = f.WindowState;
            Full = true;
            f.WindowState = FormWindowState.Normal;
            f.FormBorderStyle = FormBorderStyle.None;
            f.Bounds = all;
        }
        else
        {
            Full = false;
            f.FormBorderStyle = FormBorderStyle.Sizable;
            f.Bounds = old;
            f.WindowState = before;
        }
    }

    public string Save()
    {
        Rectangle r = Full ? old : Normal();
        bool max = Full ? before == FormWindowState.Maximized : f.WindowState == FormWindowState.Maximized;
        return r.X + "," + r.Y + "," + r.Width + "," + r.Height + "," + (max ? 1 : 0);
    }

    /// <summary>적어 둔 자리로 놓는다. 그 모니터가 지금 없으면 거짓.</summary>
    public static bool Load(Form f, string line)
    {
        int[] a = new int[5];
        string[] t = (line ?? "").Split(',');
        if (t.Length != 5) return false;
        for (int i = 0; i < 5; i++) if (!int.TryParse(t[i], out a[i])) return false;
        Rectangle r = new Rectangle(a[0], a[1], a[2], a[3]);
        foreach (Screen s in Screen.AllScreens)
        {
            Rectangle i = Rectangle.Intersect(s.WorkingArea, r);
            if (i.Width < 200 || i.Height < 150) continue;
            f.StartPosition = FormStartPosition.Manual;
            f.Bounds = r;
            f.WindowState = a[4] == 1 ? FormWindowState.Maximized : FormWindowState.Normal;
            return true;
        }
        return false;
    }
}

/// <summary>옆 칸에 띄우는 사이트 하나. 모델을 늘리려면 DeskForm.Sites에 한 줄을 더하고 web/app.js의 PANES에도 같은 이름으로 더한다.</summary>
public class Site
{
    public string Id, Home;
    public readonly string Name;
    readonly string[] hosts;
    public bool Open;
    public int Share;          // 아래에 다른 것이 있을 때 차지할 높이(%)
    public WebView2 View;      // 처음 켤 때 만든다
    public string Next;
    public DateTime Left = DateTime.MaxValue;   // 닫은 때
    public bool Away;          // 새 창에 띄우는지
    public bool Left2;         // 본창의 왼쪽에 두는지
    public Button Move;        // 새 창으로 옮기거나 되돌리는 단추
    public readonly Panel Box = new Panel();
    public readonly TableLayoutPanel Bar = new TableLayoutPanel();

    public Site(string id, string name, string home, int share, params string[] hosts)
    {
        Id = id; Name = name; Home = home; Share = share; this.hosts = hosts;
    }

    /// <summary>옆 칸 안에서 열어도 되는 주소인지. "*.": 아래 주소까지 모두.</summary>
    public virtual bool Owns(string uri)
    {
        Uri u;
        if (!Uri.TryCreate(uri, UriKind.Absolute, out u) || u.Scheme != "https") return false;
        string h = u.Host.ToLowerInvariant();
        if (h.StartsWith("l.")) return false;   // 글에 걸린 바깥 링크
        foreach (string d in hosts)
            if (d.StartsWith("*.") ? h == d.Substring(2) || h.EndsWith(d.Substring(1)) : h == d) return true;
        return false;
    }
}

/// <summary>아무 사이트나 이 PC의 HTML·PDF·SVG 파일 하나를 띄우는 판. 색인으로 여는 사이트(s…)와 웹 카드(card)가 쓰고, 단독 창으로 떼어 낼 수 있다.</summary>
public class Web : Site
{
    public Rectangle Area;
    public bool Show;
    public ViewForm Out;       // 단독 창에 있으면 그 창
    public readonly Label Where = new Label();

    public Web(string id, string home) : base(id, "", home, 50) { Open = true; Bar.Visible = false; Box.Visible = false; }

    /// <summary>열어도 되는 주소인지. 파일은 화면에 그릴 수 있는 것만.</summary>
    public static bool Good(string uri)
    {
        Uri u;
        if (!Uri.TryCreate(uri, UriKind.Absolute, out u)) return false;
        if (u.Scheme == "http" || u.Scheme == "https") return true;
        return u.IsFile && Array.IndexOf(new[] { ".html", ".htm", ".pdf", ".svg" }, Path.GetExtension(u.LocalPath).ToLowerInvariant()) >= 0 && File.Exists(u.LocalPath);
    }
    public override bool Owns(string uri) { return Good(uri); }

    /// <summary>지금 보고 있는 곳. 사이트는 이름을 속일 수 있으므로 주소의 앞부분을 함께 보여 준다.</summary>
    public string Place()
    {
        Uri u;
        if (!Uri.TryCreate(View != null && View.CoreWebView2 != null ? View.CoreWebView2.Source : Home, UriKind.Absolute, out u)) return "";
        return u.IsFile ? Path.GetFileName(u.LocalPath) : u.Host;
    }
}

/// <summary>보기 창을 떼어 낸 단독 창. 마지막에 둔 자리를 기억한다.</summary>
public class ViewForm : Form
{
    public readonly Web Web;
    public readonly Spot Spot;
    public bool Own, Kept;     // 영상 때문에 전체 화면으로 바꿨는지, 화면을 본창으로 돌려보내는 중인지

    public ViewForm(Form main, Web web, string place, int nth)
    {
        Web = web;
        Spot = new Spot(this);
        AutoScaleMode = AutoScaleMode.None;
        MinimumSize = new Size(420, 320);
        Icon = main.Icon;
        if (!Spot.Load(this, place))
        {
            Rectangle w = Screen.FromControl(main).WorkingArea;
            StartPosition = FormStartPosition.Manual;
            Bounds = new Rectangle(w.X + w.Width * 15 / 100, w.Y + w.Height * 8 / 100, w.Width * 7 / 10, w.Height * 84 / 100);
        }
        if (nth > 0 && WindowState == FormWindowState.Normal) Location = new Point(Left + 32 * nth, Top + 32 * nth);   // 여러 개면 조금씩 비켜 놓는다
    }
}

/// <summary>옆 칸을 늘어놓는 판. 본창의 옆자리와 새 창이 하나씩 가진다. 길이는 모두 화면 배율을 뺀 값에 k를 곱해 쓴다.</summary>
public class Deck : Panel
{
    public const int Low = 240, Slim = 400, Pair = Slim * 2 + 6;   // 한 칸의 가장 낮은 높이, 좌우로 둘 때 한 칸의 가장 좁은 폭, 좌우 둘에 드는 폭
    public static readonly string[] Modes = { "stack", "grid", "row" };   // 위아래, 2열(넷이면 밭 전 자), 나란히 한 줄
    public readonly List<Site> On = new List<Site>();
    public List<Site> Together;   // "넓게"를 누르기 전에 켜져 있던 것
    public int Mode;              // Modes의 차례
    public int Col = 50, Row = 50;
    public Site Only;             // 영상을 전체 화면으로 보는 칸
    public Action Moved = delegate { };
    readonly Panel[] grips = new Panel[3];
    int drag = -1;

    public Deck()
    {
        for (int i = 0; i < grips.Length; i++)
        {
            int n = i;
            Panel g = grips[i] = new Panel();
            g.Visible = false;
            g.MouseDown += delegate(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) { Settle(); drag = n; } };
            g.MouseMove += delegate { if (drag == n) Pull(n, PointToClient(Control.MousePosition)); };
            g.MouseUp += delegate { if (drag == n) { drag = -1; Moved(); } };
            Controls.Add(g);
        }
    }

    public void Hold(bool on) { foreach (Panel g in grips) g.Enabled = !on; }

    /// <summary>좌우로 c개를 두는 데 드는 폭.</summary>
    public static int Need(int c) { return Slim * c + 6 * (c - 1); }

    /// <summary>한 줄에 놓을 수. 고른 배치에 폭이 모자라면 나란히 → 2열 → 위아래로 줄인다.</summary>
    public static int Cols(int n, int mode, int width, float k)
    {
        if (n < 2 || mode == 0 || width < (int)(Pair * k)) return 1;
        return mode == 2 && width >= (int)(Need(n) * k) ? n : 2;
    }

    /// <summary>칸 n개의 자리. share는 위아래로 놓을 때 마지막 것을 뺀 나머지의 높이(%).</summary>
    public static Rectangle[] Cells(int n, int cols, Size s, int gap, int col, int row, int[] share)
    {
        Rectangle[] r = new Rectangle[n];
        if (cols > 2)   // 나란히 셋이나 넷은 폭이 모두 같다
        {
            for (int i = 0; i < n; i++)
            {
                int a = (s.Width + gap) * i / n, b = (s.Width + gap) * (i + 1) / n - gap;
                r[i] = new Rectangle(a, 0, Math.Max(0, b - a), s.Height);
            }
            return r;
        }
        if (cols == 2)
        {
            int left = (s.Width - gap) * col / 100, top = n > 2 ? (s.Height - gap) * row / 100 : s.Height;
            for (int i = 0; i < n; i++)
            {
                int y = i < 2 ? 0 : top + gap, h = Math.Max(0, i < 2 ? top : s.Height - y);
                if (i == n - 1 && n % 2 == 1) r[i] = new Rectangle(0, y, s.Width, h);   // 셋이면 마지막 것이 아래를 모두 쓴다
                else r[i] = i % 2 == 0 ? new Rectangle(0, y, left, h) : new Rectangle(left + gap, y, Math.Max(0, s.Width - left - gap), h);
            }
            return r;
        }
        int sum = 0, room = n > 0 ? 100 * (n - 1) / n : 0, at = 0;
        for (int i = 0; i < n - 1; i++) sum += share[i];
        for (int i = 0; i < n; i++)
        {
            // 여럿을 켜서 맨 아래 칸이 너무 얇아지면 비율대로 줄인다
            int h = i == n - 1 ? s.Height - at : sum <= 90 ? s.Height * share[i] / 100 : s.Height * share[i] / sum * room / 100;
            r[i] = new Rectangle(0, at, s.Width, Math.Max(0, h));
            at += h + gap;
        }
        return r;
    }

    /// <summary>
    /// 사용자가 고른 배치가 들어갈 수 없으면 까닭을, 들어가면 null을 돌려준다.
    /// n, was: 켜려는 칸과 지금 칸의 수. mode, modeWas: 고른 배치와 지금 배치. width, height: 지금 쓸 수 있는 크기. most: 창을 가장 키웠을 때의 폭.
    /// </summary>
    public static string Refuse(int n, int was, int mode, int modeWas, int width, int height, int most, bool away)
    {
        string where = away ? "새 창" : "옆 칸";
        int want = mode == 2 ? Math.Max(2, n) : 2;
        if (width < Need(want) && mode > 0 && (mode != modeWas || mode == 2 && n > was))
        {
            if (most >= Need(want)) return "지금은 창이 좁아 " + where + "에 좌우로 " + want + "개를 둘 수 없습니다.\n\n창을 키운 뒤 다시 골라 주세요.";
            int fits = Math.Max(1, (most + 6) / (Slim + 6));
            return "이 모니터는 폭이 좁아 " + where + "에 좌우로 " + want + "개를 둘 수 없습니다. 한 줄에 " + (fits == 1 ? "하나만" : fits + "개까지") + " 놓을 수 있습니다.\n\n"
                + (fits == 1 ? "위아래 배치를 쓰거나, " : "2열이나 위아래 배치를 쓰거나, ") + (away ? "새 창을 더 넓은 모니터로 옮겨 주세요." : "칸을 새 창으로 옮겨 주세요.");
        }
        int cols = Cols(n, mode, width, 1f), rows = (n + cols - 1) / cols, fit = Math.Max(1, height / Low);
        if (n <= was || rows <= fit) return null;
        return "지금 창 높이에서는 " + where + "에 " + fit * cols + "개까지 놓을 수 있습니다.\n\n"
            + (cols == 1 && width >= Pair ? "2열로 바꾸거나, " : "창을 키우거나, ") + (away ? "다른 칸을 닫아 주세요." : "칸을 새 창으로 옮겨 주세요.");
    }

    readonly HashSet<Site> coming = new HashSet<Site>();   // 미끄러져 들어오는 칸
    int push;
    Action stop = delegate { };

    /// <summary>enter: 새로 켠 칸을 오른쪽에서 밀어 넣을지.</summary>
    public void Set(List<Site> want, int mode, bool enter)
    {
        stop();
        coming.Clear();
        push = 0;
        if (enter && On.Count > 0) foreach (Site x in want) if (!On.Contains(x)) coming.Add(x);
        if (coming.Count > 0)
        {
            int all = push = Width;
            stop = Motion.Run(460, delegate(double a)
            {
                int was = push;
                push = (int)(all * (1 - a));
                foreach (Site x in coming) if (x.Box.Parent == this) x.Box.Left += push - was;
            }, delegate { coming.Clear(); push = 0; });
        }
        foreach (Site x in On) if (!want.Contains(x) && x.Box.Parent == this) x.Box.Visible = false;
        On.Clear();
        On.AddRange(want);
        Mode = mode;
        foreach (Site x in On) if (x.Box.Parent != this) Controls.Add(x.Box);
        Arrange();
    }

    public void Arrange()
    {
        float k = Native.Scale(this);
        int gap = Math.Max(5, (int)(6 * k)), n = On.Count;
        foreach (Panel g in grips) if (n < 2 || Only != null) g.Visible = false;
        if (Only != null)
        {
            foreach (Site x in On) if (x != Only) x.Box.Visible = false;
            Only.Bar.Visible = false;
            Only.Box.Bounds = ClientRectangle;
            return;
        }
        if (n == 0 || Width < 1 || Height < 1) return;
        int cols = Cols(n, Mode, Width, k);
        int[] share = new int[n];
        for (int i = 0; i < n; i++) share[i] = On[i].Share;
        Rectangle[] r = Cells(n, cols, ClientSize, gap, Col, Row, share);
        SuspendLayout();
        for (int i = 0; i < n; i++)
        {
            On[i].Bar.Height = (int)(32 * k);
            On[i].Bar.Visible = true;
            On[i].Box.Bounds = coming.Contains(On[i]) ? new Rectangle(r[i].X + push, r[i].Y, r[i].Width, r[i].Height) : r[i];
            On[i].Box.Visible = true;
        }
        for (int i = 0; i < grips.Length; i++)
        {
            bool use = cols == 2 ? i == 0 || i == 1 && n > 2 : i < n - 1, tall = cols > 2 || cols == 2 && i == 0;
            if (use) grips[i].Bounds = tall ? new Rectangle(r[i].Right, 0, gap, cols == 2 && n == 3 ? r[0].Height : Height) : new Rectangle(0, r[cols == 2 ? 0 : i].Bottom, Width, gap);
            grips[i].Cursor = cols > 2 ? Cursors.Default : tall ? Cursors.SizeWE : Cursors.SizeNS;
            grips[i].Visible = use;
        }
        ResumeLayout(true);
    }

    /// <summary>나눠 보인 지금 높이를 그대로 기억해야 다른 경계선이 따라 움직이지 않는다.</summary>
    void Settle()
    {
        if (Height < 1 || Cols(On.Count, Mode, Width, Native.Scale(this)) > 1) return;
        for (int i = 0; i < On.Count - 1; i++) On[i].Share = Keep(On[i].Box.Height * 100 / Height, 15, 85);
    }

    public static int Keep(int v, int lo, int hi) { return Math.Max(lo, Math.Min(Math.Max(lo, hi), v)); }

    void Pull(int n, Point p)
    {
        if (Width < 1 || Height < 1 || n >= On.Count) return;
        float k = Native.Scale(this);
        int cols = Cols(On.Count, Mode, Width, k);
        if (cols > 2) return;
        if (cols == 2)
        {
            int slim = (int)Math.Ceiling(Slim * k * 100 / Width), low = (int)Math.Ceiling(140 * k * 100 / Height);
            if (n == 0) Col = Keep(p.X * 100 / Width, Math.Min(50, slim), Math.Max(50, 100 - slim));
            else Row = Keep(p.Y * 100 / Height, Math.Min(50, low), Math.Max(50, 100 - low));
        }
        else
        {
            int top = On[n].Box.Top, rest = 0, min = (int)(140 * k);
            for (int i = n + 1; i < On.Count - 1; i++) rest += On[i].Box.Height;
            On[n].Share = Keep(Keep(p.Y - top, min, Height - top - rest - min) * 100 / Height, 15, 85);
        }
        Arrange();
    }

    public void Tone(Color back, Color line)
    {
        BackColor = back;
        foreach (Panel g in grips) g.BackColor = line;
    }

    protected override void OnResize(EventArgs e) { base.OnResize(e); Arrange(); }
}

/// <summary>옆 칸을 따로 띄우는 새 창. 처음에는 본창이 없는 모니터에 꽉 차게 열고, 그 뒤로는 둔 자리를 기억한다.</summary>
public class SideForm : Form
{
    public readonly Deck Deck = new Deck();
    public readonly Spot Spot;
    public Site Movie;      // 영상을 전체 화면으로 보는 칸
    public bool Own;        // 영상 때문에 전체 화면으로 바꿨는지

    public SideForm(Form main, string place)
    {
        Spot = new Spot(this);
        AutoScaleMode = AutoScaleMode.None;
        MinimumSize = new Size(420, 320);
        Icon = main.Icon;
        Text = Title(main.Text);
        Deck.Dock = DockStyle.Fill;
        Controls.Add(Deck);
        if (Spot.Load(this, place)) return;
        StartPosition = FormStartPosition.Manual;
        Screen here = Screen.FromControl(main), other = null;
        foreach (Screen s in Screen.AllScreens) if (s.DeviceName != here.DeviceName) { other = s; break; }
        Rectangle w = (other ?? here).WorkingArea;
        Bounds = new Rectangle(w.X + w.Width / 5, w.Y + w.Height / 10, w.Width * 7 / 10, w.Height * 8 / 10);
        if (other != null) WindowState = FormWindowState.Maximized;
    }

    public static string Title(string name) { return "옆 화면 · " + name; }

    /// <summary>칸을 놓을 수 있는 크기. 아직 열지 않았으면 열릴 크기로 어림한다.</summary>
    public Size Room()
    {
        if (Visible && WindowState != FormWindowState.Minimized) return ClientSize;
        Size s = WindowState == FormWindowState.Maximized ? Screen.FromRectangle(Bounds).WorkingArea.Size : WindowState == FormWindowState.Minimized ? RestoreBounds.Size : Bounds.Size;
        return new Size(s.Width, s.Height - (int)(32 * Native.Scale(this)));
    }

    protected override void WndProc(ref Message m)
    {
        base.WndProc(ref m);
        if (m.Msg == 0x02E0) BeginInvoke((Action)Deck.Arrange);   // 배율이 다른 모니터로 옮겼을 때
    }
}

/// <summary>화면의 한 부분을 그대로 베껴 그 위에 덮어 두는 얇은 막. 창 안에 그림을 놓으면 그림보다 자리가 먼저 나타나 예전 것이 비치므로, 그림과 함께 한 번에 나타나는 창을 쓴다.</summary>
public class Film : Form
{
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr to, ref Point at, ref Size size, IntPtr from, ref Point origin, int key, ref int blend, int flags);
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr to, IntPtr at, IntPtr size, IntPtr from, IntPtr origin, int key, ref int blend, int flags);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int t, uint f);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint what);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleBitmap(IntPtr dc, int w, int h);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr o);
    [DllImport("gdi32.dll")] static extern bool BitBlt(IntPtr to, int x, int y, int w, int h, IntPtr from, int fx, int fy, int op);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);

    public Film(Form on, Rectangle r, Region open)
    {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        Bounds = r;
        Region = open;
        Owner = on;
        IntPtr screen = GetDC(IntPtr.Zero), mem = CreateCompatibleDC(screen), bmp = CreateCompatibleBitmap(screen, r.Width, r.Height), old = SelectObject(mem, bmp);
        try
        {
            if (!BitBlt(mem, 0, 0, r.Width, r.Height, screen, r.X, r.Y, 0xCC0020)) throw new System.ComponentModel.Win32Exception();
            Point at = r.Location, zero = Point.Empty;
            Size size = r.Size;
            int full = 255 << 16;
            if (!UpdateLayeredWindow(Handle, screen, ref at, ref size, mem, ref zero, 0, ref full, 2)) throw new System.ComponentModel.Win32Exception();
        }
        catch (Exception) { Dispose(); throw; }
        finally { SelectObject(mem, old); DeleteObject(bmp); DeleteDC(mem); ReleaseDC(IntPtr.Zero, screen); }
        SetWindowPos(Handle, GetWindow(on.Handle, 3), 0, 0, 0, 0, 0x53);   // 본창 바로 위에, 차례를 빼앗지 않고 보인다
    }
    public void Fade(double a) { int b = (int)(255 * Math.Max(0, Math.Min(1, a))) << 16; if (!IsDisposed) UpdateLayeredWindow(Handle, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 0, ref b, 2); }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams c = base.CreateParams; c.ExStyle |= 0x80000 | 0x20 | 0x8000000 | 0x80; return c; } }   // 누르는 것은 아래로 지나간다
}

/// <summary>본창의 왼쪽이나 오른쪽에 붙는 옆 칸 하나. 폭은 화면 배율을 뺀 값으로, 차례로 한 줄에 하나, 둘, 셋 이상일 때.</summary>
public class Lane
{
    public readonly bool Left;
    public readonly Deck Deck = new Deck();
    public readonly Splitter Grip = new Splitter();
    public int One = 460, Two = 900, More = 1618, Cols = 1;
    public Lane(bool left)
    {
        Left = left;
        Deck.Dock = Grip.Dock = left ? DockStyle.Left : DockStyle.Right;
        Deck.Visible = Grip.Visible = false;
    }
    public int Full { get { return Deck.Width + Grip.Width; } }
    public void Show(bool on) { Deck.Visible = Grip.Visible = on; }
    public void Back() { Grip.SendToBack(); Deck.SendToBack(); }   // 맨 뒤에 있는 것이 먼저 자리를 잡는다: 옆 칸 → 경계선 → 나머지
}

public class DeskForm : Form
{
    public const string Home = "http://127.0.0.1:5077/";
    static readonly string Root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
    static readonly string Data = Path.Combine(Root, "data");

    public readonly WebView2 Desk = new WebView2();
    public readonly Lane[] Lanes = { new Lane(false), new Lane(true) };   // 오른쪽, 왼쪽
    public SideForm Extra;     // 새 창. 처음 쓸 때 만든다
    int mode, mode2;   // 옆 칸과 새 창의 배치
    bool joined;       // 창이 좁아 양쪽을 오른쪽 하나로 모았는지
    public readonly Site[] Sites =
    {
        new Site("threads", "Threads", "https://www.threads.com/", 55, "*.threads.com", "*.threads.net", "*.instagram.com", "*.facebook.com"),
        new Site("gemini", "Gemini", "https://gemini.google.com/app", 50, "gemini.google.com", "gemini.google", "accounts.google.com", "accounts.google.co.kr", "accounts.youtube.com", "consent.google.com"),
        new Site("claude", "Claude", "https://claude.ai/new", 50, "*.claude.ai", "*.claude.com", "accounts.google.com", "accounts.google.co.kr", "appleid.apple.com"),
        new Site("chatgpt", "ChatGPT", "https://chatgpt.com/", 50, "*.chatgpt.com", "*.openai.com", "accounts.google.com", "accounts.google.co.kr", "accounts.youtube.com", "appleid.apple.com", "login.live.com", "login.microsoftonline.com"),
    };
    public readonly Site[] Videos =
    {
        new Site("youtube", "YouTube", "https://www.youtube.com/", 50, "*.youtube.com", "youtu.be", "accounts.google.com", "accounts.google.co.kr", "consent.google.com"),
        new Site("netflix", "Netflix", "https://www.netflix.com/browse", 50, "*.netflix.com"),
    };
    readonly Dictionary<string, Web> webs = new Dictionary<string, Web>();   // 화면 안의 것: 웹 카드(card)와 색인으로 연 사이트(s…)
    readonly List<ViewForm> outs = new List<ViewForm>();
    readonly Raiser raiser = new Raiser();
    readonly System.Windows.Forms.Timer windows = new System.Windows.Forms.Timer();   // 아래 막대의 창 목록
    string listed = "";
    readonly Label wait = new Label();
    CoreWebView2Environment env;
    readonly Spot spot;
    bool dark, applying, asked;
    Rectangle area;            // Home Desk 화면 안에서 영상 카드의 자리
    bool showing;              // 대화상자 등에 가리지 않아 보여도 되는지
    int every = 600;           // Threads를 새로 고치는 간격(초). 0이면 안 함
    DateTime fresh = DateTime.Now;
    readonly System.Windows.Forms.Timer clock = new System.Windows.Forms.Timer();
    Site cinema;               // 영상을 전체 화면으로 보는 칸
    bool ownFull;              // 영상 때문에 창을 전체 화면으로 바꿨는지
    int retry;

    public DeskForm()
    {
        spot = new Spot(this);
        Text = "Home Desk";
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Color.FromArgb(18, 18, 20);
        MinimumSize = new Size(700, 500);
        try { Icon = new Icon(Path.Combine(Root, "web", "homedesk.ico")); } catch (Exception) { }
        LoadBounds();

        wait.Text = "Home Desk를 여는 중입니다…";
        wait.TextAlign = ContentAlignment.MiddleCenter;
        wait.Dock = DockStyle.Fill;
        Desk.Dock = DockStyle.Fill;
        Desk.Visible = false;
        for (int i = Sites.Length - 1; i >= 0; i--)
        {
            Site site = Sites[i];
            Row(site.Bar, 25, 11, 11, 17, 20, 16);
            Button name = AddButton(site.Bar, site.Name, site.Name + " 첫 화면으로", delegate { Go(site, site.Home); });
            name.Font = new Font(Font, FontStyle.Bold);
            AddButton(site.Bar, "←", "뒤로", delegate { if (Live(site) && site.View.CanGoBack) site.View.GoBack(); });
            AddButton(site.Bar, "↻", "새로고침", delegate { if (Live(site)) site.View.Reload(); });
            AddButton(site.Bar, "넓게", "이것만 보기 또는 함께 보기", delegate { Solo(site); });
            site.Move = AddButton(site.Bar, "새 창", site.Name + " 새 창으로 옮기기 또는 되돌리기", delegate { Try(delegate { site.Away = !site.Away; }); });
            AddButton(site.Bar, "닫기", site.Name + " 닫기", delegate { site.Open = false; Stack(); Tell(); });
            site.Box.Visible = false;
            site.Box.Controls.Add(site.Bar);
        }
        foreach (Site v in Videos)
        {
            v.Box.Visible = false;
            v.Box.BackColor = Color.Black;
            Controls.Add(v.Box);   // 먼저 더한 것이 맨 위에 놓인다
        }
        // 나중에 더한 것이 먼저 자리를 잡는다: 옆 칸 → 경계선 → 나머지
        Controls.Add(Desk);
        Controls.Add(wait);
        foreach (Lane l in Lanes)
        {
            Lane at = l;
            at.Deck.Moved = Tell;
            Controls.Add(at.Grip);
            Controls.Add(at.Deck);
            at.Grip.SplitterMoved += delegate { Dragged(at); };
        }
        try { dark = File.ReadAllText(Path.Combine(Data, "look.txt")).Trim() == "dark"; } catch (Exception) { }   // 지난번 밝기로 열어 번쩍이지 않게
        Paint2();

        Resize += delegate { Land(); if (WindowState != FormWindowState.Minimized && cinema == null && Joined() != joined) { quiet = true; Stack(); quiet = false; } else Fit(); Cover(); Span(); };
        Desk.KeyDown += OnKey;
        Desk.Resize += delegate { Video(); };
        Desk.Move += delegate { Video(); };
        windows.Interval = 1000;
        windows.Tick += delegate { Cover(); SendWindows(); };
        clock.Interval = 2000;
        clock.Tick += delegate { Cover(); Refresh2(); Unload(); };
        clock.Start();
        Load += delegate { Start(); };
        FormClosing += delegate { SaveBounds(); };
        FormClosed += delegate { closed = true; Taskbar.Restore(); if (Extra != null) Extra.Dispose(); foreach (ViewForm f in outs.ToArray()) f.Dispose(); };
    }

    /// <summary>끌 때 화면이 뒤로 물러난 다음 창이 사라진다. Windows가 끄라고 한 것이면 기다리게 하지 않는다.</summary>
    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (!leaving && e.CloseReason == CloseReason.UserClosing && Desk.Visible && Desk.CoreWebView2 != null && WindowState != FormWindowState.Minimized && Motion.On)
        {
            leaving = true;
            e.Cancel = true;
            Land();
            foreach (Site v in Over()) v.Box.Visible = false;
            Desk.CoreWebView2.PostWebMessageAsJson("{\"bye\":true}");
            Motion.Run(210, delegate { }, delegate { if (Extra != null) Extra.Hide(); foreach (ViewForm f in outs) f.Hide(); Hide(); Close(); });
            return;
        }
        if (leaving && e.CloseReason == CloseReason.UserClosing && Visible) { e.Cancel = true; return; }   // 물러나는 동안 X를 또 누른 것
        base.OnFormClosing(e);
    }
    bool leaving;

    static void Row(TableLayoutPanel t, params int[] parts)
    {
        t.Dock = DockStyle.Top;
        t.ColumnCount = parts.Length;
        t.RowCount = 1;
        foreach (int p in parts) t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, p));
    }

    static Button AddButton(TableLayoutPanel to, string text, string name, EventHandler click)
    {
        Button b = new Button();
        b.Text = text;
        b.AccessibleName = name;
        b.Dock = DockStyle.Fill;
        b.FlatStyle = FlatStyle.Flat;
        b.FlatAppearance.BorderSize = 0;
        b.Margin = b.Padding = Padding.Empty;
        b.Click += click;
        to.Controls.Add(b);
        return b;
    }

    protected override void WndProc(ref Message m)
    {
        bool held = Held();
        if (held && m.Msg == 0x0112)   // 제목 줄을 끌거나 두 번 누르기, 가장자리 끌기, 최대화 단추
        {
            int c = (int)(m.WParam.ToInt64() & 0xFFF0);
            if (c == 0xF010 || c == 0xF000 || (c == 0xF030 && !homeMax) || (c == 0xF120 && WindowState == FormWindowState.Maximized)) return;
        }
        if (held && m.Msg == 0x0046 && !homeMax)   // Win+화살표나 다른 프로그램이 옮기려 할 때. -32000은 최소화다
        {
            int flags = Marshal.ReadInt32(m.LParam, IntPtr.Size * 2 + 16);
            if ((flags & 3) != 3 && Marshal.ReadInt32(m.LParam, IntPtr.Size * 2) > -30000)
            {
                int[] to = { home.X, home.Y, home.Width, home.Height };
                for (int i = 0; i < 4; i++) Marshal.WriteInt32(m.LParam, IntPtr.Size * 2 + i * 4, to[i]);
            }
        }
        base.WndProc(ref m);
        if (m.Msg == 0x02E0) BeginInvoke((Action)Fit);   // 배율이 다른 모니터로 옮겼을 때
        if (held && m.Msg == 0x0005 && m.WParam.ToInt64() == (homeMax ? 0 : 2)) BeginInvoke((Action)Return);
        if (locked && m.Msg == 0x007E) { back.Stop(); back.Start(); }   // 모니터가 꺼졌다 켜지면 Windows가 창을 흩어 놓는다
    }

    // ── 창 자리와 잠금 ──
    bool locked, homeMax, letting;
    Rectangle home;
    readonly System.Windows.Forms.Timer back = new System.Windows.Forms.Timer();
    static readonly string LockFile = Path.Combine(Data, "lock.txt");

    /// <summary>잠근 자리를 지켜야 하는 때인지. 그 모니터가 없으면 다른 곳에 놓이게 둔다.</summary>
    bool Held()
    {
        if (!locked || letting || spot == null || spot.Full || cinema != null) return false;
        foreach (Screen s in Screen.AllScreens) { Rectangle i = Rectangle.Intersect(s.WorkingArea, home); if (i.Width >= 200 && i.Height >= 150) return true; }
        return false;
    }

    void Return()
    {
        if (!Held() || WindowState == FormWindowState.Minimized) return;
        letting = true;
        if (homeMax)
        {
            if (Screen.FromControl(this).DeviceName != Screen.FromRectangle(home).DeviceName) { WindowState = FormWindowState.Normal; Bounds = home; }
            WindowState = FormWindowState.Maximized;
        }
        else { WindowState = FormWindowState.Normal; Bounds = home; }
        letting = false;
        Where();
    }

    /// <summary>적어 둔 잠금을 읽는다. 없으면 잠그지 않은 것이다.</summary>
    void LoadLock()
    {
        back.Interval = 1500;
        back.Tick += delegate { back.Stop(); Return(); };
        try
        {
            if (!File.Exists(LockFile)) return;
            string line = File.ReadAllText(LockFile).Trim();
            string[] t = line.Split(',');
            Rectangle r = new Rectangle(int.Parse(t[0]), int.Parse(t[1]), int.Parse(t[2]), int.Parse(t[3]));
            bool max = t[4] == "1";
            Spot.Load(this, line);
            home = r; homeMax = max; locked = true;
        }
        catch (Exception x) { Log("잠근 자리를 읽지 못했습니다: " + x.Message); }
    }

    void Lock(bool on)
    {
        try
        {
            if (on)
            {
                string line = spot.Save();
                string[] t = line.Split(',');
                Directory.CreateDirectory(Data);
                File.WriteAllText(LockFile, line);
                home = new Rectangle(int.Parse(t[0]), int.Parse(t[1]), int.Parse(t[2]), int.Parse(t[3]));
                homeMax = t[4] == "1";
            }
            else File.Delete(LockFile);
            locked = on;
        }
        catch (Exception x) { Log("창을 잠그지 못했습니다: " + x.Message); }
        Hold();
        Where();
    }

    /// <summary>잠그면 옆 칸의 경계선도 끌리지 않는다.</summary>
    void Hold() { foreach (Lane l in Lanes) { l.Grip.Enabled = !locked; l.Deck.Hold(locked); } }

    /// <summary>지금 모니터의 작업 영역에서 left%부터 width%만큼을 쓴다.</summary>
    void Place(double left, double width)
    {
        if (locked || spot.Full || cinema != null) return;
        if (width >= 99.5) { WindowState = FormWindowState.Maximized; Where(); return; }
        Rectangle w = Screen.FromControl(this).WorkingArea;
        int x = w.X + (int)Math.Round(w.Width * left / 100), r = w.X + (int)Math.Round(w.Width * (left + width) / 100);
        WindowState = FormWindowState.Normal;
        Bounds = new Rectangle(x, w.Y, r - x, w.Height);
        Rectangle b = Bounds, e = Native.Seen(this);
        Bounds = new Rectangle(x - (e.X - b.X), w.Y - (e.Y - b.Y), r - x + b.Width - e.Width, w.Height + b.Height - e.Height);
        Where();
    }

    void Where()
    {
        if (WindowState == FormWindowState.Minimized) return;
        Screen s = Screen.FromControl(this);
        Rectangle w = s.WorkingArea, e = Native.Seen(this);
        bool max = WindowState == FormWindowState.Maximized;
        Dictionary<string, object> d = new Dictionary<string, object>();
        d["left"] = max ? 0 : Math.Round(100.0 * (e.X - w.X) / w.Width, 1);
        d["width"] = max ? 100 : Math.Round(100.0 * e.Width / w.Width, 1);
        d["top"] = max ? 0 : Math.Round(100.0 * (e.Y - w.Y) / w.Height, 1);
        d["height"] = max ? 100 : Math.Round(100.0 * e.Height / w.Height, 1);
        d["min"] = (int)Math.Ceiling(100.0 * MinimumSize.Width / w.Width);
        d["w"] = s.Bounds.Width;
        d["h"] = s.Bounds.Height;
        d["locked"] = locked;
        Send("spot", d);
    }

    static bool Live(Site x) { return x.View != null && x.View.CoreWebView2 != null; }

    public Site Find(string id)
    {
        foreach (Site x in Sites) if (x.Id == id) return x;
        foreach (Site x in Videos) if (x.Id == id) return x;
        return null;
    }

    // ── 배치 ──
    void Dragged(Lane l)
    {
        if (applying || !l.Deck.Visible) return;
        int w = (int)Math.Round(l.Deck.Width / Native.Scale(this));
        if (l.Cols > 2) l.More = Deck.Keep(w, Deck.Pair, 3600); else if (l.Cols == 2) l.Two = Deck.Keep(w, Deck.Pair, 2400); else l.One = Limit(w);
        Fit();
        Tell();
    }

    /// <summary>양쪽에 켠 것이 있는데 둘을 나란히 둘 폭이 안 되면 오른쪽 하나로 모은다.</summary>
    bool Joined()
    {
        bool l = false, r = false;
        foreach (Site x in Sites) if (x.Open && !x.Away) { if (x.Left2) l = true; else r = true; }
        float k = Native.Scale(this);
        return l && r && Most(ClientSize.Width, k) < (int)(650 * k);
    }

    List<Site> Lit(Lane l)
    {
        List<Site> on = new List<Site>();
        foreach (Site x in Sites) if (x.Open && !x.Away && (joined ? !l.Left : x.Left2 == l.Left)) on.Add(x);
        return on;
    }

    /// <summary>그 옆 칸을 뺀 나머지 자리.</summary>
    Rectangle Rest(Lane but)
    {
        int a = 0, b = ClientSize.Width;
        foreach (Lane l in Lanes) if (l != but && l.Deck.Visible) { if (l.Left) a += l.Full; else b -= l.Full; }
        return new Rectangle(a, 0, Math.Max(0, b - a), ClientSize.Height);
    }

    public static int Limit(int css) { return Math.Max(320, Math.Min(900, css)); }

    List<Site> Lit(bool away)
    {
        List<Site> on = new List<Site>();
        foreach (Site x in Sites) if (x.Open && x.Away == away) on.Add(x);
        return on;
    }

    /// <summary>켜진 것만 본창의 옆 칸과 새 창에 늘어놓는다.</summary>
    public void Stack()
    {
        if (cinema != null) { if (cinema.Open && !cinema.Away) return; Cinema(cinema, false); return; }
        if (Extra != null && Extra.Movie != null && !(Extra.Movie.Open && Extra.Movie.Away)) { Movie(Extra.Movie, false); return; }
        Land();
        joined = Joined();
        List<Site> away = Lit(true);
        bool glide = !quiet && ready && Desk.Visible && WindowState != FormWindowState.Minimized && Motion.On;
        foreach (Lane l in Lanes) l.Deck.Mode = mode;
        Fit();
        if (away.Count > 0)
        {
            MakeExtra();
            if (!Extra.Visible)
            {
                Extra.Show();
                if (Screen.FromControl(Extra).DeviceName != Screen.FromControl(this).DeviceName) Activate();   // 다른 모니터면 쓰던 창을 그대로 쓴다
            }
            else if (Extra.WindowState == FormWindowState.Minimized && away.Count > Extra.Deck.On.Count) Native.Front(Extra.Handle);
            Extra.Deck.Set(away, mode2, glide && Extra.Visible);
        }
        int moves = 0;
        foreach (Lane l in Lanes) if (Lit(l).Count > 0 != l.Deck.Visible) moves++;
        Lane turn = null;
        bool enter = false;
        foreach (Lane l in Lanes)
        {
            List<Site> on = Lit(l);
            Deck d = l.Deck;
            bool fresh = !d.Visible, slide = glide && moves == 1;   // 한쪽에서 다른 쪽으로 옮기는 때처럼 둘이 함께 바뀌면 바로 놓는다
            bool mine = d.On.Count > 0 && d.On.TrueForAll(delegate(Site x) { return x.Box.Parent == d; });   // 새 창으로 옮긴 것이면 밀어낼 것이 없다
            if (on.Count > 0)
            {
                if (fresh && slide) { Rectangle was = Desk.Bounds; Desk.Dock = DockStyle.None; Desk.Bounds = was; turn = l; enter = true; }   // Dock을 풀면 처음 만든 크기(0)로 돌아가므로 지금 크기를 다시 준다. 옆 칸이 다 들어올 때까지 화면은 그대로 두고, 카드만 먼저 비켜 선다
                SuspendLayout();   // 둘이 따로 나타나면 폭이 두 번 바뀐다
                l.Show(true);
                ResumeLayout(true);
                d.Set(on, mode, glide && !fresh);
            }
            else if (d.Visible && slide && mine) turn = l;
            else { l.Show(false); d.Set(on, mode, false); }
        }
        if (turn != null) Slide(turn, enter);
        if (away.Count == 0 && Extra != null && Extra.Visible) { Extra.Spot.Set(false); Extra.Hide(); Extra.Deck.Set(away, mode2, false); Cover(); }
        foreach (Site x in Sites)
        {
            x.Move.Text = x.Away ? "합치기" : "새 창";
            if (x.Open && x.View == null && env != null) { if (glide) Later(x); else Load2(x); }   // 사이트를 여는 일이 움직임을 끊지 않게 한다
            if (!Live(x)) continue;
            x.View.CoreWebView2.IsMuted = !x.Open;
            if (!x.Open) Pause(x);
        }
    }

    bool quiet;       // 창 크기가 바뀌는 중이라 움직임 없이 놓는다
    bool ready;       // 켤 때 한꺼번에 여는 칸은 밀어 넣지 않는다
    Action land;      // 옆 칸이 움직이는 동안에만 있다. 부르면 바로 끝자리에 놓는다
    Action go;        // 화면이 카드를 옮길 채비를 마치면 부른다. 둘이 같은 때에 떠난다
    void Land() { Action a = land; land = null; go = null; if (a != null) a(); }

    void Later(Site x)
    {
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
        t.Interval = 750;
        t.Tick += delegate { t.Dispose(); if (!closed && x.Open && x.View == null && env != null) Load2(x); };
        t.Start();
    }

    /// <summary>배경 그림이 창 전체에 맞춰 걸리게 한다. 옆 칸을 여닫아도 그림이 움직이지 않는다.</summary>
    void Span()
    {
        Dictionary<string, object> d = new Dictionary<string, object>();
        d["w"] = ClientSize.Width;
        d["x"] = Desk.Left;
        Send("span", d);
    }

    Film still;   // 메인 화면의 방금 모습

    /// <summary>메인 화면의 왼쪽 끝이 옮겨지면 페이지가 새로 그려지기까지 내용이 옆으로 튄다. 그동안 방금 모습으로 덮는다.</summary>
    void Freeze(Rectangle r)
    {
        Thaw();
        if (r.Width < 1 || r.Height < 1) return;
        try
        {
            Region open = new Region(new Rectangle(Point.Empty, r.Size));
            foreach (Site x in Over()) if (x.Box.Visible && x.Box.Parent == this) { Rectangle hole = x.Box.Bounds; hole.Offset(-r.X, -r.Y); open.Exclude(hole); }   // 재생 중인 영상이 멈춰 보이지 않게
            Film p = still = new Film(this, RectangleToScreen(r), open);
            System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
            t.Interval = 1100;   // 답이 없어도 여기까지만 덮는다
            t.Tick += delegate { t.Dispose(); if (still == p) Thaw(); };
            t.Start();
        }
        catch (Exception x) { Thaw(); Log("화면을 덮지 못했습니다: " + x.Message); }   // 잠금 화면처럼 읽을 수 없는 때
    }

    /// <summary>다 그렸다는 답이 와도 모니터에 나오기까지 몇 장면이 더 걸린다. 멎은 화면이라 더 덮어도 표가 나지 않는다.</summary>
    void Later(Film p)
    {
        if (p == null) return;
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
        t.Interval = 150;
        t.Tick += delegate { t.Dispose(); if (still == p) Thaw(true); };
        t.Start();
    }

    void Thaw(bool fade = false)
    {
        if (still == null) return;
        Film p = still;
        still = null;
        if (fade) Motion.Run(190, delegate(double a) { p.Fade(a < .3 ? 1 : (1 - a) / .7); }, p.Dispose); else p.Dispose();   // 밑의 화면이 모니터에 나올 때까지 몇 장면은 그대로 덮어 둔다
    }

    /// <summary>화면 위에 얹은 사이트나 영상 하나를 옆 칸과 함께 옮긴다. 크기도 함께 바꾸어 가므로 가운데에 놓인 내용이 한 번에 튀지 않는다.</summary>
    class Ride
    {
        public Site Who;
        public Rectangle From, To;
        public void Start() { From = Who.Box.Bounds; }   // 안쪽 화면은 틀에 꽉 차게 붙어 있어 함께 커지고 줄어든다
        static int Mid(int a, int b, double t) { return a + (int)Math.Round((b - a) * t); }
        public void At(double t)
        {
            int x = Mid(From.Left, To.Left, t), y = Mid(From.Top, To.Top, t);
            Who.Box.SetBounds(x, y, Mid(From.Right, To.Right, t) - x, Mid(From.Bottom, To.Bottom, t) - y);
        }
    }
    readonly List<Ride> rides = new List<Ride>();
    int slideN;
    System.Collections.IList seats;   // 화면이 미리 알려 준, 움직임이 끝났을 때의 자리

    /// <summary>자리를 받은 것은 함께 옮기고, 받지 못한 카드는 움직이는 동안 감춘다.</summary>
    void Board(Rectangle goal)
    {
        foreach (object o in seats ?? new object[0])
        {
            Dictionary<string, object> s = o as Dictionary<string, object>;
            object v;
            int[] n = new int[4];
            bool good = s != null;
            for (int i = 0; i < 4 && good; i++) if (good = s.TryGetValue("xywh".Substring(i, 1), out v) && v is int) n[i] = (int)v;
            if (!good || !s.TryGetValue("id", out v) || !(v is string)) continue;
            Web w = null;
            Site who = null;
            if ((string)v == "vid") { foreach (Site x in Videos) if (x.Box.Visible) who = x; }
            else if (webs.TryGetValue((string)v, out w)) who = w;
            if (who == null || !who.Box.Visible || who.Box.Parent != this) continue;
            Ride r = new Ride();
            r.Who = who;
            r.To = new Rectangle(Desk.Left + n[0], Desk.Top + n[1], n[2], n[3]);
            Rectangle end = new Rectangle(r.To.X - goal.X, r.To.Y - goal.Y, n[2], n[3]);
            if (w != null) w.Area = end; else area = end;
            r.Start();
            rides.Add(r);
        }
        foreach (Site v in Over()) if ((!(v is Web) || v.Id == "card") && !rides.Exists(delegate(Ride r) { return r.Who == v; })) v.Box.Visible = false;
    }

    /// <summary>옆 칸을 창 끝에서 밀어 넣거나 밀어낸다. 그동안 나머지 자리는 그대로 두어 매번 다시 그리지 않게 한다.</summary>
    void Slide(Lane l, bool show)
    {
        bool left = l.Left;
        Deck side = l.Deck;
        Splitter grip = l.Grip;
        Rectangle at = side.Bounds, rest = Rest(l);
        int full = l.Full, gone = left ? -full : ClientSize.Width + grip.Width, from = show ? gone : at.X, to = show ? at.X : gone;
        Rectangle less = new Rectangle(rest.X + (left ? full : 0), 0, rest.Width - full, rest.Height);   // 옆 칸이 있을 때 메인 화면의 자리
        const int ms = 620;
        land = delegate { };   // 메인 화면의 자리가 바뀌어도 얹은 것은 아직 그대로 둔다
        SuspendLayout();
        seats = null;
        Dictionary<string, object> d = new Dictionary<string, object>();
        d["show"] = show;
        d["px"] = full;
        d["left"] = left;
        d["ms"] = ms;
        d["x"] = rest.X;
        d["n"] = ++slideN;   // 지난 움직임의 답이 늦게 와서 이번 것을 떠나보내지 않게
        Send("slide", d);
        Action<double> put = delegate(double a) { side.Left = from + (int)((to - from) * a); grip.Left = left ? side.Right : side.Left - grip.Width; Native.Paint(side); };
        if (show) put(0);   // 창 밖에 놓은 뒤에 앞으로 꺼낸다. 거꾸로 하면 제자리에 한 번 번쩍 나타난다
        grip.BringToFront();
        side.BringToFront();
        if (!show && left) { Freeze(new Rectangle(Point.Empty, ClientSize)); Motion.Wait(); }   // 메인 화면이 왼쪽으로 옮겨 가며 잠깐 어긋난다. 창 전체를 덮고, 덮개가 모니터에 나온 뒤에 밑을 넓힌다
        if (!show) { Desk.Dock = DockStyle.None; Desk.Bounds = rest; }   // 밑에서 먼저 넓어지고, 옆 칸이 그 위를 지나 나간다
        Action stop = delegate { };
        bool[] whole = { false };   // 끝까지 갔는지. 도중에 끊기면 화면에 중간 모습이 있으므로 덮개를 뜨지 않는다
        System.Windows.Forms.Timer late = new System.Windows.Forms.Timer();
        go = delegate { go = null; late.Dispose(); Board(show ? less : rest); Thaw(true); stop = Motion.Run(ms, delegate(double a) { put(a); foreach (Ride r in rides) r.At(a); }, delegate { whole[0] = true; Land(); }); };
        late.Interval = still != null ? 900 : 450;   // 화면이 바빠 답이 늦으면 먼저 떠난다
        late.Tick += delegate { if (go != null) go(); };
        late.Start();
        land = delegate
        {
            late.Dispose();
            stop();
            rides.Clear();
            if (show && whole[0]) { Freeze(less); Motion.Wait(); }   // 폭이 바뀌면 화면이 카드를 새로 그리는 동안 잠깐 빈다. 방금 모습으로 덮어 둔다
            if (show) Desk.Bounds = less;   // 먼저 좁혀야 앞뒤 순서를 되돌릴 때 옆 칸을 덮지 않는다
            Desk.Dock = DockStyle.Fill;
            l.Show(show);
            if (!show) side.Set(new List<Site>(), mode, false);
            l.Back();   // 자리를 잡는 차례를 처음대로
            ResumeLayout(true);
            Span();
            Video();
        };
    }

    void MakeExtra()
    {
        if (Extra != null) return;
        string place = "";
        try { place = File.ReadAllText(Path.Combine(Data, "window2.txt")).Trim(); } catch (Exception) { }   // 처음이면 기본 자리
        Extra = new SideForm(this, place);
        Extra.Deck.Col = col2;
        Extra.Deck.Row = row2;
        Extra.Deck.Moved = Tell;
        Extra.FormClosing += delegate(object s, FormClosingEventArgs e)
        {
            if (e.CloseReason != CloseReason.UserClosing) return;
            e.Cancel = true;   // 만들어 둔 창을 다시 쓰고, 그 안의 칸만 닫는다
            foreach (Site x in Sites) if (x.Away) x.Open = false;
            Stack();
            Tell();
        };
        Paint2();
    }
    int col2 = 50, row2 = 50;

    /// <summary>사용자가 고른 배치를 해 본다. 모니터나 창에 들어가지 않으면 되돌리고 까닭을 알린다.</summary>
    public bool Try(Action change)
    {
        bool[] open = new bool[Sites.Length], away = new bool[Sites.Length], left = new bool[Sites.Length];
        for (int i = 0; i < Sites.Length; i++) { open[i] = Sites[i].Open; away[i] = Sites[i].Away; left[i] = Sites[i].Left2; }
        int[] n = { Lit(Lanes[0]).Count, Lit(Lanes[1]).Count };
        int m = Lit(true).Count;
        int g = mode, g2 = mode2;
        change();
        float k = Native.Scale(this);
        string why = null;
        joined = Joined();
        int most = Most(ClientSize.Width, k), top = Most(Screen.FromControl(this).WorkingArea.Width, k), r = Lit(Lanes[0]).Count, q2 = Lit(Lanes[1]).Count, half = r > 0 && q2 > 0 ? (int)(326 * k) : 0;   // 양쪽에 있으면 다른 쪽의 가장 좁은 폭을 남긴다
        for (int i = 0; i < 2 && why == null; i++)
        {
            int c = i == 0 ? r : q2;
            if (c > 0 || i == 0 && q2 == 0) why = Deck.Refuse(c, n[i], mode, g, (int)((most - half) / k), (int)(ClientSize.Height / k), (int)((top - half) / k), false);
        }
        if (why == null && (Lit(true).Count > m || mode2 != g2))
        {
            MakeExtra();
            float q = Native.Scale(Extra);
            Size s = Extra.Room();
            why = Deck.Refuse(Lit(true).Count, m, mode2, g2, (int)(s.Width / q), (int)(s.Height / q), (int)(Screen.FromControl(Extra).WorkingArea.Width / q), true);
        }
        if (why != null)
        {
            for (int i = 0; i < Sites.Length; i++) { Sites[i].Open = open[i]; Sites[i].Away = away[i]; Sites[i].Left2 = left[i]; }
            mode = g;
            mode2 = g2;
            BeginInvoke((Action)delegate { Warn(why); });
        }
        Stack();
        Tell();
        return why == null;
    }

    protected virtual void Warn(string why) { MessageBox.Show(this, why, "Home Desk", MessageBoxButtons.OK, MessageBoxIcon.Warning); }

    void Solo(Site site)
    {
        Deck d = site.Box.Parent as Deck;
        if (d == null) return;
        if (d.On.Count > 1)
        {
            d.Together = new List<Site>(d.On);
            foreach (Site x in d.Together) x.Open = x == site;
        }
        else if (d.Together != null)
        {
            foreach (Site x in d.Together) if (x.Away == site.Away) x.Open = true;
            d.Together = null;
        }
        else return;
        Stack();
        Tell();
    }

    // ── 영상 카드 ──
    /// <summary>고른 영상 사이트를 카드 자리에 맞춰 얹고, 나머지는 감추고 멈춘다.</summary>
    void Video()
    {
        if (cinema != null) return;
        if (land != null) return;   // 움직임이 끝나면 다시 부른다
        foreach (Site v in Videos)
        {
            if (v.Open && area.Width > 0) v.Box.Bounds = new Rectangle(Desk.Left + area.X, Desk.Top + area.Y, area.Width, area.Height);
            bool see = v.Open && showing && area.Width > 0;
            if (v.Box.Visible != see) v.Box.Visible = see;
            if (see)
            {
                v.Box.BringToFront();
                if (v.View == null && env != null) Load2(v);
            }
        }
        foreach (Web w in webs.Values)
        {
            if (w.Area.Width > 0) w.Box.Bounds = new Rectangle(Desk.Left + w.Area.X, Desk.Top + w.Area.Y, w.Area.Width, w.Area.Height);
            bool see = w.Show && w.Area.Width > 0;
            if (w.Box.Visible != see) w.Box.Visible = see;
            if (see) w.Box.BringToFront();
        }
    }

    /// <summary>Home Desk 화면 위에 얹는 것 모두.</summary>
    List<Site> Over()
    {
        List<Site> all = new List<Site>(Videos);
        foreach (Web w in webs.Values) all.Add(w);
        return all;
    }

    // ── 보기 창과 웹 카드 ──
    /// <summary>화면이 알려 준 자리에 그 주소를 띄운다. 주소가 비면 닫는다.</summary>
    void Put(string id, string url, Rectangle area, bool show)
    {
        if (id != "card" && (id == null || id.Length > 20 || id[0] != 's')) return;
        Web w;
        webs.TryGetValue(id, out w);
        if (string.IsNullOrEmpty(url)) { if (w != null) { webs.Remove(id); Drop(w); } return; }
        if (!Web.Good(url)) { if (w != null) { webs.Remove(id); Drop(w); } Send("webbad", id); return; }
        if (w == null)
        {
            webs[id] = w = new Web(id, url);
            w.Box.BackColor = Lanes[0].Deck.BackColor;
            Controls.Add(w.Box);
            w.Box.BringToFront();
        }
        else if (w.Home != url)
        {
            w.Home = url;
            if (Live(w)) w.View.CoreWebView2.Navigate(url);
        }
        w.Area = area;
        w.Show = show;
        if (w.View == null && env != null) LoadWeb(w);
        Video();
    }

    void Drop(Web w)
    {
        if (cinema == w) Cinema(w, false);
        w.Open = false;
        if (w.Box.Parent != null) w.Box.Parent.Controls.Remove(w.Box);
        if (w.View != null) w.View.Dispose();
        w.View = null;
        w.Box.Dispose();
    }

    void Send(string key, object v)
    {
        if (Desk.CoreWebView2 == null) return;
        Dictionary<string, object> d = new Dictionary<string, object>();
        d[key] = v;
        Desk.CoreWebView2.PostWebMessageAsJson(new JavaScriptSerializer().Serialize(d));
    }

    void Report(Web w)
    {
        if (!Live(w)) return;
        CoreWebView2 c = w.View.CoreWebView2;
        if (w.Out != null) { w.Out.Text = c.DocumentTitle == "" ? w.Place() : c.DocumentTitle; w.Where.Text = w.Place(); return; }
        Dictionary<string, object> d = new Dictionary<string, object>();
        d["id"] = w.Id;
        d["title"] = c.DocumentTitle;
        d["place"] = w.Place();
        d["back"] = c.CanGoBack;
        d["url"] = c.Source;
        Send("web", d);
    }

    /// <summary>페이지가 다 그려질 때까지 덮어 둔다. 빈 화면의 색이 잇달아 바뀌며 깜빡이는 것을 가린다.</summary>
    void Veil(Site x)
    {
        Label v = new Label();
        v.Dock = DockStyle.Fill;
        v.TextAlign = ContentAlignment.MiddleCenter;
        v.BackColor = x.Box.BackColor;
        v.ForeColor = Color.Gray;
        v.Text = (x.Name + " 여는 중").Trim();
        x.Box.Controls.Add(v);
        v.BringToFront();
        System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
        v.Disposed += delegate { t.Dispose(); };
        t.Tick += delegate { v.Dispose(); };
        t.Interval = 6000;   // 끝내 답이 없는 사이트도 여기까지만 덮는다
        t.Start();
        Action<int> soon = delegate(int ms) { if (v.IsDisposed || x.View.CoreWebView2.Source == "about:blank" || t.Interval <= ms) return; t.Stop(); t.Interval = ms; t.Start(); };
        x.View.CoreWebView2.DOMContentLoaded += delegate { soon(700); };
        x.View.CoreWebView2.NavigationCompleted += delegate { soon(150); };
    }

    async void LoadWeb(Web w)
    {
        try
        {
            WebView2 t = new WebView2();
            w.View = t;
            t.Dock = DockStyle.Fill;
            t.DefaultBackgroundColor = w.Box.BackColor;
            w.Box.Controls.Add(t);
            t.BringToFront();
            t.KeyDown += OnKey;
            await t.EnsureCoreWebView2Async(env);
            CoreWebView2 c = t.CoreWebView2;
            c.Settings.IsWebMessageEnabled = false;
            c.Settings.AreHostObjectsAllowed = false;
            c.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e)
            {
                if (e.WindowFeatures.HasSize || e.WindowFeatures.HasPosition) return;   // 로그인 같은 작은 창은 원래 화면과 이어져 있어야 한다
                e.Handled = true;
                if (w.Out == null && w.Id != "card" && e.Uri.StartsWith("http")) { Send("webopen", e.Uri); return; }   // 새 창 링크는 색인을 하나 더 연다
                bool file = e.Uri.StartsWith("file:", StringComparison.OrdinalIgnoreCase);   // 사이트가 이 PC의 파일을 열게 하지 못한다
                if (Web.Good(e.Uri) && (!file || c.Source.StartsWith("file:", StringComparison.OrdinalIgnoreCase))) c.Navigate(e.Uri);
            };
            c.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) { if (Refused(e.Uri)) BeginInvoke((Action)delegate { Outward(w, "구글이 이 창에서의 로그인을 막았습니다."); }); };
            c.DocumentTitleChanged += delegate { Report(w); };
            c.SourceChanged += delegate { Report(w); };
            c.HistoryChanged += delegate { Report(w); };
            c.WindowCloseRequested += delegate { if (w.Out != null) w.Out.Close(); else if (w.Id != "card") Send("webend", w.Id); };
            c.ContainsFullScreenElementChanged += delegate { Wide(w, c.ContainsFullScreenElement); };
            Tint();
            Veil(w);
            c.Navigate(w.Home);
        }
        catch (ObjectDisposedException) { }        // 여는 사이에 닫았다
        catch (InvalidOperationException) { }
        catch (Exception x) { if (w.Open) Log("화면을 열지 못했습니다: " + x); }
    }

    void Outward(Web w, string why)
    {
        if (asked) return;
        asked = true;
        if (MessageBox.Show(w.Out != null ? (Form)w.Out : this, why + "\n\n브라우저로 열까요?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Away2(w);
    }

    /// <summary>보던 것을 기본 브라우저로 연다.</summary>
    void Away2(Web w)
    {
        string at = Live(w) && w.View.CoreWebView2.Source != "about:blank" ? w.View.CoreWebView2.Source : w.Home;
        Uri u;
        if (!Uri.TryCreate(at, UriKind.Absolute, out u)) return;
        if (Refused(at) || u.Host.StartsWith("accounts.")) u = new Uri(w.Home);   // 로그인 중간의 주소는 다른 브라우저에서 이어지지 않는다
        if (!u.IsFile) { OpenOutside(u.AbsoluteUri); return; }
        if (Web.Good(u.AbsoluteUri)) try { ProcessStartInfo p = new ProcessStartInfo(u.LocalPath); p.UseShellExecute = true; Process.Start(p); } catch (Exception x) { Log("파일을 열지 못했습니다: " + x.Message); }
    }

    void Wide(Web w, bool on)
    {
        if (w.Out == null) { Cinema(w, on); return; }
        w.Bar.Visible = !on;
        if (on && !w.Out.Spot.Full) { w.Out.Own = true; w.Out.Spot.Set(true); }
        if (!on && w.Out.Own) { w.Out.Own = false; w.Out.Spot.Set(false); }
        Cover();
    }

    /// <summary>읽거나 적는 중이 아닐 때만 새로 고친다.</summary>
    async void Again(Web w)
    {
        try { if (Live(w) && await w.View.CoreWebView2.ExecuteScriptAsync("(function(){var a=document.activeElement;return !document.querySelector('html:hover')&&!(a&&(a.isContentEditable||/^(INPUT|TEXTAREA)$/.test(a.tagName)))})()") == "true") w.View.Reload(); }
        catch (Exception) { }
    }

    void Do(string id, string act, string url)
    {
        Web w;
        if (!webs.TryGetValue(id ?? "", out w)) return;
        if (act == "browser") Away2(w);
        if (act == "window") { webs.Remove(id); PopOut(w); }
        if (!Live(w)) return;
        if (act == "go" && Web.Good(url)) { w.Home = url; w.View.CoreWebView2.Navigate(url); }
        if (act == "back" && w.View.CanGoBack) w.View.GoBack();
        if (act == "reload") w.View.Reload();
        if (act == "again") Again(w);
    }

    /// <summary>단독 창으로 연다. 같은 것이 이미 떠 있으면 그 창을 꺼낸다.</summary>
    void Alone(string url)
    {
        if (!Web.Good(url)) { Send("webbad", "win"); return; }
        foreach (ViewForm f in outs) if (f.Web.Home == url) { Native.Front(f.Handle); return; }
        Web w = new Web("win", url);
        w.Box.BackColor = Lanes[0].Deck.BackColor;
        PopOut(w);
    }

    void PopOut(Web w)
    {
        string place = "";
        try { place = File.ReadAllText(Path.Combine(Data, "window3.txt")).Trim(); } catch (Exception) { }
        ViewForm f = new ViewForm(this, w, place, outs.Count);
        w.Out = f;
        if (w.Bar.Controls.Count == 0)
        {
            Row(w.Bar, 5, 5, 62, 14, 14);
            AddButton(w.Bar, "←", "뒤로", delegate { if (Live(w) && w.View.CanGoBack) w.View.GoBack(); });
            AddButton(w.Bar, "↻", "새로고침", delegate { if (Live(w)) w.View.Reload(); });
            w.Where.Dock = DockStyle.Fill;
            w.Where.TextAlign = ContentAlignment.MiddleCenter;
            w.Where.AutoEllipsis = true;
            w.Bar.Controls.Add(w.Where);
            AddButton(w.Bar, "Home Desk 안으로", "Home Desk 안에서 보기", delegate { Inward(w); });
            AddButton(w.Bar, "브라우저로", "기본 브라우저로 열기", delegate { Away2(w); });
        }
        w.Bar.Height = (int)(34 * Native.Scale(this));
        w.Bar.Visible = true;
        w.Box.Controls.Add(w.Bar);
        if (w.View != null) w.View.BringToFront();
        w.Box.Dock = DockStyle.Fill;
        w.Box.Visible = true;
        f.Text = w.Place();
        w.Where.Text = w.Place();
        f.Controls.Add(w.Box);
        f.FormClosing += delegate { try { File.WriteAllText(Path.Combine(Data, "window3.txt"), f.Spot.Save()); } catch (Exception) { } };
        f.FormClosed += delegate { outs.Remove(f); if (!f.Kept) Drop(w); if (!closed) Cover(); };
        outs.Add(f);
        Paint2();
        f.Show();
        if (w.View == null && env != null) LoadWeb(w); else Report(w);
    }

    /// <summary>단독 창의 화면을 보던 그대로 Home Desk 안으로 옮긴다.</summary>
    int back1;
    void Inward(Web w)
    {
        ViewForm f = w.Out;
        if (f == null) return;
        f.Kept = true;
        w.Out = null;
        w.Id = "sw" + ++back1;
        w.Bar.Visible = false;
        w.Box.Visible = false;
        w.Box.Dock = DockStyle.None;
        w.Show = false;
        Controls.Add(w.Box);
        webs[w.Id] = w;
        f.Close();
        Dictionary<string, object> d = new Dictionary<string, object>();
        d["id"] = w.Id;
        d["url"] = w.Home;
        d["name"] = "";
        d["title"] = Live(w) ? w.View.CoreWebView2.DocumentTitle : "";
        d["place"] = w.Place();
        Send("webin", d);
        Native.Front(Handle);
        Report(w);
    }

    void Play(string id)
    {
        foreach (Site v in Videos)
        {
            bool on = v.Id == id;
            if (v.Open == on) continue;
            v.Open = on;
            if (!Live(v)) continue;
            v.View.CoreWebView2.IsMuted = !on;
            if (!on) Pause(v);
        }
    }

    // ── Threads 새로 고침 ──
    /// <summary>글을 읽거나 쓰는 중이 아닐 때만 새로 고쳐도 된다.</summary>
    const string Idle = "(function(){var a=document.activeElement,p=location.pathname;return /(^|\\.)threads\\.(com|net)$/.test(location.hostname)&&!/\\/(login|post)/.test(p)&&window.scrollY<600&&!document.querySelector('[role=dialog],html:hover')&&!(a&&(a.isContentEditable||/^(INPUT|TEXTAREA)$/.test(a.tagName)))})()";

    async void Refresh2()
    {
        Site t = Sites[0];
        if (every < 1 || (DateTime.Now - fresh).TotalSeconds < every || !t.Open || !Live(t) || cinema != null || WindowState == FormWindowState.Minimized) return;
        try
        {
            if (await t.View.CoreWebView2.ExecuteScriptAsync(Idle) != "true") return;   // 다음 차례에 다시 본다
            fresh = DateTime.Now;
            t.View.Reload();
        }
        catch (Exception) { }   // 넘어가는 중인 화면이면 다음 차례에 다시 본다
    }

    /// <summary>닫은 지 1분이 지난 사이트는 메모리에서 내린다. 다시 켜면 보던 주소를 새로 연다.</summary>
    void Unload()
    {
        foreach (Site[] all in new[] { Sites, Videos }) foreach (Site x in all)
        {
            if (x.Open || !Live(x)) { x.Left = DateTime.MaxValue; continue; }
            if (x.Left == DateTime.MaxValue) { x.Left = DateTime.Now; continue; }
            if ((DateTime.Now - x.Left).TotalSeconds < 60) continue;
            WebView2 old = x.View;
            string at = old.CoreWebView2.Source;
            x.Next = x.Owns(at) ? at : null;
            x.View = null;
            x.Left = DateTime.MaxValue;
            x.Box.Controls.Remove(old);
            old.Dispose();
        }
    }

    /// <summary>닫은 칸에서 영상이 계속 돌지 않게 멈춘다.</summary>
    static async void Pause(Site site)
    {
        try { await site.View.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('video').forEach(function(v){v.pause()})"); }
        catch (Exception) { }   // 넘어가는 중인 화면이면 멈출 영상도 없다
    }

    /// <summary>영상의 전체 화면 단추: 그 칸만 모니터 전체로 편다. 끝내면 원래 배치로 돌아온다.</summary>
    public void Cinema(Site site, bool on)
    {
        if (Extra != null && (on ? site.Away && Array.IndexOf(Sites, site) >= 0 : Extra.Movie == site)) { Movie(site, on); return; }
        if (on ? cinema != null : cinema != site) return;
        Land();
        if (Array.IndexOf(Videos, site) >= 0 || site is Web)
        {
            SuspendLayout();
            cinema = on ? site : null;
            if (on) foreach (Lane l in Lanes) l.Show(false);
            site.Box.Dock = on ? DockStyle.Fill : DockStyle.None;
            site.Box.BringToFront();
            ResumeLayout(true);
            if (on && !spot.Full) { ownFull = true; spot.Set(true); }
            if (on) return;
            if (ownFull) { ownFull = false; spot.Set(false); }
            Stack();
            Video();
            return;
        }
        Lane mine = Lanes[0].Deck == site.Box.Parent ? Lanes[0] : Lanes[1];
        applying = true;
        SuspendLayout();
        cinema = on ? site : null;
        Desk.Visible = !on && !wait.Visible;
        if (on) foreach (Site v in Videos) v.Box.Visible = false;
        foreach (Lane l in Lanes)
        {
            bool use = l.Deck.On.Count > 0;
            l.Grip.Visible = !on && use;
            if (l != mine) l.Deck.Visible = !on && use;
        }
        mine.Deck.Only = on ? site : null;
        mine.Deck.Dock = on ? DockStyle.Fill : mine.Left ? DockStyle.Left : DockStyle.Right;
        if (on) { mine.Deck.BringToFront(); mine.Deck.Arrange(); } else mine.Back();
        ResumeLayout(true);
        applying = false;
        if (on && !spot.Full) { ownFull = true; spot.Set(true); }
        if (!on)
        {
            if (ownFull) { ownFull = false; spot.Set(false); }
            Stack();
            Video();
        }
    }

    /// <summary>새 창에 있는 칸의 영상 전체 화면.</summary>
    void Movie(Site site, bool on)
    {
        if (on ? Extra.Movie != null : Extra.Movie != site) return;
        Extra.Movie = Extra.Deck.Only = on ? site : null;
        Extra.Deck.Arrange();
        if (on && !Extra.Spot.Full) { Extra.Own = true; Extra.Spot.Set(true); }
        if (on) return;
        if (Extra.Own) { Extra.Own = false; Extra.Spot.Set(false); }
        Stack();
    }

    /// <summary>옆 칸이 쓸 수 있는 가장 넓은 폭. 창의 60%까지, 넓은 창이면 Home Desk에 900을 남기고 모두.</summary>
    static int Most(int width, float k) { return Math.Max(width * 6 / 10, width - (int)(900 * k)); }

    void Fit()
    {
        if (cinema != null || applying || WindowState == FormWindowState.Minimized) return;
        applying = true;
        float k = Native.Scale(this);
        int most = Most(ClientSize.Width, k), slim = (int)(320 * k), line = Math.Max(5, (int)(6 * k));
        int[] w = new int[2], need = new int[2];
        bool both = Lit(Lanes[0]).Count > 0 && Lit(Lanes[1]).Count > 0;
        for (int i = 0; i < 2; i++)
        {
            Lane l = Lanes[i];
            int max = most - (both ? slim + line : 0);
            l.Cols = Deck.Cols(Lit(l).Count, mode, max, k);
            need[i] = l.Cols > 1 ? (int)(Deck.Need(l.Cols) * k) : slim;
            w[i] = Math.Max(need[i], Math.Min((int)((l.Cols > 2 ? l.More : l.Cols == 2 ? l.Two : l.One) * k), max));
        }
        int over = both ? w[0] + w[1] - most : 0;
        if (over > 0)   // 둘을 더해 너무 넓으면 여유가 있는 만큼씩 나눠 줄이고, 그래도 넓으면 반씩 쓴다
        {
            int a = w[0] - need[0], b = w[1] - need[1], cut = Math.Min(a, a + b > 0 ? (int)((long)over * a / (a + b)) : 0);
            w[0] -= cut;
            w[1] -= Math.Min(b, over - cut);
            if (w[0] + w[1] > most) for (int i = 0; i < 2; i++) { w[i] = Math.Max(slim, most / 2); need[i] = slim; }
        }
        for (int i = 0; i < 2; i++)
        {
            Lanes[i].Grip.Width = line;
            Lanes[i].Grip.MinSize = need[i];
            Lanes[i].Grip.MinExtra = (int)(420 * k);
            Lanes[i].Deck.Width = w[i];
        }
        applying = false;
    }

    async void Load2(Site site)
    {
        try
        {
            WebView2 t = new WebView2();
            site.View = t;
            t.Dock = DockStyle.Fill;
            t.DefaultBackgroundColor = site.Box.BackColor;   // 읽는 동안 하얗게 번쩍이지 않게
            site.Box.Controls.Add(t);
            t.BringToFront();
            t.KeyDown += OnKey;
            await t.EnsureCoreWebView2Async(env);
            CoreWebView2 c = t.CoreWebView2;
            c.Settings.IsWebMessageEnabled = false;
            c.Settings.AreHostObjectsAllowed = false;
            c.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e)
            {
                if (Login(site, e.Uri)) return;   // 로그인 창은 원래 화면과 이어져 있어야 끝까지 진행된다
                e.Handled = true;
                if (site.Owns(e.Uri)) c.Navigate(e.Uri); else OpenOutside(e.Uri);
            };
            c.NavigationCompleted += delegate { if (site == Sites[0]) fresh = DateTime.Now; };   // 다 열린 뒤부터 센다
            c.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e)
            {
                if (Refused(e.Uri)) BeginInvoke((Action)delegate { Offer(site); });
                if (e.Uri == "about:blank" || site.Owns(e.Uri)) return;
                e.Cancel = true;
                OpenOutside(e.Uri);
            };
            c.ContainsFullScreenElementChanged += delegate { Cinema(site, c.ContainsFullScreenElement); };
            Tint();
            Veil(site);
            c.IsMuted = !site.Open;
            c.Navigate(site.Next ?? site.Home);
            site.Next = null;
        }
        catch (Exception x) { Log(site.Name + " 칸을 열지 못했습니다: " + x); }
    }

    /// <summary>Claude·ChatGPT가 구글·애플·마이크로소프트 로그인을 위해 띄우는 작은 창인지.</summary>
    public static bool Login(Site site, string uri)
    {
        if (site.Id != "claude" && site.Id != "chatgpt" || !site.Owns(uri)) return false;
        string h = new Uri(uri).Host;
        return h.StartsWith("accounts.google.") || h == "appleid.apple.com" || h == "login.live.com" || h == "login.microsoftonline.com";
    }

    /// <summary>구글이 "안전하지 않은 브라우저"라며 로그인을 거절한 화면인지.</summary>
    public static bool Refused(string uri)
    {
        return uri.StartsWith("https://accounts.google.") && (uri.Contains("/rejected") || uri.Contains("disallowed_useragent"));
    }

    void Offer(Site site)
    {
        if (asked) return;
        asked = true;   // 켤 때마다 한 번만 묻는다
        if (MessageBox.Show(this, "구글이 이 창에서의 로그인을 막았습니다.\n\n이미 로그인되어 있는 크롬 창으로 나란히 열까요?", "Home Desk", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) Outside(site);
    }

    void Outside(Site site)
    {
        site.Open = false;
        Stack();
        Tell();
        if (Desk.CoreWebView2 != null) Desk.CoreWebView2.PostWebMessageAsJson("{\"outside\":\"" + site.Id + "\"}");
    }

    void Go(Site site, string url)
    {
        if (!site.Owns(url)) return;
        if (site.View != null && site.View.CoreWebView2 != null) site.View.CoreWebView2.Navigate(url); else site.Next = url;
    }

    void Paint2()
    {
        Color back = dark ? Color.FromArgb(31, 31, 34) : Color.White, ink = dark ? Color.FromArgb(238, 238, 240) : Color.FromArgb(31, 31, 35);
        Color line = dark ? Color.FromArgb(58, 58, 63) : Color.FromArgb(201, 201, 205);
        foreach (Lane l in Lanes) { l.Deck.Tone(back, line); l.Grip.BackColor = line; }
        wait.ForeColor = dark ? Color.Silver : Color.FromArgb(85, 86, 92);
        BackColor = dark ? Color.FromArgb(12, 12, 14) : Color.FromArgb(227, 227, 230);   // 화면 바탕과 같은 색
        Desk.DefaultBackgroundColor = BackColor;
        if (Extra != null) { Extra.BackColor = back; Extra.Deck.Tone(back, line); Native.DarkTitle(Extra.Handle, dark); }
        List<Site> bars = new List<Site>(Sites);
        foreach (Web w in webs.Values) bars.Add(w);
        foreach (ViewForm f in outs) { bars.Add(f.Web); f.BackColor = back; Native.DarkTitle(f.Handle, dark); }
        foreach (Site x in bars)
        {
            x.Bar.BackColor = x.Box.BackColor = back;
            foreach (Control b in x.Bar.Controls) { b.BackColor = back; b.ForeColor = ink; }
        }
        if (IsHandleCreated) Native.DarkTitle(Handle, dark);
        Tint();
    }

    void Tint()
    {
        // 기기 설정을 따르는 사이트도 같은 밝기로 맞춘다
        List<Site> every1 = Over();
        every1.AddRange(Sites);
        foreach (ViewForm f in outs) every1.Add(f.Web);
        foreach (Site x in every1) if (Live(x))
        {
            x.View.CoreWebView2.Profile.PreferredColorScheme = dark ? CoreWebView2PreferredColorScheme.Dark : CoreWebView2PreferredColorScheme.Light;
            if (x is Web) Deepen((Web)x);
        }
    }

    bool deep = true;   // 어두운 화면이 없는 사이트도 어둡게 그린다
    async void Deepen(Web w)
    {
        try
        {
            w.View.DefaultBackgroundColor = dark && deep ? Color.FromArgb(18, 18, 18) : Color.White;   // 바탕색을 적지 않은 사이트는 흰 종이를 바란다. 어둡게 그릴 때는 그 종이도 어두워야 번쩍이지 않는다
            await w.View.CoreWebView2.CallDevToolsProtocolMethodAsync("Emulation.setAutoDarkModeOverride", dark && deep ? "{\"enabled\":true}" : "{}");
        }
        catch (Exception) { }   // 여는 사이에 닫았거나, 옛 WebView2라 이 기능이 없다
    }

    void OnKey(object s, KeyEventArgs e)
    {
        if (e.KeyCode != Keys.F11) return;
        e.Handled = true;
        Control c = s as Control;
        if (Extra != null && c != null && c.FindForm() == Extra) { if (Extra.Movie == null) { Extra.Spot.Set(!Extra.Spot.Full); Cover(); } return; }
        ViewForm v = c == null ? null : c.FindForm() as ViewForm;
        if (v != null) { if (!v.Own) { v.Spot.Set(!v.Spot.Full); Cover(); } return; }
        if (cinema != null) return;   // 영상 전체 화면은 Esc로 끝낸다
        Full(!spot.Full);
    }

    /// <summary>모니터 전체를 덮는다. 작업 표시줄이 가려지므로 화면 아래에 막대를 대신 띄운다.</summary>
    public void Full(bool on)
    {
        if (cinema != null) return;
        ownFull = false;
        spot.Set(on);
        Cover();
        listed = "";
        windows.Enabled = on;
        if (Desk.CoreWebView2 != null) Desk.CoreWebView2.PostWebMessageAsJson(on ? "{\"full\":true}" : "{\"full\":false}");
        if (on) SendWindows();
    }

    bool closed;
    void Cover()
    {
        if (closed) return;
        List<string> on = new List<string>();
        if (spot.Full && WindowState != FormWindowState.Minimized) on.Add(Screen.FromControl(this).DeviceName);
        if (Extra != null && Extra.Visible && Extra.Spot.Full && Extra.WindowState != FormWindowState.Minimized) on.Add(Screen.FromControl(Extra).DeviceName);
        foreach (ViewForm f in outs) if (f.Visible && f.Spot.Full && f.WindowState != FormWindowState.Minimized) on.Add(Screen.FromControl(f).DeviceName);
        Taskbar.Hide(on.ToArray());
    }

    void SendWindows()
    {
        if (WindowState == FormWindowState.Minimized || Desk.CoreWebView2 == null) return;
        try
        {
            string now = Shell.List(Handle);
            if (now == listed) return;
            listed = now;
            Desk.CoreWebView2.PostWebMessageAsJson("{\"wins\":" + now + "}");
        }
        catch (Exception x) { windows.Stop(); Log("창 목록을 읽지 못했습니다: " + x.Message); }
    }

    // ── 시작 ──
    async void Start()
    {
        try
        {
            Fit();
            if (!await Task.Run((Func<bool>)EnsureServer)) throw new Exception("서버가 켜지지 않았습니다. data\\server.log를 확인해 주세요.");
            CoreWebView2EnvironmentOptions o = new CoreWebView2EnvironmentOptions();
            o.Language = "ko";
            env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Data, "webview"), o);
            await Desk.EnsureCoreWebView2Async(env);
            CoreWebView2 c = Desk.CoreWebView2;
            c.Settings.AreHostObjectsAllowed = false;
            c.Settings.IsStatusBarEnabled = false;
            c.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; OpenOutside(e.Uri); };
            c.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) { if (!e.Uri.StartsWith(Home) && e.Uri != "about:blank") e.Cancel = true; };
            c.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e)
            {
                if (e.Uri.StartsWith(Home) && e.PermissionKind == CoreWebView2PermissionKind.Notifications) e.State = CoreWebView2PermissionState.Allow;
            };
            c.WebMessageReceived += delegate(object s, CoreWebView2WebMessageReceivedEventArgs e) { if (e.Source.StartsWith(Home)) Receive(e.WebMessageAsJson); };
            c.NavigationCompleted += async delegate(object s, CoreWebView2NavigationCompletedEventArgs e)
            {
                if (e.IsSuccess) { retry = 0; Desk.Visible = true; wait.Visible = false; return; }
                if (e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled || ++retry > 5) return;
                await Task.Delay(1000);
                await Task.Run((Func<bool>)EnsureServer);
                c.Navigate(Home);
            };
            c.ProcessFailed += delegate(object s, CoreWebView2ProcessFailedEventArgs e)
            {
                Log("화면 오류: " + e.ProcessFailedKind);
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) BeginInvoke((Action)delegate { c.Reload(); });
            };
            c.Navigate(Home);
        }
        catch (Exception x)
        {
            Log("시작 오류: " + x);
            string why = x is WebView2RuntimeNotFoundException ? "이 PC에 엣지 화면 구성 요소(WebView2)가 없습니다." : x.Message;
            MessageBox.Show(this, why + "\n\n이번에는 크롬이나 엣지 창으로 엽니다.", "Home Desk", MessageBoxButtons.OK, MessageBoxIcon.Information);
            RunServer("--auto-exit --open-browser");
            Close();
        }
    }

    static bool Ping()
    {
        try
        {
            HttpWebRequest r = (HttpWebRequest)WebRequest.Create(Home + "api/ping");
            r.Proxy = null;
            r.Timeout = 2000;
            using (WebResponse a = r.GetResponse())
            using (StreamReader t = new StreamReader(a.GetResponseStream())) return t.ReadToEnd().Contains("HomeDesk");
        }
        catch (Exception) { return false; }
    }

    static void RunServer(string args)
    {
        ProcessStartInfo p = new ProcessStartInfo(Path.Combine(Root, ".venv", "Scripts", "pythonw.exe"), "\"" + Path.Combine(Root, "server.py") + "\" " + args);
        p.UseShellExecute = false;
        p.WorkingDirectory = Root;
        Process.Start(p);
    }

    static bool EnsureServer()
    {
        if (Ping()) return true;
        RunServer("--auto-exit --watch-pid " + Process.GetCurrentProcess().Id);
        for (int i = 0; i < 60; i++) { Thread.Sleep(250); if (Ping()) return true; }
        return false;
    }

    // ── Home Desk 화면과 주고받기 ──
    public void Receive(string json)
    {
        Dictionary<string, object> m;
        try { m = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json); } catch (Exception) { return; }
        if (m == null) return;
        object v;
        string op = m.TryGetValue("op", out v) ? v as string : null;
        if (op == "slid")
        {
            object n;
            if (!m.TryGetValue("n", out n) || !(n is int)) Later(still);   // 새로 그렸다는 답
            else if ((int)n == slideN && go != null) { seats = m.TryGetValue("seats", out v) ? v as System.Collections.IList : null; go(); }
        }
        if (op == "theme") { dark = m.TryGetValue("dark", out v) && v is bool && (bool)v; if (m.TryGetValue("deep", out v) && v is bool) deep = (bool)v; Paint2(); try { File.WriteAllText(Path.Combine(Data, "look.txt"), dark ? "dark" : "light"); } catch (Exception) { } }
        if (op == "offline") Task.Run((Func<bool>)EnsureServer);
        if (op == "name" && m.TryGetValue("text", out v) && v is string && ((string)v).Trim() != "") { Text = ((string)v).Trim(); if (Extra != null) Extra.Text = SideForm.Title(Text); Send("app", Assembly.GetExecutingAssembly().GetName().Version.ToString(3)); Span(); }
        if (op == "web-clear") { foreach (Web w0 in new List<Web>(webs.Values)) Drop(w0); webs.Clear(); }   // 화면을 새로 읽었다
        if (op == "web-do") Do(m.TryGetValue("id", out v) ? v as string : null, m.TryGetValue("act", out v) ? v as string : null, m.TryGetValue("url", out v) ? v as string : null);
        if (op == "web-win") Alone(m.TryGetValue("url", out v) ? v as string : null);
        if (op == "spot")
        {
            object from, much;
            if (m.TryGetValue("lock", out from) && from is bool) Lock((bool)from);
            else if (m.TryGetValue("left", out from) && m.TryGetValue("width", out much)) Place(Convert.ToDouble(from), Convert.ToDouble(much));
            else { Hold(); Where(); }
        }
        if (op == "full") Full(m.TryGetValue("on", out v) && v is bool && (bool)v);
        if (op == "close-app") BeginInvoke((Action)Close);
        if (op == "shell" && m.TryGetValue("name", out v))
        {
            raiser.Begin();   // 설정 창도 Home Desk 앞으로 나오게 한다
            try { Shell.Do(v as string); } catch (Exception x) { Log("실행하지 못했습니다: " + x.Message); }
        }
        long hwnd;
        if (op == "win" && m.TryGetValue("id", out v) && long.TryParse(v as string, out hwnd))
        {
            bool end = m.TryGetValue("end", out v) && v is bool && (bool)v;
            try { if (end) Shell.Close(new IntPtr(hwnd)); else Native.Front(new IntPtr(hwnd)); } catch (Exception) { }
        }
        if (op == "launching") raiser.Begin();
        if (op == "launched")
        {
            System.Collections.IEnumerable exe = m.TryGetValue("exe", out v) && !(v is string) ? v as System.Collections.IEnumerable : null;
            List<string> names = new List<string>();
            if (exe != null) foreach (object n in exe) names.Add(n as string);
            raiser.Name(names);
        }
        if (op == "video-back") foreach (Site x in Videos) if (x.Open && Live(x) && x.View.CanGoBack) x.View.GoBack();
        if (op == "video" || op == "web")
        {
            int[] n = new int[4];
            for (int i = 0; i < 4; i++) if (!m.TryGetValue("xywh".Substring(i, 1), out v) || !(v is int)) return; else n[i] = (int)v;
            Rectangle spot1 = new Rectangle(n[0], n[1], Math.Max(0, n[2]), Math.Max(0, n[3]));
            if (op == "web")
            {
                string id = m.TryGetValue("id", out v) ? v as string : null, url1 = m.TryGetValue("url", out v) ? v as string : null;
                Put(id, url1, spot1, m.TryGetValue("show", out v) && v is bool && (bool)v);
                return;
            }
            area = spot1;
            showing = m.TryGetValue("show", out v) && v is bool && (bool)v;
            Play(m.TryGetValue("site", out v) ? v as string : "");
            Video();
        }
        if (op != "threads") return;
        if (m.TryGetValue("every", out v) && v is int) every = Math.Max(0, (int)v);
        if (m.TryGetValue("width", out v) && v is int) Lanes[0].One = Limit((int)v);
        if (m.TryGetValue("wide", out v) && v is int) Lanes[0].Two = Deck.Keep((int)v, Deck.Pair, 2400);
        if (m.TryGetValue("broad", out v) && v is int) Lanes[0].More = Deck.Keep((int)v, Deck.Pair, 3600);
        int[] own = Ints(m, "left", 5);   // 왼쪽 칸의 폭 셋과 2열의 나눔 둘
        if (own != null)
        {
            Lanes[1].One = Limit(own[0]); Lanes[1].Two = Deck.Keep(own[1], Deck.Pair, 2400); Lanes[1].More = Deck.Keep(own[2], Deck.Pair, 3600);
            Lanes[1].Deck.Col = Deck.Keep(own[3], 10, 90); Lanes[1].Deck.Row = Deck.Keep(own[4], 10, 90);
        }
        Dictionary<string, object> w = m.TryGetValue("shares", out v) ? v as Dictionary<string, object> : null;
        if (w != null) foreach (Site x in Sites) if (w.TryGetValue(x.Id, out v) && v is int) x.Share = Math.Max(15, Math.Min(85, (int)v));
        int[] cut = Cuts(m);
        if (cut != null)
        {
            Lanes[0].Deck.Col = cut[0]; Lanes[0].Deck.Row = cut[1]; col2 = cut[2]; row2 = cut[3];
            if (Extra != null) { Extra.Deck.Col = col2; Extra.Deck.Row = row2; }
        }
        Site to = m.TryGetValue("pane", out v) ? Find(v as string) : null;
        string url = m.TryGetValue("url", out v) ? v as string : null;
        HashSet<string> on = Ids(m, "open"), away = Ids(m, "away"), lefts = Ids(m, "lefts");
        int a = m.TryGetValue("layout", out v) ? Array.IndexOf(Deck.Modes, v as string) : -1, b = m.TryGetValue("layout2", out v) ? Array.IndexOf(Deck.Modes, v as string) : -1;
        Action change = delegate
        {
            foreach (Site x in Sites)
            {
                if (on != null) x.Open = on.Contains(x.Id);
                if (away != null) x.Away = away.Contains(x.Id);
                if (lefts != null) x.Left2 = lefts.Contains(x.Id);
            }
            if (a >= 0) mode = a;
            if (b >= 0) mode2 = b;
        };
        bool ok = true;
        if (m.TryGetValue("ask", out v) && v is bool && (bool)v) ok = Try(change);   // 사용자가 방금 고른 것만 막는다. 켤 때는 들어가는 만큼 맞춰 놓는다
        else { change(); Stack(); }
        ready = true;
        if (ok && to != null && url != null) { fresh = DateTime.Now; Go(to, url); }
    }

    static HashSet<string> Ids(Dictionary<string, object> m, string key)
    {
        object v;
        System.Collections.IEnumerable all = m.TryGetValue(key, out v) && !(v is string) ? v as System.Collections.IEnumerable : null;
        if (all == null) return null;
        HashSet<string> ids = new HashSet<string>();
        foreach (object x in all) if (x is string) ids.Add((string)x);
        return ids;
    }

    /// <summary>좌우 2열의 나눔(%): 본창 세로선, 본창 가로선, 새 창 세로선, 새 창 가로선.</summary>
    static int[] Cuts(Dictionary<string, object> m)
    {
        int[] n = Ints(m, "cuts", 4);
        if (n != null) for (int i = 0; i < 4; i++) n[i] = Deck.Keep(n[i], 10, 90);
        return n;
    }

    static int[] Ints(Dictionary<string, object> m, string key, int count)
    {
        object v;
        System.Collections.IList all = m.TryGetValue(key, out v) ? v as System.Collections.IList : null;
        if (all == null || all.Count != count) return null;
        int[] n = new int[count];
        for (int i = 0; i < count; i++) if (!(all[i] is int)) return null; else n[i] = (int)all[i];
        return n;
    }

    void Tell()
    {
        if (Extra != null) { col2 = Extra.Deck.Col; row2 = Extra.Deck.Row; }
        if (Desk.CoreWebView2 == null) return;
        string on = "", away = "", lefts = "", shares = "";
        foreach (Site x in Sites)
        {
            if (x.Open) on += (on == "" ? "" : ",") + "\"" + x.Id + "\"";
            if (x.Left2) lefts += (lefts == "" ? "" : ",") + "\"" + x.Id + "\"";
            if (x.Away) away += (away == "" ? "" : ",") + "\"" + x.Id + "\"";
            shares += (shares == "" ? "" : ",") + "\"" + x.Id + "\":" + x.Share;
        }
        Desk.CoreWebView2.PostWebMessageAsJson("{\"threads\":{\"open\":[" + on + "],\"lefts\":[" + lefts + "],\"away\":[" + away + "],\"layout\":\"" + Deck.Modes[mode] + "\",\"layout2\":\"" + Deck.Modes[mode2]
            + "\",\"width\":" + Lanes[0].One + ",\"wide\":" + Lanes[0].Two + ",\"broad\":" + Lanes[0].More + ",\"left\":[" + Lanes[1].One + "," + Lanes[1].Two + "," + Lanes[1].More + "," + Lanes[1].Deck.Col + "," + Lanes[1].Deck.Row + "],\"cuts\":[" + Lanes[0].Deck.Col + "," + Lanes[0].Deck.Row + "," + col2 + "," + row2 + "],\"shares\":{" + shares + "}}}");
    }

    static void OpenOutside(string uri)
    {
        Uri u;
        if (!Uri.TryCreate(uri, UriKind.Absolute, out u) || (u.Scheme != "http" && u.Scheme != "https")) return;
        try { ProcessStartInfo p = new ProcessStartInfo(u.AbsoluteUri); p.UseShellExecute = true; Process.Start(p); }
        catch (Exception x) { Log("브라우저를 열지 못했습니다: " + x.Message); }
    }

    // ── 창 자리 기억 ──
    void LoadBounds()
    {
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1600, 950);
        WindowState = FormWindowState.Maximized;
        try { Spot.Load(this, File.ReadAllText(Path.Combine(Data, "window.txt")).Trim()); }
        catch (Exception) { }   // 처음 켰으면 기본 자리로 연다
        LoadLock();
    }

    void SaveBounds()
    {
        try
        {
            Directory.CreateDirectory(Data);
            File.WriteAllText(Path.Combine(Data, "window.txt"), spot.Save());
            if (Extra != null) File.WriteAllText(Path.Combine(Data, "window2.txt"), Extra.Spot.Save());
        }
        catch (Exception x) { Log("창 자리를 저장하지 못했습니다: " + x.Message); }
    }

    static void Log(string s)
    {
        try { Directory.CreateDirectory(Data); File.AppendAllText(Path.Combine(Data, "app.log"), DateTime.Now.ToString("s") + " " + s + Environment.NewLine); } catch (Exception) { }
    }
}

static class Program
{
    [STAThread]
    static void Main()
    {
        bool first;
        using (Mutex m = new Mutex(true, "Local\\HomeDeskApp", out first))
        {
            if (!first)
            {
                Process me = Process.GetCurrentProcess();
                foreach (Process p in Process.GetProcessesByName(me.ProcessName))
                {
                    if (p.Id == me.Id) continue;
                    List<Win> all = Raiser.Windows(false);   // 맨 앞의 것부터이므로 거꾸로 꺼내야 앞뒤가 그대로다
                    for (int i = all.Count - 1; i >= 0; i--) if (all[i].Pid == p.Id) Native.Front(all[i].Id);
                }
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            AppDomain.CurrentDomain.UnhandledException += delegate { Taskbar.Restore(); };
            Taskbar.Restore();
            try { Application.Run(new DeskForm()); } finally { Taskbar.Restore(); }
        }
    }
}
