"""Home Desk 로컬 서버. 127.0.0.1에서만 열리며 바깥에서는 접속할 수 없다."""
import argparse, base64, datetime as dt, hmac, html, json, mimetypes, os, re, secrets, subprocess, sys, threading, time, traceback, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from hd import VERSION, store
from hd import cal, claudelink, dock, marks, recent, sensors, shortcuts, system, usage, weather

PORT = int(os.environ.get("HOMEDESK_PORT", "5077"))
WEB = Path(__file__).resolve().parent / "web"
TOKEN = secrets.token_urlsafe(24)
ICON_TYPES = {".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml"}


class Tabs:
    """열린 탭을 세어, 모두 닫힌 뒤 잠시 기다렸다가 서버를 끈다."""
    GRACE, STALE, FIRST = 6, 180, 120  # 가려진 탭은 신호가 1분에 한 번으로 줄어들어 STALE을 넉넉히 둔다

    def __init__(self, clock=time.monotonic):
        self.clock, self.seen, self.lock = clock, {}, threading.Lock()
        self.ever, self.empty, self.last = False, clock(), clock()

    def beat(self, tab):
        with self.lock:
            self.ever = True
            self.seen[tab] = self.clock()

    def close(self, tab):
        with self.lock:
            if self.seen.pop(tab, None) is not None and not self.seen:
                self.empty = self.clock()

    def forget(self):
        """독립 창이 꺼졌다. 다른 탭이 살아 있으면 곧 다시 신호를 보낸다."""
        with self.lock:
            self.ever, self.seen, self.empty = True, {}, self.clock()

    def expired(self):
        with self.lock:
            now = self.clock()
            if now - self.last > 30:  # 절전에서 깨어났다. 다시 신호가 올 때까지 기다린다
                self.seen = {k: now for k in self.seen}
                self.empty = now
            self.last = now
            had = bool(self.seen)
            self.seen = {k: t for k, t in self.seen.items() if now - t < self.STALE}
            if self.seen:
                return False
            if had:
                self.empty = now
            return now - self.empty > (self.GRACE if self.ever else self.FIRST)


TABS = Tabs()


class Renew:
    """파일이 새 판으로 바뀌었는데 옛 서버가 살아 있으면, 화면을 열 때 새 서버로 바꾼다. 옛 서버는 새 화면의 요청을 알아듣지 못한다."""

    def __init__(self):
        self.ask, self.done = threading.Event(), threading.Event()

    def due(self):
        try:
            m = re.search(r'VERSION = "([^"]+)"', (Path(__file__).resolve().parent / "hd" / "__init__.py").read_text("utf-8"))
        except OSError:
            return False
        return bool(m) and m[1] != VERSION

    def swap(self, args):
        """새 서버를 켜고 대답할 때까지 기다린다. 이 서버는 자리를 비운 뒤에 불러야 한다."""
        here = Path(__file__).resolve()
        subprocess.Popen([sys.executable, str(here), *args], cwd=str(here.parent), creationflags=shortcuts.NOWIN)
        for _ in range(60):
            if running():
                break
            time.sleep(.25)
        self.done.set()
        time.sleep(1)  # 기다리던 화면에 새 서버로 가라고 답할 틈


RENEW = Renew()


# ── 화면에 보내는 설정: 비공개 주소는 빼고 보낸다 ──
def public_settings():
    s = store.load("settings")
    s["calendars"] = [{k: v for k, v in c.items() if k != "url"} for c in s["calendars"]]
    return s


def num(v, lo, hi):
    v = float(v)
    if not lo <= v <= hi:
        raise ValueError("값이 범위를 벗어났습니다")
    return v


def words(v, n=20):
    return [str(x).strip()[:60] for x in v if str(x).strip()][:n]


CARDS = ("clock", "weather", "bm", "cal", "sto", "ai", "memo", "th", "vid", "res", "web", "rec", "tm")
ADDED = ("web", "rec", "tm")  # 나중에 생긴 카드. 예전 배치에는 자리가 없을 수 있다


def clean_pos(p):
    if p is None:
        return None
    out = {}
    for k in CARDS:
        if k in ADDED and k not in p:
            continue
        a, b, c, d = (int(x) for x in p[k])
        if not (1 <= a < c <= 13 and 1 <= b < d <= 25):
            raise ValueError("카드 배치가 올바르지 않습니다")
        out[k] = [a, b, c, d]
    return out


