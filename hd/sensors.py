"""GPU 사용률·온도와 CPU 온도. 관리자 권한이 필요한 방법은 쓰지 않는다.
GPU: 엔비디아 드라이버(nvml) → Windows 성능 기록과 그래픽 정보 → LibreHardwareMonitor.
CPU 온도: Windows가 일반 프로그램에 알려 주지 않아 LibreHardwareMonitor가 켜져 있을 때만 읽는다."""
import json, os, re, socket, sys, threading, time, traceback, urllib.request

LHM_PORT = 8085


# ── LibreHardwareMonitor ──
def _num(v):
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v or ""))
    return float(m[0].replace(",", ".")) if m else None


def read_lhm(tree):
    """data.json에서 CPU 온도와 GPU 사용률·온도를 찾는다."""
    temps, gpus = [], {}

    def walk(n, hw):
        sid, kids = str(n.get("SensorId") or ""), n.get("Children") or []
        pic = str(n.get("ImageURL") or "").lower()
        if re.search(r"cpu\.png|intel\.png|amd\.png|nvidia\.png|ati\.png|gpu", pic) and kids and not sid:
            hw = (str(n.get("Text") or ""), pic)
        v = _num(n.get("Value"))
        if sid and v is not None and re.match(r"/(?:intel|amd)?cpu/", sid) and "/temperature/" in sid and 0 < v < 130:
            temps.append((str(n.get("Text") or ""), v))
        g = re.match(r"/gpu[-\w]*/\w+", sid)
        if g and v is not None:
            d = gpus.setdefault(g[0], {"name": hw[0] if hw else "GPU", "load": None, "temp": None, "mem": None})
            name = str(n.get("Text") or "")
            if "/load/" in sid and re.search(r"GPU Core|D3D 3D", name) and d["load"] is None:
                d["load"] = v
            if "/temperature/" in sid and name == "GPU Core":
                d["temp"] = v
        for k in kids:
            walk(k, hw)
    walk(tree, None)
    cpu = None
    for pat in (r"^CPU Package", r"Tctl|Tdie", r"^(?:CPU )?Package", r"^Core Max", r"^Core Average", r"^(?!.*Distance)"):
        hit = [v for t, v in temps if re.search(pat, t)]
        if hit:
            cpu = max(hit)
            break
    best = max(gpus.values(), key=lambda d: (d["temp"] is not None, d["load"] or 0), default=None)
    return {"cpu": cpu, "gpu": best}


_hosts = ["127.0.0.1"]


def _lhm():
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if len(_hosts) == 1:
        try:
            _hosts.extend(sorted({a for a in socket.gethostbyname_ex(socket.gethostname())[2] if a != "127.0.0.1"})[:3])  # 이 PC의 주소만 본다
        except OSError:
            pass
    for h in list(_hosts):
        try:
            with op.open("http://%s:%d/data.json" % (h, LHM_PORT), timeout=2) as r:
                d = read_lhm(json.loads(r.read(5_000_000)))
            _hosts.remove(h)
            _hosts.insert(0, h)
            return d
        except (OSError, ValueError, AttributeError):
            continue
    return None


