"""PC 자원 사용량. 전체 CPU·메모리와 Home Desk(독립 창·화면 구성 요소·서버)가 쓰는 몫을 읽는다."""
import os, sys, threading, time, traceback

_lock = threading.Lock()
_last = {"at": 0, "out": {}, "all": None, "mine": {}, "bad": False}

PARTS = ("homedesk.exe", "msedgewebview2.exe", "python.exe", "pythonw.exe")


def family(rows, me):
    """(번호, 부모, 이름) 목록에서 Home Desk 창과 이 서버, 그 아래의 화면 구성 요소를 고른다. 즐겨찾기에서 켠 프로그램은 세지 않는다."""
    mine = {p for p, _, n in rows if n.lower() == "homedesk.exe"} | {me}
    while True:
        more = {p for p, up, n in rows if up in mine and p not in mine and n.lower() in PARTS}
        if not more:
            return mine
        mine |= more


class Win:
    def __init__(self):
        import ctypes as C
        from ctypes import wintypes as W
        self.C = C
        k = self.k = C.WinDLL("kernel32", use_last_error=True)

        class Mem(C.Structure):
            _fields_ = [("size", W.DWORD), ("load", W.DWORD)] + [(n, C.c_ulonglong) for n in ("total", "free", "pt", "pf", "vt", "vf", "ve")]

        class Entry(C.Structure):
            _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD), ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                        ("parent", W.DWORD), ("pri", C.c_long), ("flags", W.DWORD), ("name", W.WCHAR * 260)]

        class Count(C.Structure):
            _fields_ = [("size", W.DWORD), ("faults", W.DWORD)] + [(n, C.c_size_t) for n in ("peak", "work", "a", "b", "c", "d", "page", "ppage", "private", "own")] + [("shared", C.c_ulonglong)]
        self.Mem, self.Entry, self.Count, self.FT = Mem, Entry, Count, W.FILETIME
        P, H = C.POINTER, W.HANDLE
        for f, args, res in ((k.GetSystemTimes, [P(W.FILETIME)] * 3, W.BOOL), (k.GlobalMemoryStatusEx, [P(Mem)], W.BOOL), (k.CreateToolhelp32Snapshot, [W.DWORD, W.DWORD], H),
                             (k.Process32FirstW, [H, P(Entry)], W.BOOL), (k.Process32NextW, [H, P(Entry)], W.BOOL), (k.OpenProcess, [W.DWORD, W.BOOL, W.DWORD], H),
                             (k.GetProcessTimes, [H] + [P(W.FILETIME)] * 4, W.BOOL), (k.K32GetProcessMemoryInfo, [H, P(Count), W.DWORD], W.BOOL), (k.CloseHandle, [H], W.BOOL)):
            f.argtypes, f.restype = args, res

    @staticmethod
    def _n(t):
        return (t.dwHighDateTime << 32) + t.dwLowDateTime

    def times(self):
        """(일한 시간, 전체 시간). 커널 시간에는 쉬는 시간이 들어 있다."""
        i, k, u = self.FT(), self.FT(), self.FT()
        if not self.k.GetSystemTimes(i, k, u):
            raise OSError("GetSystemTimes")
        idle, total = self._n(i), self._n(k) + self._n(u)
        return total - idle, total

    def memory(self):
        m = self.Mem()
        m.size = self.C.sizeof(m)
        if not self.k.GlobalMemoryStatusEx(m):
            raise OSError("GlobalMemoryStatusEx")
        return m.total - m.free, m.total

    def rows(self):
        s, out = self.k.CreateToolhelp32Snapshot(2, 0), []
        if s in (None, self.C.c_void_p(-1).value):
            return out
        try:
            e = self.Entry()
            e.size = self.C.sizeof(e)
            ok = self.k.Process32FirstW(s, e)
            while ok:
                out.append((e.pid, e.parent, e.name))
                ok = self.k.Process32NextW(s, e)
        finally:
            self.k.CloseHandle(s)
        return out

    def process(self, pid):
        """(CPU 시간, 혼자 차지한 메모리)"""
        h = self.k.OpenProcess(0x1000, False, pid)
        if not h:
            return None
        try:
            a, b, k, u, c = self.FT(), self.FT(), self.FT(), self.FT(), self.Count()
            c.size = self.C.sizeof(c)
            if not self.k.GetProcessTimes(h, a, b, k, u):
                return None
            if not self.k.K32GetProcessMemoryInfo(h, c, c.size):
                c.size = self.C.sizeof(c) - 16  # 예전 Windows에는 마지막 두 값이 없다
                if not self.k.K32GetProcessMemoryInfo(h, c, c.size):
                    return None
            # own은 작업 관리자에 나오는 값(지금 실제로 차지한 메모리). private에는 잡아만 둔 몫도 들어 있어 더 크다
            return self._n(k) + self._n(u), c.own or c.private
        finally:
            self.k.CloseHandle(h)


_win = None


def measure(w, me=None):
    """지난번과의 차이로 CPU %를 낸다. 처음 부르면 CPU는 아직 모른다."""
    busy, total = w.times()
    used, size = w.memory()
    now = {p: x for p in family(w.rows(), me or os.getpid()) for x in [w.process(p)] if x}
    out = {"mem": {"used": used, "total": size}, "mine": {"mem": sum(x[1] for x in now.values()), "cpu": None}, "cpu": None}
    if _last["all"] and total > _last["all"][1]:
        span = total - _last["all"][1]
        out["cpu"] = round(max(0, min(100, (busy - _last["all"][0]) / span * 100)), 1)
        out["mine"]["cpu"] = round(max(0, min(100, sum(max(0, x[0] - _last["mine"][p]) for p, x in now.items() if p in _last["mine"]) / span * 100)), 1)
    _last["all"], _last["mine"] = (busy, total), {p: x[0] for p, x in now.items()}
    return out


def usage():
    global _win
    with _lock:
        if sys.platform not in ("win32", "darwin") or _last["bad"]:
            return {}
        if time.monotonic() - _last["at"] < 2:
            return _last["out"]
        try:
            if not _win:
                if sys.platform == "darwin":
                    from .mac import Mac as Win_
                else:
                    Win_ = Win
                _win = Win_()
            _last["out"] = measure(_win)
            _last["at"] = time.monotonic()
        except Exception:
            traceback.print_exc()
            _last["bad"] = True  # 같은 오류를 몇 초마다 적지 않는다
            return {}
        return _last["out"]