SIDE = ("threads", "gemini", "claude", "chatgpt")  # 옆 칸과 새 창에 띄울 수 있는 것
PANES = {"threads": 460, "gemini": 620, "claude": 620, "chatgpt": 620, "youtube": 620, "netflix": 760}  # 크롬으로 나란히 열 때의 폭. 옆 칸에는 SIDE만 띄운다
ART = ("art:dawn", "art:nightsea", "art:forest", "art:dune", "art:paper", "art:ink")  # web/bg의 기본 그림
SITES = {"threads": "https://www.threads.com/", "gemini": "https://gemini.google.com/app", "claude": "https://claude.ai/new", "chatgpt": "https://chatgpt.com/", "youtube": "https://www.youtube.com/", "netflix": "https://www.netflix.com/browse"}


def set_settings(q):
    with store.LOCK:
        s = store.load("settings")
        if q.get("theme") in ("light", "dark"):
            s["theme"] = q["theme"]
        if q.get("scale") in (0.9, 1, 1.12, 1.25):
            s["scale"] = q["scale"]
        if "font" in q:
            s["font"] = q["font"] if isinstance(q["font"], str) and re.fullmatch(r"[\w ]{0,40}", q["font"]) else ""
        if "pos" in q:
            s["pos"] = clean_pos(q["pos"])
        if "off" in q:
            s["off"] = [x for x in q["off"] if x in CARDS]
        if "cities" in q:
            s["cities"] = [{"name": str(c["name"])[:40], "lat": num(c["lat"], -90, 90), "lon": num(c["lon"], -180, 180)} for c in q["cities"][:6]]
            if not s["cities"]:
                raise ValueError("도시는 하나 이상 있어야 합니다")
        if q.get("video") in ("", "youtube", "netflix"):
            s["video"] = q["video"]
        if q.get("depth") in ("flat", "soft", "float", "slab", "puffy"):
            s["depth"] = q["depth"]
        if "name" in q:
            s["name"] = " ".join(str(q["name"]).split())[:30] or "Home Desk"
        if "full" in q:
            s["full"] = bool(q["full"])
        if "kinds" in q:
            s["kinds"] = [{"id": str(k.get("id") or store.new_id())[:20], "name": str(k["name"]).strip()[:20] or "종류", "color": color(k.get("color")), "words": words(k.get("words", []))} for k in q["kinds"][:12]]
        if q.get("sites") in shortcuts.PLACES:
            s["sites"] = q["sites"]
        if "deep" in q:
            s["deep"] = bool(q["deep"])
        if "remind" in q:
            r = q["remind"]
            s["remind"] = {"event": int(num(r.get("event", 10), -1, 120)), "ai": bool(r.get("ai"))}
        if "threads" in q:
            t = q["threads"]
            own = (t.get("left") or []) + [460, 900, 1618, 50, 50][len(t.get("left") or []):]
            s["threads"] = {"side": "left" if t.get("side") == "left" else "right", "lefts": [k for k in SIDE if k in (t["lefts"] if isinstance(t.get("lefts"), list) else SIDE if t.get("side") == "left" else [])],
                            "left": [int(num(v, a, b)) for v, (a, b) in zip(own, ((320, 900), (806, 2400), (806, 3600), (10, 90), (10, 90)))], "width": int(num(t.get("width", 460), 320, 900)), "wide": int(num(t.get("wide", 900), 806, 2400)), "broad": int(num(t.get("broad", 1618), 806, 3600)),
                            "open": [k for k in SIDE if k in (t.get("open") or [])], "away": [k for k in SIDE if k in (t.get("away") or [])],
                            **{k: t[k] if t.get(k) in ("stack", "grid", "row") else "stack" for k in ("layout", "layout2")},
                            "cuts": [int(num(x, 10, 90)) for x in (t.get("cuts") or [50] * 4)[:4]],
                            "shares": {k: int(num((t.get("shares") or {}).get(k, 50), 15, 85)) for k in SIDE}, "every": int(num(t.get("every", 600), 0, 3600)), "keywords": words(t.get("keywords", [])),
                            "accounts": [a.lstrip("@") for a in words(t.get("accounts", [])) if re.fullmatch(r"@?[\w.]+", a)]}
        store.save("settings", s)
    return public_settings()