# ── 엔비디아 ──
class Nvidia:
    def __init__(self):
        import ctypes as C
        self.C = C
        for p in ("nvml.dll", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll"):
            try:
                self.n = C.WinDLL(p)
                break
            except OSError:
                continue
        else:
            raise LookupError("nvml 없음")
        if self.n.nvmlInit_v2():
            raise LookupError("nvml 시작 실패")
        k, self.dev = C.c_uint(), []
        self.n.nvmlDeviceGetCount_v2(C.byref(k))
        for i in range(k.value):
            h = C.c_void_p()
            if not self.n.nvmlDeviceGetHandleByIndex_v2(C.c_uint(i), C.byref(h)):
                self.dev.append(h)
        if not self.dev:
            raise LookupError("nvml 장치 없음")

    def read(self):
        C, out = self.C, []
        for h in self.dev:
            use, t, mem, name = (C.c_uint * 2)(), C.c_uint(), (C.c_ulonglong * 3)(), C.create_string_buffer(96)
            self.n.nvmlDeviceGetName(h, name, C.c_uint(96))
            ok = self.n.nvmlDeviceGetUtilizationRates(h, C.byref(use)) == 0
            warm = self.n.nvmlDeviceGetTemperature(h, C.c_uint(0), C.byref(t)) == 0
            full = self.n.nvmlDeviceGetMemoryInfo(h, C.byref(mem)) == 0
            out.append({"name": name.value.decode("utf-8", "replace"), "load": use[0] if ok else None, "temp": t.value if warm else None,
                        "mem": {"used": mem[2], "total": mem[0]} if full else None})
        return max(out, key=lambda d: (d["mem"] or {}).get("total", 0))


# ── 그 밖의 그래픽카드 ──
def busiest(rows):
    """(이름, %)에서 엔진마다 더한 값 가운데 가장 큰 것. 작업 관리자와 같은 방식이다."""
    sums = {}
    for name, v in rows:
        m = re.search(r"luid_\w+?_phys_\d+_eng_\d+", name)
        if m and v is not None:
            sums[m[0]] = sums.get(m[0], 0) + v
    return round(min(100, max(sums.values())), 1) if sums else None


class Counters:
    """Windows 성능 기록의 GPU 사용률. 회사를 가리지 않고, 관리자 권한도 필요 없다."""

    def __init__(self):
        import ctypes as C
        self.C = C

        class Item(C.Structure):
            _fields_ = [("name", C.c_wchar_p), ("status", C.c_uint32), ("value", C.c_double)]
        self.Item = Item
        p = self.p = C.WinDLL("pdh")
        V, D, P = C.c_void_p, C.c_uint32, C.POINTER
        for f, a in ((p.PdhOpenQueryW, [V, C.c_size_t, P(V)]), (p.PdhAddEnglishCounterW, [V, C.c_wchar_p, C.c_size_t, P(V)]), (p.PdhCollectQueryData, [V]),
                     (p.PdhGetFormattedCounterArrayW, [V, D, P(D), P(D), V])):
            f.argtypes, f.restype = a, D
        self.q, self.c = V(), V()
        if p.PdhOpenQueryW(None, 0, C.byref(self.q)) or p.PdhAddEnglishCounterW(self.q, r"\GPU Engine(*)\Utilization Percentage", 0, C.byref(self.c)):
            raise LookupError("GPU 성능 기록 없음")
        p.PdhCollectQueryData(self.q)

    def load(self):
        C, p = self.C, self.p
        if p.PdhCollectQueryData(self.q):
            return None
        size, n = C.c_uint32(0), C.c_uint32(0)
        if p.PdhGetFormattedCounterArrayW(self.c, 0x200, C.byref(size), C.byref(n), None) != 0x800007D2:
            return None
        buf = C.create_string_buffer(size.value)
        if p.PdhGetFormattedCounterArrayW(self.c, 0x200, C.byref(size), C.byref(n), buf):
            return None
        L = C.cast(buf, C.POINTER(self.Item))
        return busiest([(L[i].name, L[i].value if L[i].status in (0, 1) else None) for i in range(n.value)])


def adapter_temp():
    """작업 관리자가 쓰는 그래픽 정보에서 온도를 읽는다. 내장 그래픽은 대개 값이 없다."""
    import ctypes as C
    g = C.WinDLL("gdi32")

    class Info(C.Structure):
        _fields_ = [("h", C.c_uint32), ("lo", C.c_uint32), ("hi", C.c_int32), ("sources", C.c_uint32), ("flag", C.c_int32)]

    class Enum(C.Structure):
        _fields_ = [("n", C.c_uint32), ("list", C.POINTER(Info))]

    class Perf(C.Structure):
        _fields_ = [("index", C.c_uint32)] + [(k, C.c_uint64) for k in ("mf", "mfm", "mfo", "mb", "pb")] + [(k, C.c_uint32) for k in ("fan", "power", "temp")] + [("state", C.c_ubyte)]

    class Ask(C.Structure):
        _fields_ = [("h", C.c_uint32), ("type", C.c_uint32), ("data", C.c_void_p), ("size", C.c_uint32)]
    L = (Info * 16)()
    e, got = Enum(16, L), []
    if g.D3DKMTEnumAdapters2(C.byref(e)):
        return None
    for i in range(min(e.n, 16)):
        p = Perf()
        a = Ask(L[i].h, 62, C.addressof(p), C.sizeof(p))
        if g.D3DKMTQueryAdapterInfo(C.byref(a)) == 0 and 50 < p.temp < 1300:  # 0.1도 단위
            got.append(p.temp / 10)
        h = C.c_uint32(L[i].h)
        g.D3DKMTCloseAdapter(C.byref(h))
    return max(got, default=None)


class Other:
    def __init__(self):
        self.c = Counters()

    def read(self):
        try:
            t = adapter_temp()
        except (OSError, AttributeError):
            t = None
        return {"name": "GPU", "load": self.c.load(), "temp": t, "mem": None}


# ── 모으기: 느린 읽기는 뒤에서 하고 화면에는 마지막 값을 준다 ──
_now = {"at": 0, "asked": 0, "cpu_temp": None, "gpu": None, "lhm": False}
_run = threading.Lock()


def _maker():
    for kind in (Nvidia, Other):
        try:
            return kind()
        except Exception as x:
            print("GPU 읽기:", kind.__name__, type(x).__name__, x)
    return None


def merge(gpu, lhm):
    """드라이버 값이 먼저이고, 빈 곳만 LibreHardwareMonitor로 채운다."""
    extra = (lhm or {}).get("gpu")
    if gpu and extra:
        gpu = {k: gpu[k] if gpu[k] is not None and not (k == "name" and gpu[k] == "GPU") else extra[k] for k in gpu}
    gpu = gpu or extra
    return gpu if gpu and (gpu["load"] is not None or gpu["temp"] is not None) else None


def _loop():
    try:
        g, lhm, rest, bad = _maker(), None, 0, 0
        while time.monotonic() - _now["asked"] < 30:  # 카드를 안 보고 있으면 멈춘다
            one = None
            if g:
                try:
                    one, bad = g.read(), 0
                except Exception:
                    bad += 1
                    if bad > 3:
                        traceback.print_exc()
                        g = None
            if time.monotonic() >= rest:
                lhm = _lhm()
                rest = time.monotonic() + (0 if lhm else 20)
            _now.update(at=time.time(), gpu=merge(one, lhm), cpu_temp=(lhm or {}).get("cpu"), lhm=bool(lhm))
            time.sleep(2.5)
    finally:
        _run.release()


def read():
    if sys.platform == "darwin":
        from . import mac
        return {"cpu_temp": None, "gpu": mac.gpu(), "lhm": False}
    _now["asked"] = time.monotonic()
    if sys.platform == "win32" and _run.acquire(blocking=False):
        threading.Thread(target=_loop, daemon=True).start()
    return {k: _now[k] for k in ("cpu_temp", "gpu", "lhm")}
