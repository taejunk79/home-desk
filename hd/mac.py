"""macOS에서만 쓰는 기능: 응용 프로그램 찾기·열기, 아이콘, CPU·메모리·그래픽, 디스크, 자동 실행, 창 열기."""
import ctypes, os, plistlib, re, shutil, subprocess, tempfile, time
from pathlib import Path

FOLDERS = ("/Applications", "/System/Applications", "/System/Cryptexes/App/System/Applications", "~/Applications")
AGENT = "io.github.unwritten-kr.homedesk"
APP = Path.home() / "Applications" / "Home Desk.app"


def run(args, wait=20, **more):
    return subprocess.run(args, capture_output=True, timeout=wait, stdin=subprocess.DEVNULL, **more)


# ── 응용 프로그램 ──
def apps():
    """응용 프로그램 폴더와 그 아래 한 단계(유틸리티 등)에 있는 앱. 이름이 같으면 먼저 찾은 것만 쓴다."""
    seen = {}
    for base in (Path(os.path.expanduser(f)) for f in FOLDERS):
        try:
            tops = sorted(base.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for p in tops:
            try:
                inner = [p] if p.suffix == ".app" else sorted(p.glob("*.app")) if p.is_dir() else []
            except OSError:
                continue
            for a in inner:
                if a != APP and not re.search(r"uninstall|제거", a.stem, re.I):
                    seen.setdefault(a.stem.lower(), a)
    return sorted(seen.values(), key=lambda p: p.stem.lower())


def opened(*args):
    """open으로 연다. 처음 켜는 앱은 macOS가 검사하느라 오래 걸리므로, 기다리다 지나면 열리는 중으로 본다."""
    try:
        r = run(["/usr/bin/open", *args])
    except subprocess.TimeoutExpired:
        return True
    if r.returncode:
        print("열지 못했습니다:", r.stderr.decode("utf-8", "replace")[:300])
    return not r.returncode


def launch(path):
    if not opened(str(path)):
        raise ValueError("열지 못했습니다. 지웠거나 이 Mac에서 열 수 없는 파일인지 확인해 주세요")


PICK = ('tell current application to activate\nset p to choose file with prompt "프로그램이나 파일 고르기" default location (path to applications folder)\nreturn POSIX path of p')


def pick(folder=False):
    r = run(["/usr/bin/osascript", "-e", 'tell current application to activate\nset p to choose folder with prompt "폴더 고르기"\nreturn POSIX path of p' if folder else PICK], 600)
    out = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode and b"-128" not in r.stderr:  # -128은 취소
        print("파일 창 오류:", r.stderr.decode("utf-8", "replace")[:300])
        raise ValueError("파일 고르기 창을 열지 못했습니다. 파일 위치를 직접 적어 주세요")
    return out.rstrip("/")


# ── 아이콘: Finder에 보이는 그림을 그대로 PNG로 그린다 ──
DRAW = """ObjC.import('AppKit');
function run(a) {
  for (let i = 0; i + 1 < a.length; i += 2) {
    const n = 256, img = $.NSWorkspace.sharedWorkspace.iconForFile($(a[i]));
    const rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null, n, n, 8, 4, true, false, $.NSCalibratedRGBColorSpace, 0, 0);
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
    img.drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, n, n), $.NSZeroRect, 2, 1);
    $.NSGraphicsContext.restoreGraphicsState;
    rep.representationUsingTypeProperties(4, $.NSDictionary.dictionary).writeToFileAtomically($(a[i + 1]), true);
  }
}"""


def icons(paths):
    """{위치: PNG}. 그리지 못한 것은 뺀다."""
    with tempfile.TemporaryDirectory() as d:
        pairs = [(str(p), os.path.join(d, "%d.png" % i)) for i, p in enumerate(paths)]
        try:
            r = run(["/usr/bin/osascript", "-l", "JavaScript", "-e", DRAW] + [x for p, o in pairs for x in (os.path.realpath(p), o)], 60)  # 가상본(Safari 등)에 붙는 화살표를 피한다
            if r.returncode:
                print("아이콘 추출 오류:", r.stderr.decode("utf-8", "replace")[:300])
        except subprocess.TimeoutExpired:
            print("아이콘 추출을 끝내지 못했습니다")
        return {p: Path(o).read_bytes() for p, o in pairs if os.path.exists(o)}


# ── CPU·메모리·그래픽 ──
def seconds(text):
    """ps의 '1-02:03:04', '12:34.56' 같은 CPU 시간을 초로 바꾼다."""
    d, _, rest = text.strip().rpartition("-")
    s = 0.0
    for x in rest.split(":"):
        s = s * 60 + float(x)
    return s + int(d or 0) * 86400


def used_memory(text):
    """vm_stat 출력에서 활성 상태 보기의 '사용된 메모리'에 해당하는 바이트."""
    size = int(re.search(r"page size of (\d+) bytes", text)[1])
    get = lambda name: int(m[1]) if (m := re.search(r"^\"?%s\"?:\s+(\d+)" % name, text, re.M)) else 0
    return size * (max(0, get("Anonymous pages") - get("Pages purgeable")) + get("Pages wired down") + get("Pages occupied by compressor"))


class Mac:
    """system.measure가 쓰는 값. 시간 단위는 1/100초다."""

    def __init__(self):
        c = self.c = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        c.mach_host_self.restype = ctypes.c_uint32
        c.host_statistics.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        self.host, self.total = c.mach_host_self(), os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")

    def times(self):
        t, n = (ctypes.c_uint32 * 4)(), ctypes.c_uint32(4)
        if self.c.host_statistics(self.host, 3, t, ctypes.byref(n)):
            raise OSError("host_statistics")
        user, system, idle, nice = t
        return user + system + nice, user + system + nice + idle

    def memory(self):
        return min(self.total, used_memory(run(["/usr/bin/vm_stat"]).stdout.decode())), self.total

    def rows(self):
        return []  # 화면은 브라우저가 그리므로 이 서버만 센다

    def process(self, pid):
        r = run(["/bin/ps", "-o", "rss=,time=", "-p", str(pid)]).stdout.decode().split()
        return (seconds(r[1]) * 100, int(r[0]) * 1024) if len(r) == 2 else None


_gpu = {"at": 0, "out": None}


def gpu():
    """그래픽 사용률. 관리자 권한 없이 읽을 수 있는 값만 쓴다(온도는 알 수 없다)."""
    if time.monotonic() - _gpu["at"] > 3 or not _gpu["at"]:
        out = None
        try:
            for g in plistlib.loads(run(["/usr/sbin/ioreg", "-a", "-r", "-d", "1", "-c", "IOAccelerator"]).stdout or b"<plist><array/></plist>"):
                load = (g.get("PerformanceStatistics") or {}).get("Device Utilization %")
                name = g.get("model") or b""
                name = name.split(b"\0")[0].decode("utf-8", "replace") if isinstance(name, bytes) else str(name)
                if load is not None and (not out or load > out["load"]):
                    out = {"name": name or "GPU", "load": load, "temp": None, "mem": None}
        except Exception as e:  # 값이 없거나 형식이 달라도 카드의 나머지는 나와야 한다
            print("그래픽 정보를 읽지 못했습니다:", type(e).__name__)
        _gpu.update(at=time.monotonic(), out=out)
    return _gpu["out"]


# ── 디스크 ──
def volumes(text):
    """mount 출력에서 내장·외장 디스크만 고른다. 네트워크 드라이브와 읽기 전용(설치용 이미지)은 뺀다."""
    out = []
    for dev, at, opts in re.findall(r"^(/dev/\S+) on (/|/Volumes/.+) \(([^)]*)\)$", text, re.M):
        o = [x.strip() for x in opts.split(",")]
        if "local" in o and (at == "/" or not {"read-only", "nobrowse"} & set(o)):
            out.append(at)
    return out


def drives():
    out = []
    for at in volumes(run(["/sbin/mount"]).stdout.decode("utf-8", "replace")):
        name = os.path.basename(at)
        if at == "/":
            name = next((v.name for v in Path("/Volumes").iterdir() if v.is_symlink() and os.path.realpath(v) == "/"), "Macintosh HD")
        try:
            u = shutil.disk_usage(at)
        except OSError:
            continue
        if u.total:
            out.append({"name": name, "at": at, "total": u.total, "used": u.total - u.free, "free": u.free})
    return out


# ── 창과 자동 실행 ──
def show(url):
    """크롬이나 엣지가 있으면 주소창 없는 창으로, 없으면 기본 브라우저로 연다."""
    for name in ("Google Chrome", "Microsoft Edge"):
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            p = "%s/%s.app" % (base, name)
            if os.path.isdir(p) and opened("-na", p, "--args", "--app=" + url):
                return
    opened(url)


def agent():
    return Path.home() / "Library" / "LaunchAgents" / (AGENT + ".plist")


def autostart(on=None):
    """로그인할 때 여는 항목을 넣거나 뺀다. 다음 로그인부터 쓰인다."""
    f = agent()
    if on:
        if not APP.is_dir():
            raise ValueError("응용 프로그램 폴더에서 Home Desk를 찾지 못했습니다. mac/install.sh로 다시 설치해 주세요")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(plistlib.dumps({"Label": AGENT, "ProgramArguments": ["/usr/bin/open", str(APP)], "RunAtLoad": True}))
    elif on is not None and f.exists():
        f.unlink()
    return {"on": f.exists()}