def calendars(q):
    op = q.get("op")
    with store.LOCK:
        s = store.load("settings")
        L = s["calendars"]
        if op == "add":
            url = str(q.get("url", "")).strip()
            if urlsplit(url).scheme not in ("https", "http", "webcal"):
                raise ValueError("https://로 시작하는 iCal 주소를 붙여넣어 주세요")
            L.append({"id": store.new_id(), "name": str(q.get("name") or "캘린더")[:40], "color": color(q.get("color")), "on": True, "url": store.seal(url)})
        else:
            c = next((x for x in L if x["id"] == q.get("id")), None)
            if not c:
                raise ValueError("캘린더를 찾을 수 없습니다")
            if op == "drop":
                L.remove(c)
            elif op == "edit":
                if "on" in q:
                    c["on"] = bool(q["on"])
                if q.get("name"):
                    c["name"] = str(q["name"])[:40]
                if "color" in q:
                    c["color"] = color(q["color"])
        store.save("settings", s)
    return public_settings()


def events(q):
    """직접 적은 일정. 구글 일정은 읽기만 하므로 종류(색)만 따로 기억한다."""
    op = q.get("op")
    with store.LOCK:
        d = store.load("events")
        if op == "kind":
            uid, k = str(q["uid"])[:300], str(q.get("kind") or "")[:20]
            d["kinds"].pop(uid, None)
            if k:
                d["kinds"][uid] = k
        elif op == "drop":
            d["events"] = [e for e in d["events"] if e["id"] != q.get("id")]
            d["kinds"].pop("my-" + str(q.get("id")), None)
        elif op in ("add", "edit"):
            title, clock = str(q.get("title", "")).strip()[:200], r"([01]\d|2[0-3]):[0-5]\d"
            if not title:
                raise ValueError("일정 제목을 적어 주세요")
            if not q.get("date"):
                raise ValueError("날짜를 골라 주세요")
            a, b = day(q["date"]), day(q.get("until")) or day(q["date"])
            s, t = (str(q.get(k) or "") for k in ("start", "end"))
            s = s if re.fullmatch(clock, s) else ""
            t = t if s and re.fullmatch(clock, t) else s
            if (b, t) < (a, s):
                raise ValueError("끝나는 때가 시작보다 빠릅니다")
            row = {"title": title, "date": a, "until": b, "start": s, "end": t, "place": str(q.get("place", "")).strip()[:200],
                   "repeat": q.get("repeat") if q.get("repeat") in ("WEEKLY", "MONTHLY", "YEARLY") else ""}
            if op == "add":
                row["id"] = store.new_id()
                d["events"].append(row)
            else:
                e = next((x for x in d["events"] if x["id"] == q.get("id")), None)
                if not e:
                    raise ValueError("일정을 찾을 수 없습니다")
                e.update(row)
                row = e
            d["kinds"].pop("my-" + row["id"], None)
            if q.get("kind"):
                d["kinds"]["my-" + row["id"]] = str(q["kind"])[:20]
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("events", d)
    return {"events": d["events"]}


def agenda(q):
    s, e = store.load("settings"), store.load("events")
    r = cal.collect(s["calendars"], dt.date.fromisoformat(q["from"]), dt.date.fromisoformat(q["to"]), q.get("force") == "1", e["events"], s["kinds"], e["kinds"])
    return dict(r, mine=e["events"])


STARTUP = Path(os.environ.get("APPDATA") or store.DATA) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Home Desk.lnk"


def autostart(q=None):
    """Windows 시작프로그램에 바로가기를 넣거나 뺀다. 맥은 로그인 항목을 쓴다."""
    if shortcuts.MAC:
        return shortcuts.mac.autostart(None if q is None else bool(q.get("on")))
    if q is not None:
        if sys.platform != "win32":
            raise ValueError("Windows에서만 쓸 수 있습니다")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(store.ROOT / "tools" / "autostart.ps1"), "on" if q.get("on") else "off"],
                           capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode or STARTUP.exists() != bool(q.get("on")):
            raise ValueError("시작프로그램을 바꾸지 못했습니다")
    return {"on": STARTUP.exists()}


