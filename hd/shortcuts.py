"""즐겨찾기: 바탕화면·시작 메뉴 바로가기 찾기, 아이콘 가져오기, 실행."""
import base64, html, json, os, re, shutil, string, subprocess, sys, tempfile, threading
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from . import net, peicon, store

WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
if MAC:
    from . import mac
NOWIN = 0x08000000 if WIN else 0
LINKS = (".lnk", ".url")
_found = {}
_jobs = {"left": 0}
_job_lock, _icon_lock = threading.Lock(), threading.Lock()


# ── 찾기 ──
def _known(guid):
    """OneDrive로 옮겨진 바탕화면도 실제 위치를 얻는다."""
    import ctypes, uuid
    buf, g = ctypes.c_wchar_p(), (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    fn = ctypes.windll.shell32.SHGetKnownFolderPath
    fn.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    try:
        return Path(buf.value) if fn(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0 else None
    finally:
        free = ctypes.windll.ole32.CoTaskMemFree
        free.argtypes = [ctypes.c_void_p]
        free(buf)


def folders(where):
    env = os.environ.get("HOMEDESK_" + where.upper())
    if env:
        return [Path(env)]
    if not WIN:
        return []
    ids = {"desktop": ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "C4AA340D-F20F-4863-AFEF-F87EF2E6BA25"),
           "start": ("A77F5D77-2E2B-44C3-A6A2-ABA601054A51", "0139D44E-6AFE-49F2-8690-3DAFCAE6FFB8"), "recent": ("AE50C081-EBD2-438A-8655-8A092E34987A",),
           "mydesk": ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641",), "docs": ("FDD39AD0-238F-46AF-ADB4-6C85480369C7",), "downloads": ("374DE290-123F-4565-9164-39C4925E467B",)}[where]
    return [p for p in map(_known, ids) if p and p.is_dir()]


def read_url_file(path):
    raw = Path(path).read_bytes()[:65536]
    for enc in ("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp949", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeError:
            continue
    return {m[1].lower(): m[2].strip() for m in re.finditer(r"^(URL|IconFile|IconIndex)=(.*)$", text, re.M | re.I)}


def scan(where):
    out, seen = [], set()
    if MAC:
        for p in mac.apps():
            fid = store.new_id()
            _found[fid] = p
            out.append({"id": fid, "name": p.stem, "kind": "app"})
        return out
    for base in folders(where):
        files = base.rglob("*") if where == "start" else base.iterdir()
        for p in sorted(files, key=lambda x: x.name.lower()):
            ext = p.suffix.lower()
            if ext not in LINKS + ((".exe",) if where == "desktop" else ()):
                continue
            if where == "start" and re.search(r"uninstall|제거|삭제|readme|license", p.stem, re.I):
                continue
            kind = "app"
            if ext == ".url":
                try:
                    u = read_url_file(p).get("url", "")
                except OSError:
                    continue
                kind = "web" if urlsplit(u).scheme in ("http", "https") else "app"
            if (p.stem.lower(), kind) in seen:
                continue
            seen.add((p.stem.lower(), kind))
            fid = store.new_id()
            _found[fid] = p
            out.append({"id": fid, "name": p.stem, "kind": kind})
    return out


def take(fid):
    """찾은 바로가기를 data/links에 복사해 항목으로 만든다. 원본은 건드리지 않는다."""
    return from_path(_found[fid])


def from_path(path, name=None):
    p = Path(str(path).strip().strip('"'))
    if MAC:
        p = p.expanduser()
    ext = p.suffix.lower()
    if not p.is_absolute() or not p.exists():
        raise ValueError("파일을 찾을 수 없습니다: " + str(p))
    item = {"id": store.new_id(), "name": name or (p.name if p.is_dir() and ext != ".app" else p.stem) or str(p), "kind": "app", "icon": None}
    if ext == ".url":
        d = read_url_file(p)
        if urlsplit(d.get("url", "")).scheme in ("http", "https"):
            item.update(kind="web", url=d["url"])
            if d.get("iconfile", "").lower().endswith(".ico"):
                item["_ico"] = d["iconfile"]
            return item
    if ext in LINKS:
        store.ensure()
        dst = store.DATA / "links" / (item["id"] + ext)
        shutil.copy2(p, dst)
        item["link"] = dst.name
    else:
        item["path"] = str(p)
    return item


def web_item(name, url):
    url = url.strip()
    if re.match(r"[A-Za-z][\w+.-]*:(?!//|\d)", url):
        raise ValueError("http 또는 https 주소만 넣을 수 있습니다")
    if "://" not in url:
        url = "https://" + url
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or re.search(r"\s", url):
        raise ValueError("사이트 주소를 확인해 주세요")
    return {"id": store.new_id(), "name": name.strip() or u.hostname, "kind": "web", "url": url, "icon": None}


def local(target):
    """이 컴퓨터의 파일 위치. 파일이 아니라 사이트 주소면 None."""
    t = target.strip().strip('"')
    if re.match(r"file:///[A-Za-z]:", t, re.I):  # 브라우저 주소창에서 복사한 내 PC의 파일
        t = unquote(re.split(r"[?#]", t[8:])[0]).replace("/", "\\")
    elif MAC and re.match(r"file:///", t, re.I):
        t = unquote(re.split(r"[?#]", t[7:])[0])
    if re.match(r"[A-Za-z]:[\\/]|\\\\|/" + ("|~/" if MAC else ""), t):
        return t
    return None


def make(name, target):
    t = local(target)
    return from_path(t, name.strip()) if t else web_item(name, target.strip().strip('"'))


PLACES = ("in", "win", "out", "chrome", "edge")
WEBFILE = (".html", ".htm", ".pdf", ".svg")  # 창 프로그램 안에서 바로 볼 수 있는 파일


def page(name, target):
    """웹 카드에 띄울 사이트나 파일."""
    t = local(target)
    if not t:
        i = web_item(name, target)
        return {"id": i["id"], "name": i["name"][:30], "url": i["url"]}
    p = Path(t).expanduser()
    if not p.is_absolute() or not p.is_file():
        raise ValueError("파일을 찾을 수 없습니다: " + str(p))
    if p.suffix.lower() not in WEBFILE:
        raise ValueError("HTML, PDF, SVG 파일만 카드에 띄울 수 있습니다")
    return {"id": store.new_id(), "name": (name.strip() or p.stem)[:30], "url": p.as_uri()}


# ── 실행 ──
def target_of(item):
    return store.DATA / "links" / item["link"] if item.get("link") else Path(item["path"])


def opener(ext):
    """문서나 웹 파일을 여는 기본 프로그램의 이름. 그 창을 앞으로 꺼낼 때 쓴다."""
    if not WIN:
        return []
    import ctypes
    n, buf = ctypes.c_uint32(1024), ctypes.create_unicode_buffer(1024)
    fn = ctypes.windll.shlwapi.AssocQueryStringW
    fn.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
    return [Path(buf.value).stem.lower()] if fn(0, 2, ext, "open", buf, ctypes.byref(n)) == 0 and buf.value else []


def exe_names(item):
    """켜질 실행 파일 이름들(확장자 없이). 창 프로그램이 그 창을 찾아 앞으로 꺼낼 때 쓴다."""
    t = target_of(item)
    if t.is_file() and t.suffix.lower() not in (".exe", ".lnk", ".url", ".bat", ".cmd", ""):
        return opener(t.suffix)
    try:
        d = peicon.read_lnk(t) if t.suffix.lower() == ".lnk" else {"target": str(t)}
    except OSError:
        return []
    found = re.findall(r"([^\\/\"=\s]+)\.exe\b", d.get("args", ""), re.I)  # 설치 관리자를 거쳐 켜지는 프로그램은 인자에 진짜 이름이 있다
    m = re.search(r"([^\\/]+)\.exe$", d["target"].strip(), re.I)
    return list(dict.fromkeys(x.lower() for x in found + ([m[1]] if m else [])))[:5]


def launch(item):
    t = target_of(item)
    if not t.exists():
        raise ValueError("프로그램을 찾을 수 없습니다. 옮겼거나 지웠다면 다시 추가해 주세요")
    if MAC:
        return mac.launch(t)
    if not WIN:
        raise ValueError("Windows와 macOS에서만 실행할 수 있습니다")
    try:
        if t.suffix.lower() in (".exe", ".bat", ".cmd"):
            os.startfile(str(t), "open", "", str(t.parent))
        else:
            os.startfile(str(t))
    except OSError as e:
        if getattr(e, "winerror", 0) == 1223:
            raise ValueError("실행을 취소했습니다")
        raise ValueError("실행하지 못했습니다: " + (e.strerror or "알 수 없는 오류"))


def forget(item):
    """항목을 뺄 때 복사해 둔 바로가기와 아이콘만 지운다. 원본은 그대로다."""
    for folder, name in (("links", item.get("link")), ("icons", item.get("icon"))):
        if name:
            try:
                (store.DATA / folder / name).unlink()
            except OSError:
                pass


# ── 아이콘 ──
def sniff(b):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if b[:4] == b"\0\0\1\0":
        return ".ico"
    if b[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if b[:4] == b"GIF8":
        return ".gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return ".webp"
    if re.match(rb"\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*(?:<!DOCTYPE svg[^>]*>\s*)?<svg[\s>]", b[:4000], re.S):
        return ".svg"
    return None


def store_icon(item_id, blob):
    ext = sniff(blob)
    if not ext or len(blob) > 3_000_000:
        raise ValueError("그림 파일(PNG, JPG, ICO, WEBP, GIF, SVG)만 쓸 수 있습니다")
    store.ensure()
    name = "%s-%s%s" % (item_id, store.new_id()[:6], ext)
    store.write_atomic(store.DATA / "icons" / name, blob)
    return name


def icon_links(page, base):
    """HTML에서 아이콘 후보를 큰 것부터 고른다."""
    out = []
    for tag in re.findall(r"<link\b[^>]*>", page[:400_000], re.I):
        a = {k.lower(): html.unescape(v[1:-1] if v[:1] in "\"'" else v)
             for k, v in re.findall(r"([\w-]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", tag)}
        rel = a.get("rel", "").lower().split()
        if a.get("href") and ("icon" in rel or any(r.startswith("apple-touch-icon") for r in rel)):
            m = re.match(r"(\d+)", a.get("sizes", ""))
            size = int(m[1]) if m else 180 if any("apple" in r for r in rel) else 96 if ".svg" in a["href"].lower() else 32
            out.append((abs(size - 180) if size >= 64 else 1000 - size, urljoin(base, a["href"])))
    return [u for _, u in sorted(out)][:5]


def web_icon(url):
    u, tries = urlsplit(url), []
    try:
        body, final, head = net.get(url, timeout=10, limit=3_000_000)
        tries = icon_links(body.decode(head.get_content_charset() or "utf-8", "replace"), final)
        tries.append(urljoin(final, "/favicon.ico"))
    except Exception:
        pass
    tries.append("%s://%s/favicon.ico" % (u.scheme, u.netloc))
    for t in dict.fromkeys(tries):
        try:
            b = net.get(t, timeout=8, limit=1_500_000)[0]
            if sniff(b):
                return b
        except Exception:
            continue
    return None


def file_icon(f, index=0):
    """아이콘 파일이나 실행 파일에서 그림을 꺼낸다. 없으면 None."""
    f = Path(f)
    if not f.is_file():
        return None
    with open(f, "rb") as h:
        head = h.read(16)
    if sniff(head) and f.stat().st_size < 3_000_000:  # 설치 관리자는 그림 파일에 .exe라는 이름을 붙여 둔다
        return f.read_bytes()
    return peicon.ico_from_pe(f, index) if head[:2] == b"MZ" else None


def ico_width(b):
    """.ico 안에서 가장 큰 그림의 폭. 다른 형식이면 충분히 크다고 본다."""
    if not b or b[:4] != b"\0\0\1\0":
        return 256 if b else 0
    n = int.from_bytes(b[4:6], "little")
    return max((b[6 + 16 * i] or 256 for i in range(n) if 6 + 16 * i < len(b)), default=0)


def direct_icon(path):
    """바로가기가 가리키는 아이콘을 파일에서 바로 읽는다."""
    ext = Path(path).suffix.lower()
    if ext == ".exe":
        return file_icon(path)
    if ext == ".lnk":
        d = peicon.read_lnk(path)
        a = file_icon(d["icon"], d["index"]) if d["icon"] else None
        if ico_width(a) >= 48 or not d["target"]:
            return a
        b = file_icon(d["target"])  # 바로가기 그림이 없거나 작으면 프로그램 안의 큰 그림을 쓴다
        return b if ico_width(b) > ico_width(a) else a
    return url_icon(path) if ext == ".url" else None


def url_icon(path):
    """.url 바로가기(스팀·에픽 게임 등)에 적힌 아이콘."""
    d = read_url_file(path)
    idx = d.get("iconindex", "0")
    f = d.get("iconfile", "").strip('"')
    m = re.match(r"steam://(?:rungameid|run|launch)/(\d+)", d.get("url", ""), re.I)
    return (file_icon(os.path.expandvars(f), int(idx) if re.fullmatch(r"-?\d+", idx) else 0) if f else None) or (steam_icon(m[1]) if m else None)


def steam_dir():
    if os.environ.get("HOMEDESK_STEAM"):
        return Path(os.environ["HOMEDESK_STEAM"])
    if not WIN:
        return None
    import winreg
    for root, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(root, key) as k:
                return Path(winreg.QueryValueEx(k, name)[0])
        except OSError:
            continue
    return None


def steam_icon(appid):
    """바로가기의 아이콘 파일이 없을 때 스팀이 PC에 받아 둔 그림을 쓴다."""
    base = steam_dir()
    cache = base and base / "appcache" / "librarycache"
    if not cache or not cache.is_dir():
        return None
    files = [p for p in (cache / appid).rglob("*") if p.is_file()] if (cache / appid).is_dir() else []
    files += list(cache.glob(appid + "_*"))

    def rank(p):
        n = p.name.lower()
        return 0 if re.search(r"(^|_)icon\.|^[0-9a-f]{40}\.", n) else 1 if "logo" in n else 2 if "600x900" in n or "capsule" in n else 3 if "header" in n else 9
    for p in sorted(files, key=rank):
        if rank(p) < 9 and sniff(p.read_bytes()[:4000]):
            return p.read_bytes()
    return None


def app_icons(items):
    """파일에서 바로 읽고, 안 되는 것(폴더, 스토어 앱 등)만 Windows에 그려 달라고 한다. 맥은 모두 macOS가 그린다."""
    if MAC:
        got = mac.icons([target_of(i) for i in items])
        return {i["id"]: got[str(target_of(i))] for i in items if str(target_of(i)) in got}
    done = {}
    for i in items:
        try:
            blob = direct_icon(target_of(i))
            if blob:
                done[i["id"]] = blob
        except Exception as e:  # 하나가 잘못되어도 나머지는 계속한다
            print("아이콘을 바로 읽지 못했습니다:", i["name"], type(e).__name__, e)
    items = [i for i in items if i["id"] not in done]
    if not WIN or not items:
        return done
    with tempfile.TemporaryDirectory() as d:
        rows = [{"src": str(target_of(i)), "out": str(Path(d) / (i["id"] + ".png"))} for i in items]
        lst = Path(d) / "list.json"
        lst.write_text(json.dumps(rows), "ascii")
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                                str(store.ROOT / "tools" / "icons.ps1"), str(lst)], capture_output=True, timeout=120, creationflags=NOWIN)
        except (OSError, subprocess.TimeoutExpired) as e:
            print("아이콘 추출을 끝내지 못했습니다:", type(e).__name__)
            return done  # 바로 읽은 것은 살린다
        if r.returncode:
            print("아이콘 추출 오류:", (r.stderr or r.stdout).decode("cp949", "replace")[:600])
        elif b"skip:" in r.stdout:
            print("일부 아이콘을 뽑지 못함:", r.stdout.decode("cp949", "replace")[:600])
        return done | {i["id"]: Path(row["out"]).read_bytes() for i, row in zip(items, rows) if Path(row["out"]).exists()}


def _apply(item_id, blob):
    with store.LOCK:
        b = store.load("bookmarks")
        it = find(b, item_id)[1]
        if not it or it.get("custom"):
            return
        old = it.get("icon")
        it["icon"] = store_icon(item_id, blob)
        store.save("bookmarks", b)
        if old:
            try:
                (store.DATA / "icons" / old).unlink()
            except OSError:
                pass


def _work(items):
    try:
        with _icon_lock:
            apps = [i for i in items if i["kind"] == "app"]
            for k in range(0, len(apps), 25):
                try:
                    for iid, blob in app_icons(apps[k:k + 25]).items():
                        _apply(iid, blob)
                except Exception as e:
                    print("프로그램 아이콘 작업 오류:", type(e).__name__, e)
        for i in (x for x in items if x["kind"] == "web"):
            blob = None
            if i.get("_ico"):
                try:
                    blob = Path(os.path.expandvars(i["_ico"])).read_bytes()
                    blob = blob if sniff(blob) else None
                except OSError:
                    pass
            blob = blob or web_icon(i["url"])
            if blob:
                _apply(i["id"], blob)
    except Exception as e:
        print("아이콘 작업 오류:", type(e).__name__, e)
    finally:
        with _job_lock:
            _jobs["left"] -= len(items)


def fetch_icons(items):
    items = [dict(i) for i in items]
    if items:
        with _job_lock:
            _jobs["left"] += len(items)
        threading.Thread(target=_work, args=(items,), daemon=True).start()


def refresh():
    """아이콘 읽는 방법이 나아졌을 때 한 번, 직접 고른 그림을 뺀 프로그램 아이콘을 다시 가져온다. 새로 얻기 전까지는 쓰던 그림을 둔다."""
    fetch_icons([i for t in shelves(store.load("bookmarks")) for i in t["items"] if i["kind"] == "app" and not i.get("custom")])


def heal():
    """켤 때 아이콘이 없는 항목만 다시 가져온다."""
    fetch_icons([i for t in shelves(store.load("bookmarks")) for i in t["items"] if not i.get("icon")])


def pending():
    return _jobs["left"]


# ── 저장 구조 ──
def shelves(b):
    """항목이 놓이는 자리: 색인들과, 카드 제목 옆의 빠른 실행 줄."""
    return b["tabs"] + [{"id": "quick", "items": b["quick"]}]


def find(b, item_id):
    for t in shelves(b):
        for i in t["items"]:
            if i["id"] == item_id:
                return t, i
    return None, None


def _tab(b, tid):
    for t in b["tabs"]:
        if t["id"] == tid:
            return t
    raise ValueError("색인을 찾을 수 없습니다")


def _shelf(b, tid):
    return shelves(b)[-1] if tid == "quick" else _tab(b, tid)


def clone(item):
    """빠른 실행에 함께 둘 사본. 바로가기와 아이콘 파일도 따로 두어, 한쪽을 빼도 다른 쪽은 그대로다."""
    new = dict(item, id=store.new_id(), src=item["id"])
    for folder, key in (("links", "link"), ("icons", "icon")):
        if item.get(key):
            f = store.DATA / folder / item[key]
            new[key] = "%s-%s%s" % (new["id"], store.new_id()[:6], f.suffix)
            try:
                shutil.copy2(f, f.with_name(new[key]))
            except OSError:
                if key == "link":
                    raise ValueError("바로가기 파일을 찾을 수 없습니다. 지우고 다시 추가해 주세요")
                new[key] = None
    return new


def _name(v, what="이름"):
    v = str(v or "").strip()[:60]
    if not v:
        raise ValueError(what + "을 적어 주세요")
    return v


def _where(it, q):
    """여는 곳: Home Desk 안(in), 단독 창(win), 크롬(chrome), 엣지(edge), 기본 브라우저나 프로그램(out). 적지 않으면 설정의 기본값을 따른다."""
    if "open" in q:
        it.pop("open", None)
        if q["open"] in PLACES and (it["kind"] == "web" or Path(it.get("path") or "").suffix.lower() in WEBFILE):
            it["open"] = q["open"]


def edit(q):
    """화면에서 온 편집 명령 하나를 저장한다."""
    op, fresh, errors, gone, made = q.get("op"), [], [], [], None
    with store.LOCK:
        b = store.load("bookmarks")
        if op == "add_tab":
            made = store.new_id()
            b["tabs"].append({"id": made, "name": _name(q.get("name"), "색인 이름"), "items": []})
        elif op == "rename_tab":
            _tab(b, q["tab"])["name"] = _name(q.get("name"), "색인 이름")
        elif op == "drop_tab":
            if len(b["tabs"]) < 2:
                raise ValueError("색인은 하나 이상 있어야 합니다")
            t = _tab(b, q["tab"])
            gone = t["items"]
            b["tabs"].remove(t)
        elif op == "move_tab":
            t = _tab(b, q["tab"])
            i = b["tabs"].index(t)
            j = max(0, min(len(b["tabs"]) - 1, i + (1 if q.get("by", 1) > 0 else -1)))
            b["tabs"].insert(j, b["tabs"].pop(i))
        elif op in ("add", "add_many", "import"):
            t = _shelf(b, q["tab"])
            rows = [q] if op == "add" else q.get("items", []) if op == "add_many" else q.get("ids", [])
            for r in rows[:300]:
                try:
                    it = take(r) if op == "import" else make(str(r.get("name", "")), str(r.get("target", "")))
                    if op == "add":
                        _where(it, r)
                    fresh.append(it)
                    t["items"].append({k: v for k, v in it.items() if k[0] != "_"})
                except (ValueError, OSError, KeyError) as e:
                    errors.append(str(e) if isinstance(e, ValueError) else "바로가기를 읽지 못했습니다")
            if errors and not fresh:
                raise ValueError(errors[0])
        elif op in ("drop", "rename", "move", "icon", "reicon", "pin"):
            t, it = find(b, q.get("id"))
            if not it:
                raise ValueError("항목을 찾을 수 없습니다")
            if op == "drop":
                t["items"].remove(it)
                gone = [it]
            elif op == "rename":
                it["name"] = _name(q.get("name"))
                _where(it, q)
                if it["kind"] == "web" and q.get("target"):
                    url = web_item(it["name"], q["target"])["url"]
                    if url != it["url"]:
                        it["url"] = url
                        fresh.append(it)
            elif op == "pin":
                if t["id"] == "quick" or any(x.get("src") == it["id"] for x in b["quick"]):
                    raise ValueError("이미 빠른 실행에 있습니다")
                new, n = clone(it), q.get("index")
                if str(q.get("name") or "").strip():
                    new["name"] = _name(q["name"])
                b["quick"].insert(len(b["quick"]) if n is None else max(0, int(n)), new)
                if not new.get("icon"):
                    fresh.append(new)
            elif op == "move":
                dst = _shelf(b, q.get("tab") or t["id"])
                t["items"].remove(it)
                if dst["id"] != "quick":
                    it.pop("src", None)
                n = q.get("index")
                dst["items"].insert(len(dst["items"]) if n is None else max(0, int(n)), it)
            elif op == "icon":
                old = it.get("icon")
                it["icon"] = store_icon(it["id"], base64.b64decode(q["data"].split(",", 1)[-1]))
                it["custom"] = True
                if old:
                    gone = [{"icon": old}]
            else:
                it.pop("custom", None)
                fresh.append(it)
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("bookmarks", b)
    for i in gone:
        forget(i)
    fetch_icons(fresh)
    return {"bookmarks": b, "errors": errors, "added": len(fresh) if op in ("add", "add_many", "import") else 0, "tab": made, "pending": pending()}


# ── 그 밖의 Windows 기능 ──
PICK = """import sys,tkinter as tk
from tkinter import filedialog as f
r=tk.Tk();r.withdraw();r.attributes('-topmost',1);r.update()
p=f.askdirectory(parent=r,title='폴더 고르기') if len(sys.argv)>2 else f.askopenfilename(parent=r,title='프로그램이나 파일 고르기',filetypes=[('프로그램·바로가기·문서','*.exe *.lnk *.url *.bat *.html *.htm *.pdf *.docx *.xlsx *.pptx *.hwp *.hwpx *.txt *.epub'),('모든 파일','*.*')])
open(sys.argv[1],'w',encoding='utf-8').write(p or '')"""


def pick_file(folder=False):
    if MAC:
        return mac.pick(folder)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "pick.txt"
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", PICK, str(out)] + (["dir"] if folder else []), timeout=600, capture_output=True, creationflags=NOWIN)
        if not out.exists():
            print("파일 창 오류:", r.stderr.decode("utf-8", "replace")[-300:])
            raise ValueError("파일 고르기 창을 열지 못했습니다. 파일 위치를 직접 적어 주세요")
        return os.path.normpath(t) if (t := out.read_text("utf-8")) else ""


def drives():
    if MAC:
        return mac.drives()
    out = []
    for d in ([c + ":\\" for c in string.ascii_uppercase] if WIN else ["/"]):
        if WIN:
            import ctypes
            if ctypes.windll.kernel32.GetDriveTypeW(d) != 3:  # 고정 디스크만. 빈 USB·느린 네트워크 드라이브는 제외
                continue
        try:
            u = shutil.disk_usage(d)
        except OSError:
            continue
        if u.total:
            out.append({"name": d.rstrip("\\") or d, "at": d, "total": u.total, "used": u.total - u.free, "free": u.free})
    return out
