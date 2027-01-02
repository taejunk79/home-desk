"""사이트 즐겨찾기: 크롬과 엣지가 이 PC에 적어 둔 즐겨찾기를 읽어 온다. 읽기만 하고, 비밀번호나 방문 기록은 보지 않는다."""
import json, os, sys, time
from pathlib import Path
from urllib.parse import urlsplit
from . import store

MOST = 5000


def roots():
    at = os.environ.get("HOMEDESK_BROWSERS")
    if at:
        return [("chrome", "크롬", Path(at) / "chrome"), ("edge", "엣지", Path(at) / "edge")]
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return [("chrome", "크롬", base / "Google" / "Chrome" / "User Data"), ("edge", "엣지", base / "Microsoft" / "Edge" / "User Data")]
    base = Path.home() / "Library" / "Application Support"
    return [("chrome", "크롬", base / "Google" / "Chrome"), ("edge", "엣지", base / "Microsoft Edge")]


def web(url):
    return urlsplit(url).scheme in ("http", "https") and len(url) < 4000


def flat(file):
    """폴더 이름과 함께 한 줄로 편다. 폴더 안의 폴더는 '위 / 아래'로 적는다."""
    out = []

    def go(node, path):
        for x in node.get("children") or []:
            if x.get("type") == "folder":
                go(x, path + [str(x.get("name") or "이름 없음").strip()[:60]])
            elif x.get("type") == "url" and web(str(x.get("url") or "")):
                out.append({"name": " ".join(str(x.get("name") or "").split())[:120] or urlsplit(x["url"]).hostname, "url": x["url"], "folder": " / ".join(path)[:200]})
    tree = json.loads(Path(file).read_text("utf-8")).get("roots") or {}
    for k, name in (("bookmark_bar", "즐겨찾기 모음"), ("other", "기타 즐겨찾기"), ("synced", "모바일 즐겨찾기")):
        go(tree.get(k) or {}, [] if k == "bookmark_bar" else [name])
    for x in out:
        x["folder"] = x["folder"] or "즐겨찾기 모음"
    return out


def profiles():
    out = []
    for key, name, base in roots():
        for f in sorted(base.glob("*/Bookmarks")) if base.is_dir() else []:
            who = f.parent.name
            out.append({"id": key + ":" + who, "name": name, "who": "기본 프로필" if who == "Default" else who.replace("Profile", "프로필"), "file": f})
    return out


def source(pid):
    p = next((x for x in profiles() if x["id"] == pid), None)
    if not p:
        raise ValueError("브라우저의 즐겨찾기를 찾지 못했습니다")
    try:
        return p, flat(p["file"])
    except (OSError, ValueError, AttributeError):
        raise ValueError("즐겨찾기 파일을 읽지 못했습니다. 브라우저를 닫고 다시 해 보세요")


def sources(q):
    """가져오기 창에 보일 것. id를 주면 그 안의 폴더와 개수."""
    if not q.get("id"):
        return [{k: p[k] for k in ("id", "name", "who")} for p in profiles()]
    have, n = {m["url"] for m in store.load("marks")["marks"]}, {}
    for x in source(q["id"])[1]:
        a = n.setdefault(x["folder"], {"folder": x["folder"], "all": 0, "new": 0})
        a["all"] += 1
        a["new"] += x["url"] not in have
    return list(n.values())


def edit(q):
    op = q.get("op")
    rows = source(q.get("from"))[1] if op == "import" else []
    with store.LOCK:
        d = store.load("marks")
        L, added = d["marks"], 0
        have = {m["url"] for m in L}
        if op == "import":
            want = set(q.get("folders") or [])
            for x in rows:
                if x["folder"] in want and x["url"] not in have and len(L) < MOST:
                    have.add(x["url"])
                    L.append(dict(x, id=store.new_id()))
                    added += 1
        elif op == "add":
            url = str(q.get("url") or "").strip()
            if not web(url):
                raise ValueError("사이트 주소만 넣을 수 있습니다")
            if len(L) >= MOST:
                raise ValueError("즐겨찾기가 너무 많습니다")
            if url not in have:
                L.insert(0, {"id": store.new_id(), "name": " ".join(str(q.get("name") or "").split())[:120] or urlsplit(url).hostname, "url": url, "folder": str(q.get("folder") or "내가 더한 것")[:200], "at": time.time()})
                added = 1
        elif op == "drop":
            d["marks"] = [m for m in L if m["id"] != q.get("id") and m["url"] != q.get("url")]
        elif op == "drop_folder":
            d["marks"] = [m for m in L if m["folder"] != q.get("folder")]
        elif op == "rename":
            m = next((m for m in L if m["id"] == q.get("id")), None)
            name = " ".join(str(q.get("name") or "").split())[:120]
            if not m or not name:
                raise ValueError("이름을 적어 주세요")
            m["name"] = name
        else:
            raise ValueError("알 수 없는 요청입니다")
        store.save("marks", d)
    return {"marks": d["marks"], "added": added}