def color(v):
    return v if re.fullmatch(r"#[0-9a-fA-F]{6}", str(v or "")) else "#1f4fc4"


def day(v):
    return dt.date.fromisoformat(v).isoformat() if v else ""


def notes(q):
    op = q.get("op")
    with store.LOCK:
        d = store.load("notes")
        L, now = d["notes"], time.time()
        n = next((x for x in L if x["id"] == q.get("id")), None)
        if op in ("add", "edit"):
            text = str(q.get("text", "")).strip()[:50000]
            if not text:
                raise ValueError("메모 내용을 적어 주세요")
            at = str(q.get("time") or "")
            row = {"text": text, "tags": [t.lstrip("#") for t in words(q.get("tags", []), 8)], "due": day(q.get("due")),
                   "time": at if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at) and q.get("due") else "", "pin": bool(q.get("pin")), "edited": now}
            if op == "add":
                L.insert(0, dict(row, id=store.new_id(), done=False, trash=None, made=now))
            elif n:
                n.update(row)
        elif op == "empty":
            d["notes"] = [x for x in L if not x.get("trash")]
        elif not n:
            raise ValueError("메모를 찾을 수 없습니다")
        elif op == "done":
            n["done"] = bool(q.get("value"))
        elif op == "pin":
            n["pin"] = bool(q.get("value"))
        elif op == "trash":
            n["trash"] = now
        elif op == "restore":
            n["trash"] = None
        elif op == "erase":
            L.remove(n)
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("notes", d)
        return d


def subs(q):
    op = q.get("op")
    with store.LOCK:
        d = store.load("subs")
        L = d["subs"]
        if op == "drop":
            d["subs"] = [x for x in L if x["id"] != q.get("id")]
        elif op in ("add", "edit"):
            name = str(q.get("name", "")).strip()[:60]
            if not name:
                raise ValueError("구독 이름을 적어 주세요")
            row = {"name": name, "price": round(num(q.get("price") or 0, 0, 1e9), 2), "cycle": "year" if q.get("cycle") == "year" else "month",
                   "day": int(num(q.get("day") or 1, 1, 31)), "month": int(num(q.get("month") or 1, 1, 12)),
                   "account": str(q.get("account", ""))[:80], "on": bool(q.get("on", True))}
            if op == "add":
                L.append(dict(row, id=store.new_id()))
            else:
                for x in L:
                    if x["id"] == q.get("id"):
                        x.update(row)
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("subs", d)
        return d


def save_usage(q):
    if q.get("ai") not in ("claude", "chatgpt", "gemini"):
        raise ValueError("어느 AI인지 골라 주세요")
    row = {"at": time.time()}
    for k in ("short", "week"):
        w = q.get(k) or {}
        if w.get("pct") not in (None, ""):
            r = str(w.get("reset") or "").strip()[:40]
            row[k] = {"pct": num(w["pct"], 0, 100), "reset": r, "reset_at": usage.reset_time(r) if r else None}
    if len(row) == 1:
        raise ValueError("사용량을 하나 이상 적어 주세요")
    with store.LOCK:
        d = store.load("usage")
        d[q["ai"]] = row
        store.save("usage", d)
    return usage.overview()


def background(q):
    """배경 사진. 원본은 건드리지 않고 화면 크기로 줄인 사본만 data/backgrounds에 둔다."""
    op = q.get("op")
    with store.LOCK:
        s = store.load("settings")
        g = s["bg"]
        if op == "add":
            if len(g["files"]) >= 30:
                raise ValueError("배경 사진은 30장까지 넣을 수 있습니다")
            blob = base64.b64decode(str(q.get("data", "")).split(",", 1)[-1])
            ext = shortcuts.sniff(blob)
            if ext not in (".jpg", ".png", ".webp"):
                raise ValueError("JPG, PNG, WEBP 사진만 쓸 수 있습니다")
            store.ensure()
            name = store.new_id() + ext
            store.write_atomic(store.DATA / "backgrounds" / name, blob)
            g["files"].append(name)
            g["now"] = name
        elif op == "drop" and q.get("name") in g["files"]:
            g["files"].remove(q["name"])
            (store.DATA / "backgrounds" / q["name"]).unlink(missing_ok=True)
            if g["now"] == q["name"]:
                g["now"] = ""
        elif op == "set":
            g["now"] = q["name"] if q.get("name") in (*g["files"], *ART) else ""
            g["daily"] = False
        elif op == "look":
            g["dim"] = int(num(q.get("dim", g["dim"]), 0, 80))
            g["glass"] = int(num(q.get("glass", g["glass"]), 20, 100))
            g["daily"] = bool(q.get("daily", g["daily"])) and bool(g["files"])
        store.save("settings", s)
    return public_settings()


