"""최근 파일 카드: 고른 폴더에서 최근에 고친 파일과, Windows가 적어 두는 '최근 항목'을 합친다. 문서·그림·영상 같은 파일만 고르며 목록은 저장하지 않는다."""
import hashlib, os, threading, time
from collections import deque
from pathlib import Path
from . import peicon, shortcuts, store

KINDS = {  # 여기 없는 종류(프로그램, 스크립트 등)는 목록에 나오지 않는다
    "문서": "doc docx hwp hwpx odt rtf pdf epub ppt pptx key pages md txt idml indd",
    "표": "xls xlsx csv tsv numbers ods",
    "그림": "png jpg jpeg gif webp svg bmp tif tiff heic psd ai clip",
    "영상·소리": "mp4 mov mkv avi webm mp3 wav flac m4a aac ogg srt vtt",
    "그 밖": "html htm zip 7z rar",
}
KIND = {"." + e: k for k, v in KINDS.items() for e in v.split()}
SKIP = {"node_modules", "__pycache__", "venv", "appdata", "$recycle.bin", "system volume information"}
_cache, _lock = {"at": 0, "rows": [], "folders": None}, threading.Lock()


def key(path):
    return hashlib.sha1(os.path.normcase(str(path)).encode("utf-8", "replace")).hexdigest()[:16]


def watched():
    """살펴볼 폴더. 정하지 않았으면 Windows의 바탕화면·문서·다운로드. 맥은 폴더마다 허용을 물으므로 직접 고른 것만 본다."""
    got = store.load("settings")["recent"]
    return [Path(p) for p in got] if got is not None else [p for w in ("mydesk", "docs", "downloads") for p in shortcuts.folders(w)]


def walk(folders, seconds=6, most=120000, depth=7):
    """바깥 폴더부터 훑는다. 폴더가 아주 커도 정한 시간과 개수에서 멈춘다."""
    end, n, todo, out, seen = time.monotonic() + seconds, 0, deque((str(f), 0) for f in folders), [], set()
    while todo and n < most and time.monotonic() < end:
        at, d = todo.popleft()
        if os.path.normcase(at) in seen:
            continue
        seen.add(os.path.normcase(at))
        try:
            with os.scandir(at) as rows:
                for e in rows:
                    n += 1
                    if e.name[0] in ".~$" or e.name.lower() in SKIP or e.is_symlink():
                        continue
                    if e.is_dir():
                        if d < depth:
                            todo.append((e.path, d + 1))
                    elif os.path.splitext(e.name)[1].lower() in KIND:
                        s = e.stat()
                        if not getattr(s, "st_file_attributes", 0) & 2:  # 숨긴 파일
                            out.append((s.st_mtime, Path(e.path)))
        except OSError:
            continue
    return out


def row(at, t):
    return {"id": key(t), "name": t.name, "folder": t.parent.name or str(t.parent), "path": str(t), "kind": KIND[t.suffix.lower()], "at": at}


def read(limit=80, fresh=100):
    """최근에 고치거나 연 것부터."""
    with _lock:
        now = [str(p) for p in watched()]
        if time.monotonic() - _cache["at"] > fresh or _cache["folders"] != now or not _cache["at"]:
            best = {}
            for at, t in walk(now) + opened():
                k = key(t)
                if k not in best or best[k][0] < at:
                    best[k] = (at, t)
            _cache.update(at=time.monotonic(), folders=now, rows=[row(*x) for x in sorted(best.values(), key=lambda x: -x[0])[:limit]])
        return _cache["rows"]


def opened():
    """Windows의 최근 항목. 지워졌거나 네트워크에 있는 파일은 뺀다(꺼진 네트워크 폴더를 기다리지 않는다)."""
    out = []
    for base in shortcuts.folders("recent"):
        links = []
        for p in base.glob("*.lnk"):
            try:
                links.append((p.stat().st_mtime, p))
            except OSError:
                continue
        for at, p in sorted(links, key=lambda x: -x[0])[:400]:
            try:
                t = Path(peicon.read_lnk(p)["target"])
            except (OSError, ValueError):
                continue
            if t.suffix.lower() in KIND and not str(t).startswith("\\\\") and t.is_file():
                out.append((at, t))
            if len(out) >= 80:
                break
    return out


def overview():
    return {"files": [{k: v for k, v in x.items() if k != "path"} for x in read()], "folders": [str(p) for p in watched()]}


def folders(q):
    """살펴볼 폴더를 더하거나 뺀다."""
    now = [str(p) for p in watched()]
    at = str(q.get("path") or "").strip().strip('"')
    if q.get("op") == "drop":
        now = [p for p in now if p != at]
    else:
        p = Path(at).expanduser()
        if not p.is_absolute() or not p.is_dir():
            raise ValueError("폴더를 찾을 수 없습니다: " + at)
        if len(now) >= 8:
            raise ValueError("폴더는 8곳까지 넣을 수 있습니다")
        if str(p) not in now:
            now.append(str(p))
    with store.LOCK:
        s = store.load("settings")
        s["recent"] = now
        store.save("settings", s)
    return overview()


def launch(q):
    """화면이 보낸 것은 번호뿐이다. 지금 목록에 있는 파일만 연다."""
    got = next((x for x in read(fresh=600) if x["id"] == q.get("id")), None)
    if not got:
        raise ValueError("파일을 찾을 수 없습니다. 옮겼거나 지웠을 수 있습니다")
    item = {"path": got["path"]}
    shortcuts.launch(item)
    return {"exe": shortcuts.exe_names(item)}
