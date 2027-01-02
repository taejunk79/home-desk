"""data/ 폴더 저장소. 쓰기는 임시 파일을 거쳐 통째로 바꾸므로 중간에 꺼져도 깨지지 않는다."""
import base64, ctypes, datetime, json, os, re, shutil, sys, threading, time, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("HOMEDESK_DATA") or ROOT / "data")
LOCK = threading.RLock()

DEFAULTS = {
    "settings": {
        "theme": "light", "scale": 1, "font": "", "pos": None, "off": ["th", "web", "rec", "tm"],
        "rev": 1, "name": "Home Desk", "depth": "float", "video": "", "full": False,
        "cities": [{"name": "서울", "lat": 37.5665, "lon": 126.978}],
        "kinds": [{"id": "work", "name": "업무", "color": "#2b62c9", "words": ["회의", "미팅", "계약"]}, {"id": "due", "name": "마감·출간", "color": "#c2541c", "words": ["마감", "출간", "등록", "납품"]},
                  {"id": "own", "name": "개인", "color": "#2f7d5b", "words": []}, {"id": "fest", "name": "기념일", "color": "#a63d78", "words": ["생일", "기념일"]}],
        "calendars": [],
        "threads": {"keywords": ["전자책", "오디오북", "세계문학"], "accounts": [], "side": "right", "width": 460, "every": 600, "open": ["threads", "gemini"], "shares": {"threads": 55, "gemini": 50}},
        "pages": {"list": [], "now": "", "every": 600},
        "remind": {"event": 10, "ai": True},
        "mirror": "", "recent": None, "sites": "in", "deep": True,
        "bg": {"files": [], "now": "", "daily": False, "dim": 10, "glass": 62},
    },
    "bookmarks": {"tabs": [{"id": "t%d" % i, "name": n, "items": []} for i, n in
                           enumerate(["온라인서점", "CMS", "기관", "게임", "제작 도구", "자료"], 1)], "quick": []},
    "notes": {"notes": []},
    "subs": {"subs": []},
    "usage": {},
    "events": {"events": [], "kinds": {}},
    "marks": {"marks": []},
}
REV = 8
NAMES = tuple(DEFAULTS)


def new_id():
    return uuid.uuid4().hex[:12]


def ensure():
    for d in (DATA, DATA / "icons", DATA / "links", DATA / "cache", DATA / "backup", DATA / "backgrounds"):
        d.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":  # 맥에서는 암호화 대신 이 사용자만 읽게 한다
        os.chmod(DATA, 0o700)