def pages(q):
    """웹 카드에 띄울 것들."""
    op = q.get("op")
    with store.LOCK:
        s = store.load("settings")
        g = s["pages"]
        it = next((x for x in g["list"] if x["id"] == q.get("id")), None)
        if op == "add":
            if len(g["list"]) >= 12:
                raise ValueError("12개까지 넣을 수 있습니다")
            it = shortcuts.page(str(q.get("name", "")), str(q.get("target", "")))
            g["list"].append(it)
            g["now"] = it["id"]
        elif op == "every":
            g["every"] = int(num(q.get("every"), 0, 86400))
        elif op == "off":
            g["now"] = ""
        elif not it:
            raise ValueError("항목을 찾을 수 없습니다")
        elif op == "pick":
            g["now"] = it["id"]
        elif op == "drop":
            g["list"].remove(it)
            if g["now"] == it["id"]:
                g["now"] = g["list"][0]["id"] if g["list"] else ""
        elif op == "open":  # 창 프로그램이 아닐 때: 기본 프로그램이나 브라우저로 연다
            t = shortcuts.local(it["url"])
            if not t:
                raise ValueError("파일이 아닙니다")
            shortcuts.launch({"path": t})
            return public_settings()
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("settings", s)
    return public_settings()


def backup(q=None):
    """다른 드라이브에도 둘지. 프로그램이 있는 드라이브는 함께 고장 나므로 고를 수 없다."""
    def same(a, b):
        try:
            return os.stat(a).st_dev == os.stat(b).st_dev
        except OSError:
            return False
    roots = [d for d in shortcuts.drives() if not same(d["at"], store.DATA)]
    if q is not None:
        at = str(q.get("root") or "")
        if at and at not in [d["at"] for d in roots]:
            raise ValueError("드라이브를 찾을 수 없습니다")
        with store.LOCK:
            s = store.load("settings")
            s["mirror"] = at
            store.save("settings", s)
        store.mirror(now=True)
    return dict(store.mirrored(), drives=[{"name": d["name"], "at": d["at"], "free": d["free"]} for d in roots])


def launch(q):
    it = shortcuts.find(store.load("bookmarks"), q.get("id"))[1]
    if not it or it["kind"] != "app":
        raise ValueError("프로그램을 찾을 수 없습니다")
    shortcuts.launch(it)
    return {"exe": shortcuts.exe_names(it)}


def site(q):
    """즐겨찾기의 사이트를 고른 브라우저로 연다."""
    url, exe = str(q.get("url") or ""), {"chrome": "chrome.exe", "edge": "msedge.exe"}.get(q.get("with"))
    name = {"chrome": "크롬", "edge": "엣지"}.get(q.get("with"))
    if not exe:
        raise ValueError("브라우저를 골라 주세요")
    f = shortcuts.local(url)
    if f and (Path(f).suffix.lower() not in shortcuts.WEBFILE or not Path(f).is_file()):
        raise ValueError("파일을 찾을 수 없습니다: " + f)
    url = Path(f).as_uri() if f else shortcuts.web_item("", url)["url"]
    if shortcuts.MAC:
        if not shortcuts.mac.opened("-a", {"chrome": "Google Chrome", "edge": "Microsoft Edge"}[q["with"]], url):
            raise ValueError(name + "이 설치되어 있지 않습니다" if q["with"] == "chrome" else name + "가 설치되어 있지 않습니다")
        return {}
    path = browser(exe)
    if not path:
        raise ValueError(name + "을 찾지 못했습니다" if q["with"] == "chrome" else name + "를 찾지 못했습니다")
    subprocess.Popen([path, url], close_fds=True)
    return {"exe": [exe[:-4]]}


