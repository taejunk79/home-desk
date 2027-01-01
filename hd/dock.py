"""Home Desk 창과 Threads·Gemini 창을 겹치지 않게 나란히 놓는다. Threads를 닫으면 Home Desk를 다시 크게 편다."""
import sys, threading, time

KINDS = ("Chrome_WidgetWin_1", "WindowsForms10.")  # 크롬·엣지 창, Home Desk 독립 창
_now = {"id": 0}
_lock = threading.Lock()


def split(work, side, width):
    """작업 표시줄을 뺀 영역을 (Home Desk, Threads) 두 칸으로 나눈다. 값은 왼쪽, 위, 오른쪽, 아래."""
    a, b, c, d = work
    w = max(320, min(width, (c - a) * 45 // 100))
    return ((a + w, b, c, d), (a, b, a + w, d)) if side == "left" else ((a, b, c - w, d), (c - w, b, c, d))


class Win:
    """Windows 창 함수. 시험에서는 가짜로 바꿔 끼운다."""

    def __init__(self):
        import ctypes as C
        from ctypes import wintypes as W
        self.C, self.W = C, W
        u = self.u = C.WinDLL("user32", use_last_error=True)
        self.dwm = C.WinDLL("dwmapi")
        H, P = W.HWND, C.POINTER(W.RECT)
        self.PROC = C.WINFUNCTYPE(W.BOOL, H, W.LPARAM)

        class MI(C.Structure):
            _fields_ = [("size", W.DWORD), ("mon", W.RECT), ("work", W.RECT), ("flags", W.DWORD)]
        self.MI = MI
        for f, args, res in ((u.EnumWindows, [self.PROC, W.LPARAM], W.BOOL), (u.IsWindowVisible, [H], W.BOOL), (u.IsWindow, [H], W.BOOL), (u.IsIconic, [H], W.BOOL),
                             (u.GetWindowTextW, [H, W.LPWSTR, C.c_int], C.c_int), (u.GetClassNameW, [H, W.LPWSTR, C.c_int], C.c_int), (u.GetWindowRect, [H, P], W.BOOL),
                             (u.ShowWindow, [H, C.c_int], W.BOOL), (u.SetWindowPos, [H, H, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT], W.BOOL),
                             (u.MonitorFromWindow, [H, W.DWORD], W.HMONITOR), (u.GetMonitorInfoW, [W.HMONITOR, C.POINTER(MI)], W.BOOL), (u.GetDpiForWindow, [H], W.UINT),
                             (u.SetThreadDpiAwarenessContext, [C.c_void_p], C.c_void_p), (self.dwm.DwmGetWindowAttribute, [H, W.DWORD, C.c_void_p, W.DWORD], C.c_long)):
            f.argtypes, f.restype = args, res

    def ready(self):
        self.u.SetThreadDpiAwarenessContext(self.C.c_void_p(-4))  # 화면 배율이 달라도 실제 픽셀로 계산한다

    def windows(self):
        """보이는 크롬·엣지 창을 맨 앞의 것부터 (번호, 제목)으로."""
        out = []

        def each(h, _):
            if self.u.IsWindowVisible(h):
                b = self.C.create_unicode_buffer(512)
                self.u.GetClassNameW(h, b, 512)
                if b.value.startswith(KINDS) and self.u.GetWindowTextW(h, b, 512):
                    out.append((h, b.value))
            return True
        self.u.EnumWindows(self.PROC(each), 0)
        return out

    def alive(self, h):
        return bool(self.u.IsWindow(h))

    def minimized(self, h):
        return bool(self.u.IsIconic(h))

    def work(self, h):
        m = self.MI()
        m.size = self.C.sizeof(m)
        self.u.GetMonitorInfoW(self.u.MonitorFromWindow(h, 2), self.C.byref(m))
        r = m.work
        return r.left, r.top, r.right, r.bottom

    def scale(self, h):
        return (self.u.GetDpiForWindow(h) or 96) / 96

    def _rects(self, h):
        o, i = self.W.RECT(), self.W.RECT()
        self.u.GetWindowRect(h, self.C.byref(o))
        if self.dwm.DwmGetWindowAttribute(h, 9, self.C.byref(i), self.C.sizeof(i)):
            i = o
        return (o.left, o.top, o.right, o.bottom), (i.left, i.top, i.right, i.bottom)

    def bounds(self, h):
        """눈에 보이는 창 테두리(그림자 여백 제외)."""
        return self._rects(h)[1]

    def place(self, h, r):
        self.u.ShowWindow(h, 9)
        o, i = self._rects(h)
        a, b, c, d = (r[k] + o[k] - i[k] for k in range(4))  # 보이지 않는 그림자 여백만큼 넓힌다
        self.u.SetWindowPos(h, None, a, b, c - a, d - b, 0x14)

    def maximize(self, h):
        self.u.ShowWindow(h, 3)


def _find(win, test):
    return next((h for h, t in win.windows() if test(t.lower())), None)


def arrange(win, side, job, sleep=time.sleep, tries=40, site="threads", width=480, me="Home Desk"):
    """고른 사이트의 창이 뜰 때까지 기다렸다가 나란히 놓고, 닫히는지 지켜본다."""
    win.ready()
    th = None
    for _ in range(tries):
        th = _find(win, lambda t: site in t and not t.startswith(me.lower()))
        if th:
            break
        sleep(.25)
    home = _find(win, lambda t: t.startswith(me.lower()))
    if not th or not home:
        print("나란히 놓을 창을 찾지 못했습니다:", site, bool(th), "Home Desk", bool(home))
        return False
    work = win.work(home)
    for _ in range(2):  # 다른 모니터에서 옮겨 오면 배율이 바뀌므로 한 번 더 맞춘다
        win.place(th, split(work, side, int(width * win.scale(home)))[1])
        sleep(.15)
    a, _, c, _ = win.bounds(th)
    got = c - a  # 브라우저가 정한 최소 폭보다 좁아지지 않으므로 실제 폭을 다시 잰다
    hr, tr = split(work, side, got)
    win.place(th, tr)
    win.place(home, hr)
    sleep(.15)
    put = win.bounds(home)
    while _now["id"] == job and win.alive(home):
        if not win.alive(th):
            if not win.minimized(home) and win.bounds(home) == put:  # 그사이 직접 옮겼으면 건드리지 않는다
                win.maximize(home)
            break
        sleep(1)
    return True


def start(side, site="threads", width=480, me="Home Desk"):
    if sys.platform != "win32":
        return
    with _lock:
        _now["id"] += 1
        job = _now["id"]

    def go():
        try:
            arrange(Win(), side, job, site=site, width=width, me=me)
        except Exception as e:
            print("창을 나란히 놓지 못했습니다:", type(e).__name__, e)
    threading.Thread(target=go, daemon=True).start()