def _patient(fn, tries=10):
    """백신이나 동기화 프로그램이 파일을 잠깐 붙잡으면 조금 뒤 다시 해 본다."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(.1)


def load(name):
    with LOCK:
        base = json.loads(json.dumps(DEFAULTS[name]))
        p = DATA / (name + ".json")
        if not p.exists():
            return base
        try:
            # 읽지 못한 것(OSError)은 깨진 것이 아니다. 백업으로 덮으면 오늘 적은 내용이 사라지므로 그대로 알린다
            got = json.loads(_patient(lambda: p.read_text("utf-8")))
            if not isinstance(got, dict):
                raise ValueError("형식 오류")
        except ValueError as e:
            # 깨진 파일은 지우지 않고 옆에 남긴 뒤 최근 백업으로 되돌린다
            keep = p.with_name("%s.broken-%s.json" % (name, datetime.datetime.now().strftime("%Y%m%d%H%M%S")))
            try:
                shutil.copy2(p, keep)
            except OSError:
                pass
            print("저장 파일을 읽지 못해 백업에서 되돌립니다:", name, e)
            got = None
            for b in sorted((DATA / "backup").glob("*/" + name + ".json"), reverse=True):
                try:
                    got = json.loads(b.read_text("utf-8"))
                    break
                except (ValueError, OSError):
                    continue
            if got is None:
                return base
            save(name, got)
        base.update(got)
        return base


def migrate():
    """예전 판의 설정을 새 판에 맞춘다. 한 번만 바꾸고, 그 뒤에 직접 고친 값은 건드리지 않는다."""
    with LOCK:
        if not (DATA / "settings.json").exists():
            s = load("settings")
            s["rev"] = REV
            save("settings", s)
            return REV
        s = load("settings")
        was = s["rev"]
        if was >= REV:
            return was
        t = s["threads"]
        if isinstance(t.get("open"), list):
            t["open"] = [x for x in t["open"] if x in ("threads", "gemini")]
        if s["rev"] < 5:  # 분으로 적던 값을 초로
            t["every"] = min(600, int(t.get("every", 10)) * 60)
        if s["bg"].get("glass") == 86 and s["bg"].get("dim") == 25:
            s["bg"].update(glass=62, dim=10)
        p = s["pos"]
        if p and "vid" not in p:
            # 직접 배치한 화면은 그대로 두고, 가장 큰 카드의 아래쪽을 영상 카드에 내준다
            big = max((k for k in p if k not in s["off"] and k not in ("cal", "memo") and p[k][2] - p[k][0] >= 5), key=lambda k: (p[k][2] - p[k][0]) * (p[k][3] - p[k][1]), default=None)
            if big:
                a, b, c, d = p[big]
                m = a + max(2, (c - a) * 2 // 5)
                p[big], p["vid"] = [a, b, m, d], [m, b, c, d]
            else:
                s["pos"] = None
        p = s["pos"]
        if p and "res" not in p:
            # 저장공간·AI·영상·즐겨찾기 가운데 가장 높은 카드의 위쪽 두 줄을 PC 리소스에 내준다
            k = max((k for k in ("sto", "ai", "vid", "bm") if k not in s["off"] and p[k][2] - p[k][0] >= 4), key=lambda k: p[k][2] - p[k][0], default=None)
            if k:
                a, b, c, d = p[k]
                p["res"], p[k] = [a, b, a + 2, d], [a + 2, b, c, d]
            else:
                p["res"] = [6, 10, 8, 15]
                s["off"] = s["off"] + ["res"]
        if was < 8:  # 새 카드는 카드 편집에서 직접 꺼낸다. 쓰던 배치는 그대로 둔다
            s["off"] = s["off"] + [k for k in ("web", "rec", "tm") if k not in s["off"]]
        s["rev"] = REV
        save("settings", s)
        return was


def write_atomic(path, blob):
    tmp = path.with_name(path.name + "." + new_id() + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        _patient(lambda: os.replace(tmp, path))
    finally:
        if tmp.exists():
            tmp.unlink()


def save(name, obj):
    with LOCK:
        ensure()
        write_atomic(DATA / (name + ".json"), json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))


def backup_daily(keep=14):
    """하루 한 번 저장 파일을 복사해 두고 최근 14일분만 남긴다."""
    ensure()
    day = DATA / "backup" / datetime.date.today().isoformat()
    if not day.exists():
        day.mkdir()
        for n in NAMES:
            p = DATA / (n + ".json")
            if p.exists():
                shutil.copy2(p, day / p.name)
    _trim(DATA / "backup", keep)
    mirror(keep)


def _trim(base, keep):
    """날짜 이름의 폴더만 오래된 것부터 지운다."""
    old = sorted(d for d in base.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name))
    for d in old[:-keep]:
        shutil.rmtree(d, ignore_errors=True)


MIRROR = "HomeDesk 백업"
_mirror = {"error": ""}


def mirror(keep=14, now=False):
    """오늘 백업을 고른 드라이브에도 둔다. now: 오늘 것이 있어도 지금 내용으로 다시 적는다."""
    root = load("settings")["mirror"]
    _mirror["error"] = ""
    if not root:
        return
    try:
        if not Path(root).is_dir():
            raise OSError("드라이브가 연결되어 있지 않습니다")
        base = Path(root) / MIRROR
        day = base / datetime.date.today().isoformat()
        if now or not day.exists():
            day.mkdir(parents=True, exist_ok=True)
            with LOCK:
                for n in NAMES:
                    p = DATA / (n + ".json")
                    if p.exists():
                        write_atomic(day / p.name, p.read_bytes())
        _trim(base, keep)
    except OSError as e:
        _mirror["error"] = str(e) if str(e).startswith("드라이브") else "적지 못했습니다: " + (e.strerror or type(e).__name__)
        print("다른 드라이브에 백업하지 못했습니다:", e)


def mirrored():
    """설정에 보여 줄 상태. 마지막으로 적은 날과, 못 적었으면 그 까닭."""
    root, at = load("settings")["mirror"], ""
    try:
        at = max((d.name for d in (Path(root) / MIRROR).iterdir() if re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)), default="") if root else ""
    except OSError:
        pass
    return {"root": root, "folder": str(Path(root) / MIRROR) if root else "", "at": at, "error": _mirror["error"]}


# ── 비공개 주소 암호화: Windows 사용자 계정에 묶인 DPAPI ──
class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(raw, lock):
    buf = ctypes.create_string_buffer(raw, len(raw))
    src, out = _Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    c = ctypes.windll.crypt32
    fn = c.CryptProtectData if lock else c.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_uint32, ctypes.POINTER(_Blob)]
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError("DPAPI 오류")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(out.p, ctypes.c_void_p))


def seal(text):
    raw = text.encode("utf-8")
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
    return "plain:" + base64.b64encode(raw).decode()


def unseal(text):
    kind, _, body = text.partition(":")
    raw = base64.b64decode(body)
    return (_dpapi(raw, False) if kind == "dpapi" else raw).decode("utf-8")