def dock_threads(q):
    """브라우저 창을 Home Desk 옆에 나란히 놓는다. open이면 창도 직접 연다."""
    site = q.get("pane") if q.get("pane") in SITES else "threads"
    if q.get("open"):
        show(SITES[site], False)
    dock.start("left" if q.get("side") == "left" else "right", site, PANES[site], store.load("settings")["name"])
    return {}


GETS = {
    "state": lambda q: {"settings": public_settings(), "bookmarks": store.load("bookmarks"), "notes": store.load("notes"), "subs": store.load("subs"), "marks": store.load("marks")["marks"],
                        "version": VERSION, "pending": shortcuts.pending()},
    "bookmarks": lambda q: {"bookmarks": store.load("bookmarks"), "pending": shortcuts.pending()},
    "weather": lambda q: weather.forecast(num(q["lat"], -90, 90), num(q["lon"], -180, 180)),
    "geocode": lambda q: weather.geocode(q["q"][:60]),
    "calendar": agenda,
    "storage": lambda q: shortcuts.drives(),
    "usage": lambda q: usage.overview(),
    "claude": lambda q: dict(claudelink.status(), **usage.sources()),
    "system": lambda q: dict(system.usage(), **sensors.read()), "autostart": lambda q: autostart(),
    "recent": lambda q: recent.overview(), "backup": lambda q: backup(), "marks": marks.sources,
    "scan": lambda q: shortcuts.scan("start" if q.get("where") == "start" else "desktop"),
}
POSTS = {
    "settings": set_settings, "calendars": calendars, "events": events, "autostart": autostart, "notes": notes, "subs": subs, "bookmarks": shortcuts.edit,
    "launch": launch, "site": site, "marks": marks.edit, "recent": recent.launch, "recent/folders": recent.folders, "pages": pages, "backup": backup, "dock": dock_threads, "background": background, "pick": lambda q: {"path": shortcuts.pick_file(bool(q.get("folder")))},
    "usage/parse": lambda q: usage.parse_paste(str(q.get("text", ""))[:200000]), "usage": save_usage,
    "claude": lambda q: dict(claudelink.connect() if q.get("on") else claudelink.disconnect(), **usage.sources()),
}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "HomeDesk", "", "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, code, body=b"", kind="application/json; charset=utf-8", cache="no-store", csp=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", cache), ("X-Content-Type-Options", "nosniff"),
                     ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"), ("Cross-Origin-Resource-Policy", "same-origin"),
                     ("Content-Security-Policy", csp or "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        """다른 웹사이트가 이 서버를 몰래 부르지 못하게 막는다."""
        hosts = ("127.0.0.1:%d" % self.server.server_port, "localhost:%d" % self.server.server_port)
        o = self.headers.get("Origin")
        return (self.headers.get("Host") in hosts and (not o or o in ["http://" + h for h in hosts])
                and self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none"))

    def run(self, fn, q):
        try:
            self.send(200, fn(q))
        except ValueError as e:
            m = str(e)
            self.send(400, {"error": m if re.search("[가-힣]", m) else "입력한 값을 확인해 주세요"})
        except (ConnectionError, BrokenPipeError):
            raise
        except Exception as e:
            traceback.print_exc()
            net = isinstance(e, OSError) and not isinstance(e, (FileNotFoundError, PermissionError))
            self.send(502 if net else 500, {"error": "인터넷 연결을 확인해 주세요" if net else "처리하지 못했습니다. 기록은 data/server.log에 있습니다"})

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/api/ping" and self.headers.get("Host", "").startswith("127.0.0.1"):
            return self.send(200, {"app": "HomeDesk", "version": VERSION})
        if not self.allowed():
            return self.send(403, {"error": "허용되지 않은 요청입니다"})
        if u.path.startswith("/api/"):
            fn = GETS.get(u.path[5:])
            if not fn:
                return self.send(404, {"error": "없는 주소입니다"})
            if not self.token(self.headers.get("X-HD-Token")):
                return self.send(403, {"error": "expired"})
            return self.run(fn, {k: v[0] for k, v in parse_qs(u.query).items()})
        if u.path == "/" and RENEW.due():
            RENEW.ask.set()
            RENEW.done.wait(20)
            self.close_connection = True  # 이어 쓰면 새 서버가 아니라 이 서버로 다시 온다
            self.send_response(303)
            for k, v in (("Location", "/"), ("Content-Length", "0"), ("Cache-Control", "no-store"), ("Connection", "close")):
                self.send_header(k, v)
            return self.end_headers()
        if u.path == "/":
            s = store.load("settings")
            page = (WEB / "index.html").read_text("utf-8").replace("%TOKEN%", TOKEN).replace("%V%", VERSION).replace("%DEPTH%", s["depth"]).replace("%NAME%", html.escape(s["name"])).replace("%THEME%", s["theme"]).replace("%SCALE%", str(s["scale"])).replace("%FONT%", s.get("font") or "Pretendard").replace("%OS%", "mac" if shortcuts.MAC else "win")
            if shortcuts.MAC:
                page = page.replace("PC 저장공간", "Mac 저장공간").replace("PC 리소스", "Mac 리소스").replace("바탕화면의 바로가기로", "응용 프로그램의 Home Desk로")
            return self.send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        if u.path.startswith(("/icon/", "/bg/")):
            f = store.DATA / ("icons" if u.path[1] == "i" else "backgrounds") / Path(u.path).name
            if f.suffix in ICON_TYPES and f.is_file():
                return self.send(200, f.read_bytes(), ICON_TYPES[f.suffix], "private, max-age=31536000, immutable", "default-src 'none'; style-src 'unsafe-inline'; sandbox")
            return self.send(404)
        f = (WEB / u.path.replace("/bg-art/", "/bg/", 1).lstrip("/")).resolve()
        if f.is_relative_to(WEB) and f.is_file() and f.name != "index.html":
            kind = "font/woff2" if f.suffix == ".woff2" else "text/javascript" if f.suffix == ".js" else mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self.send(200, f.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""), "private, max-age=31536000" if f.suffix == ".woff2" else "no-cache")
        self.send(404)

    def token(self, t):
        return hmac.compare_digest(str(t or "").encode(), TOKEN.encode())

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 8_000_000 or not self.allowed():
            self.close_connection = True
            return self.send(413 if n > 8_000_000 else 403, {"error": "허용되지 않은 요청입니다"})
        try:
            q = json.loads(self.rfile.read(n) or b"{}")
            assert isinstance(q, dict)
        except (ValueError, AssertionError):
            return self.send(400, {"error": "요청 형식이 올바르지 않습니다"})
        # 탭이 닫힐 때의 신호는 머리말을 붙일 수 없어 본문에 확인값을 담는다
        if not self.token(self.headers.get("X-HD-Token") or q.pop("token", "")):
            return self.send(403, {"error": "expired"})
        name = urlsplit(self.path).path[5:]
        if name in ("heartbeat", "tab-close"):
            (TABS.beat if name == "heartbeat" else TABS.close)(str(q.get("tab"))[:40])
            return self.send(200, {})
        fn = POSTS.get(name)
        self.run(fn, q) if fn else self.send(404, {"error": "없는 주소입니다"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # Windows에서 켜 두면 같은 포트에 서버가 둘 뜬다

    def server_bind(self):  # 원래는 이 컴퓨터의 이름을 찾아본다. 맥에서는 그 일로 로컬 네트워크 허용을 물을 수 있고, 이름은 쓰지 않는다
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, addr):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, addr)


def taskbar():
    """창 프로그램이 갑자기 꺼졌을 때, 전체 화면에서 감춰 둔 Windows 작업 표시줄을 되살린다."""
    if sys.platform != "win32":
        return
    import ctypes
    u = ctypes.WinDLL("user32")
    u.FindWindowExW.argtypes, u.FindWindowExW.restype = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_void_p
    u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    for name in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        h = None
        for _ in range(16):
            h = u.FindWindowExW(None, h, name, None)
            if not h:
                break
            u.ShowWindow(h, 8)


class Watch:
    """서버를 켠 독립 창이 살아 있는지 본다. 창이 갑자기 꺼져도 서버가 남지 않게 한다."""

    def __init__(self, pid):
        self.pid, self.handle = pid, None
        if pid and sys.platform == "win32":
            import ctypes
            self.k = ctypes.WinDLL("kernel32")
            self.k.OpenProcess.argtypes, self.k.OpenProcess.restype = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32], ctypes.c_void_p
            self.k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            self.handle = self.k.OpenProcess(0x100000, 0, pid)

    def gone(self):
        if not self.pid:
            return False
        if sys.platform == "win32":
            dead = not self.handle or self.k.WaitForSingleObject(self.handle, 0) == 0
        else:
            try:
                os.kill(self.pid, 0)
                dead = False
            except OSError:
                dead = True
        if dead:
            self.pid = 0
        return dead


def running():
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return json.loads(op.open("http://127.0.0.1:%d/api/ping" % PORT, timeout=2).read()).get("app") == "HomeDesk"
    except Exception:
        return False


def registry(root, key, name=""):
    import winreg
    try:
        with winreg.OpenKey(getattr(winreg, root), key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return ""


def browser(exe):
    """설치된 브라우저의 위치. 없으면 None."""
    for root in ("HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE") if sys.platform == "win32" else ():
        path = registry(root, "Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe).strip('"')
        if path and os.path.exists(path):
            return path
    return None


def app_browser():
    """주소창 없는 창으로 띄울 브라우저. 기본 브라우저가 크롬이나 엣지면 그것을 쓴다."""
    if sys.platform != "win32":
        return None
    user = registry("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice", "ProgId")
    both = ("msedge.exe", "chrome.exe") if user.startswith("MSEdge") else ("chrome.exe", "msedge.exe")
    return browser(both[0]) or browser(both[1])


def show(url, big=True):
    """별도 창으로 연다. 크롬·엣지를 찾지 못하면 기본 브라우저 탭으로 연다."""
    try:
        if shortcuts.MAC:
            return shortcuts.mac.show(url)
        exe = app_browser()
        if exe:
            subprocess.Popen([exe, "--app=" + url] + (["--start-maximized"] if big else []), close_fds=True)
            return
    except Exception:
        traceback.print_exc()
    webbrowser.open(url)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--auto-exit", action="store_true")
    a.add_argument("--open-browser", action="store_true")
    a.add_argument("--watch-pid", type=int, default=0)
    a = a.parse_args()
    store.ensure()
    was = store.migrate()
    if sys.stdout is None or sys.stderr is None:  # pythonw에는 출력 창이 없다
        log = store.DATA / "server.log"
        try:
            if log.exists() and log.stat().st_size > 1_000_000:
                os.replace(log, log.with_name("server.old.log"))
        except OSError:  # 자리를 넘겨주는 옛 서버가 아직 쓰고 있다
            pass
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
    url = "http://127.0.0.1:%d/" % PORT
    if running():
        if a.open_browser:
            show(url)
        return 0
    try:
        srv = Server(("127.0.0.1", PORT), Handler)
    except OSError as e:
        print("포트 %d을 열지 못했습니다. %s을 실행한 뒤 다시 켜 주세요." % (PORT, "mac/stop.sh" if shortcuts.MAC else "HomeDesk_종료.bat"), e)
        return 1
    print(dt.datetime.now().isoformat(timespec="seconds"), "Home Desk", VERSION, "시작", url)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=lambda: (_quiet(store.backup_daily), _quiet(shortcuts.refresh if was < 6 else shortcuts.heal)), daemon=True).start()
    if a.open_browser:
        show(url)
    watch, day = Watch(a.watch_pid), dt.date.today()
    try:
        while not (a.auto_exit and TABS.expired()):
            if day != dt.date.today():  # 며칠씩 켜 두어도 날마다 백업한다
                day = dt.date.today()
                threading.Thread(target=_quiet, args=(store.backup_daily,), daemon=True).start()
            if watch.gone():
                _quiet(taskbar)
                TABS.forget()
            if RENEW.ask.wait(1):
                break
    except KeyboardInterrupt:
        pass
    with store.LOCK:  # 저장 중이면 끝날 때까지 기다린다
        srv.shutdown()
    print(dt.datetime.now().isoformat(timespec="seconds"), "새 판으로 바꿔 켭니다" if RENEW.ask.is_set() else "종료")
    if RENEW.ask.is_set():
        srv.server_close()
        RENEW.swap((["--auto-exit"] if a.auto_exit else []) + (["--watch-pid", str(watch.pid)] if watch.pid else []))
    return 0


def _quiet(fn):
    try:
        fn()
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    sys.exit(main())
