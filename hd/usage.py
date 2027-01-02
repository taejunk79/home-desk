"""AI 사용량. 이 PC에 남은 기록을 읽거나, 붙여넣은 사용량 화면을 해석한다. 로그인 정보는 쓰지 않는다."""
import datetime as dt, json, math, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
from . import store

LEFT = r"(?:남음|남아|남았|remaining|left)"


def percent(line):
    """한 줄의 '사용한 %'. '97% 남음'은 3%로 뒤집는다."""
    m = re.search(r"(\d{1,3}(?:\.\d+)?)\s*[%％]\s*(.{0,14})", line)
    if not m or float(m[1]) > 100:
        return None
    v, after, before = float(m[1]), m[2].lower(), line[:m.start()].lower()
    left = re.match(r"(?:가|이|정도)?\s*" + LEFT, after) or (
        re.search(r"(?:남은 (?:사용량|한도|양)|remaining)\s*:?\s*$", before) and not re.match(r"사용|used", after))
    return round(100 - v if left else v, 1)


def reset_text(line, loose=False):
    """긴 안내문은 버리고 시각이나 남은 시간만 남긴다."""
    if not loose and not re.search(r"초기화|재설정|리셋|갱신|reset", line, re.I):
        return None
    t = r"(?:오전|오후)\s*\d{1,2}:\d{2}"
    mon = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*\d{1,2}"
    for pat in (r"\d{1,2}월\s*\d{1,2}일(?:\s*\(?[월화수목금토일](?:요일)?\)?)?(?:\s*(?:%s|\d{1,2}:\d{2}))?" % t,
                r"(?:\d+일\s*)?\d+시간(?:\s*\d+분)?\s*(?:후|뒤|남음)", r"\d+일\s*(?:후|뒤|남음)", r"\d+분\s*(?:후|뒤|남음)",
                r"(?<![가-힣])\(?[월화수목금토일](?:요일)?\)?\s*%s" % t, t,
                r"in\s+(?:\d+\s*(?:days?|d)\s*)?(?:\d+\s*(?:hours?|hrs?|h)\s*)?(?:\d+\s*(?:minutes?|mins?|m)\b)?",
                mon + r"(?:,?\s*(?:at\s*)?\d{1,2}(?::\d{2})?\s*[AP]M)?",
                r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s*)?\d{1,2}(?::\d{2})?\s*[AP]M", r"\b\d{1,2}:\d{2}\b"):
        m = re.search(pat, line, 0 if "남음" in pat else re.I)
        if m and re.search(r"\d", m[0]):
            return re.sub(r"\s+", " ", m[0].replace("(", " ").replace(")", " ")).strip()
    return None


MONTHS, DAYS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _dated(text, now):
    """'1월 6일 오후 8:35', 'Jan 6, 8:35 PM', '목요일 오후 4:00', 'Thu 4:00 PM'. 시각까지 있을 때만 바꾼다."""
    clock = r"(?:(오전|오후)\s*)?(\d{1,2})(?::(\d{2}))?\s*([AP]M)?"
    m = re.fullmatch(r"(?:(\d{1,2})월\s*(\d{1,2})일(?:\s*[월화수목금토일](?:요일)?)?|([a-z]{3})[a-z]*\.?\s*(\d{1,2}),?|([월화수목금토일])(?:요일)?|([a-z]{3})[a-z]*)\s*(?:at\s*)?" + clock, text, re.I)
    if not m or not (m[7] or m[9] or m[10]):
        return None
    h, mi, half = int(m[8]), int(m[9] or 0), {"오전": "A", "오후": "P"}.get(m[7]) or (m[10] or "").upper()[:1]
    if half:
        h = h % 12 + (12 if half == "P" else 0) if h <= 12 else 99
    try:
        t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
        if m[5] or m[6]:
            want = "월화수목금토일".index(m[5]) if m[5] else DAYS.index(m[6].lower())
            t += dt.timedelta(days=(want - t.weekday()) % 7)
            return (t if t > now else t + dt.timedelta(days=7)).timestamp()
        t = t.replace(month=int(m[1]) if m[1] else MONTHS.index(m[3].lower()) + 1, day=int(m[2] or m[4]))
        far = (t - now).days  # 연말·연초에는 해가 적히지 않은 날짜가 앞뒤 해의 것일 수 있다. 막 지난 날짜는 그대로 두어 '초기화됨'으로 본다
        return t.replace(year=t.year + (far < -180) - (far > 180)).timestamp()
    except ValueError:
        return None


def reset_time(text, now=None):
    """'3시간 후', '오후 4:35', '1월 6일 오후 8:35' 같은 표현을 시각으로 바꾼다. 시각이 없는 날짜는 바꾸지 않는다."""
    now = now or dt.datetime.now()
    t = _dated(text, now)
    if t:
        return t
    m = re.fullmatch(r"(?:(\d+)일)?\s*(?:(\d+)시간)?\s*(?:(\d+)분)?\s*(?:후|뒤|남음)", text)
    if not m:
        m = re.fullmatch(r"in\s+(?:(\d+)\s*d\w*)?\s*(?:(\d+)\s*h\w*)?\s*(?:(\d+)\s*m\w*)?", text, re.I)
    if m and any(m.groups()):
        d, h, mi = (int(x or 0) for x in m.groups())
        return (now + dt.timedelta(days=d, hours=h, minutes=mi)).timestamp()
    h = mi = None
    m = re.fullmatch(r"(오전|오후)\s*(\d{1,2}):(\d{2})", text)
    if m:
        h, mi = int(m[2]) % 12 + (12 if m[1] == "오후" else 0), int(m[3])
    else:
        m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([AP])M", text, re.I)
        if m:
            h, mi = int(m[1]) % 12 + (12 if m[3].upper() == "P" else 0), int(m[2] or 0)
    if h is None or h > 23 or mi > 59:
        return None
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    return (t if t > now else t + dt.timedelta(days=1)).timestamp()


def parse_paste(text):
    """붙여넣은 화면에서 5시간(세션)·주간 사용량을 찾는다."""
    found, label, loose, pending = {}, None, [], None
    short, week = r"5\s*시간|현재 세션|세션 사용|current session|5[\s-]*hours?\b|\b5h\b", r"주간|매주|7일|weekly|모든 모델|all models|current week"
    other = r"(?:sonnet|opus|haiku|fable|소네트|오푸스).{0,8}(?:only|전용|만)|추가 사용|extra usage|코드 검토|code review"
    for line in (x.strip() for x in text.splitlines()):
        if not line:
            continue
        mark = "other" if re.search(other, line, re.I) else "week" if re.search(week, line, re.I) else "short" if re.search(short, line, re.I) else None
        when, p = reset_text(line), percent(line)
        if mark and not (when and mark == "short" and re.search(r"5\s*시간.{0,6}(?:후|뒤)", line)):
            if mark != label:
                pending = None
            label = mark
        if when:
            slot = found.get(label)
            if slot is not None and not slot["reset"]:
                slot["reset"] = when
            else:
                pending = when
        if p is None:
            continue
        if label is None:
            loose.append({"pct": p, "reset": pending or ""})
            pending = None
        elif label != "other" and label not in found:
            found[label] = {"pct": p, "reset": pending or ""}
            pending = None
    for k in ("short", "week"):
        if k not in found and loose:
            found[k] = loose.pop(0)
    return {"short": found.get("short"), "week": found.get("week")}


def _label(mins):
    return "5시간" if mins and mins <= 400 else "주간" if mins and mins <= 11000 else "월간" if mins else "한도"


def _window(label, pct, reset):
    now = time.time()
    if reset and reset < now:
        return {"label": label, "pct": 0, "reset": None, "renewed": True}
    return {"label": label, "pct": round(float(pct), 1), "reset": reset}


def codex_homes():
    """~/.codex, $CODEX_HOME, ~/.codex_* 를 모두 본다(handoff-band와 같은 범위)."""
    c = [Path.home() / ".codex"] + ([Path(os.environ["CODEX_HOME"])] if os.environ.get("CODEX_HOME") else [])
    return [p for p in c + sorted(Path.home().glob(".codex_*")) if p.is_dir()]


def _codex_windows(lim, at):
    wins = []
    for k in ("primary", "secondary"):
        w = lim.get(k)
        if w and w.get("used_percent") is not None:
            r = w.get("resets_at") or (at + w["resets_in_seconds"] if w.get("resets_in_seconds") is not None else None)
            wins.append(_window(_label(w.get("window_minutes")), w["used_percent"], r))
    return wins


CODEX_EVERY = 4 * 60
_codex, _codex_lock = {"tried": 0, "at": 0, "limits": None}, threading.Lock()


def _codex_ask(home, wait=15):
    """Codex에 지금 한도를 묻는다(codex app-server). 모델을 부르지 않아 한도가 들지 않는다."""
    exe = shutil.which("codex")
    if not exe:
        return None
    hide, answer = getattr(subprocess, "CREATE_NO_WINDOW", 0), []
    p = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                         errors="replace", cwd=home, env=dict(os.environ, CODEX_HOME=str(home)), creationflags=hide)

    def talk():
        def send(m):
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
        try:
            send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "home-desk", "version": "1"}}})
            for line in p.stdout:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                if d.get("id") == 1:
                    send({"method": "initialized"})
                    send({"id": 2, "method": "account/rateLimits/read"})
                elif d.get("id") == 2:
                    answer.append(d.get("result"))
                    return
        except (OSError, ValueError):
            pass
    t = threading.Thread(target=talk, daemon=True)
    t.start()
    t.join(wait)
    try:
        if not answer:
            raise subprocess.TimeoutExpired(exe, wait)
        p.stdin.close()  # 입력을 닫으면 스스로 끝난다
        p.wait(3)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        if os.name == "nt":  # codex.cmd가 다른 프로세스를 띄우므로 함께 끝낸다
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=hide)
        else:
            p.kill()
    return answer[0] if answer else None


def parse_codex(result):
    """app-server의 답을 기록 파일과 같은 모양으로 바꾼다. 쓸 값이 없으면 None."""
    rl = result.get("rateLimits") if isinstance(result, dict) else None
    if not isinstance(rl, dict) or rl.get("limitId") not in (None, "codex"):
        return None
    out = {}
    for k in ("primary", "secondary"):
        w = rl.get(k)
        if isinstance(w, dict) and isinstance(w.get("usedPercent"), (int, float)):
            out[k] = {"used_percent": w["usedPercent"], "window_minutes": w.get("windowDurationMins"), "resets_at": w.get("resetsAt")}
    return out or None


def _codex_refresh(home):
    try:
        got = parse_codex(_codex_ask(home))
        if got:
            _codex.update(at=time.time(), limits=got)
        else:
            print("Codex에서 한도를 읽지 못했습니다. 기록에 남은 값을 씁니다")
    except (OSError, subprocess.SubprocessError) as e:
        print("Codex 실행 오류:", type(e).__name__)


def codex():
    """Codex에 직접 물은 값과 기록에 남은 값 가운데 새것. 직접 묻는 데 몇 초 걸리므로 화면은 기다리지 않는다."""
    log = codex_log()
    home = log["home"] if log else next((h for h in codex_homes() if (h / "auth.json").exists()), None)
    if home and not 0 <= time.time() - _codex["tried"] < CODEX_EVERY and _codex_lock.acquire(blocking=False):
        _codex["tried"] = time.time()

        def job():
            try:
                _codex_refresh(home)
            finally:
                _codex_lock.release()
        threading.Thread(target=job, daemon=True).start()
    live = None
    if _codex["limits"]:
        live = {"at": _codex["at"], "source": "Codex", "windows": _codex_windows(_codex["limits"], _codex["at"])}
    if log:
        log = {k: v for k, v in log.items() if k != "home"}
    return max((x for x in (live, log) if x), key=lambda x: x["at"], default=None)


def codex_log(home=None):
    files = []
    for h in [Path(home)] if home else codex_homes():
        for p in (h / "sessions").rglob("*.jsonl"):
            try:
                files.append((p.stat().st_mtime, p, h))
            except OSError:
                pass
    best = None
    for mt, p, h in sorted(files, key=lambda x: x[0], reverse=True)[:12]:
        if best and mt < best["at"]:
            break
        try:
            with open(p, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 3_000_000))
                lines = f.read().split(b"\n")
        except OSError:
            continue
        for raw in reversed(lines):
            if b'"rate_limits"' not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            body = row.get("payload") or row
            lim = body.get("rate_limits") or (body.get("info") or {}).get("rate_limits")
            if not isinstance(lim, dict) or lim.get("limit_id") not in (None, "codex"):
                continue
            try:
                at = dt.datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).timestamp()
            except (KeyError, ValueError):
                at = mt
            wins = _codex_windows(lim, at)
            if wins:
                if not best or at > best["at"]:
                    best = {"at": at, "source": "Codex 기록", "windows": wins, "home": h}
                break
    return best


# ── handoff-band와 함께 쓰는 값 ──
def band_dir():
    return Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "handoff-band"


def _epoch(v):
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e12 else float(v)
    try:
        t = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
        return t if t > 86400 else None  # 1970년은 아직 시작하지 않은 한도를 뜻한다
    except ValueError:
        return None


KINDS = {"five_hour": "5시간", "seven_day": "주간"}


def claude_file():
    """띠가 Claude 한도를 적는 자리. Claude 앱이 LOCALAPPDATA에 쓴 파일은 윈도우가 앱 전용 폴더로 돌려 여기서 보이지 않으므로 사용자 폴더를 쓴다."""
    return Path.home() / ".handoff-band" / "claude-usage.json"


def band_claude():
    """띠가 적어 둔 Claude 한도. 없거나 읽지 못하면 비워 두고 다음에 다시 읽는다."""
    try:
        d = json.loads(claude_file().read_text("utf-8-sig"))
        at, rows = _epoch(d["at"]), list(d["limits"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    got = {}
    for x in rows:
        try:
            pct = float(x["percentUsed"])
            if x["kind"] in KINDS and not x.get("none") and math.isfinite(pct):
                got[x["kind"]] = _window(KINDS[x["kind"]], max(0, min(100, pct)), _epoch(x.get("resetsAt")))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    wins = [got[k] for k in KINDS if k in got]
    return {"at": at, "source": "handoff-band", "windows": wins} if wins and at else None


GEMINI_EVERY = 10 * 60
_agy = threading.Lock()


def parse_agy(text):
    """agy /usage 출력에서 Gemini 묶음만 읽어 [종류, 사용 %, 초기화 시각]으로 바꾼다."""
    rows = []
    for line in text.splitlines():
        c = [x.strip() for x in line.split("\t")]
        m = re.match(r"(five hour|weekly) limit remaining$", c[1].lower()) if len(c) > 2 and c[0].lower() == "gemini models" else None
        try:
            left = float(c[2].rstrip("%")) if m else math.nan
        except ValueError:
            continue
        if math.isfinite(left):
            rows.append(["five_hour" if m[1] == "five hour" else "seven_day", round(max(0, min(100, 100 - left)), 1), c[3] if len(c) > 3 else None])
    return rows


def agy_exe():
    exe = shutil.which("agy") or str(Path.home() / "AppData/Local/agy/bin/agy.exe")
    return exe if os.path.exists(exe) else None


def _run_agy(cache, old):
    exe = agy_exe()
    if not exe:
        return
    rows = []
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="agy-", dir=cache.parent, **({"ignore_cleanup_errors": True} if sys.version_info >= (3, 10) else {})) as work:
            r = subprocess.run([exe, "--print", "/usage", "--output-format", "text", "--print-timeout", "40s",
                                "--log-file", str(cache.parent / "agy.log")], cwd=work, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = parse_agy(r.stdout or "")
        if not rows:
            print("agy에서 Gemini 사용량을 읽지 못했습니다")
    except (OSError, subprocess.SubprocessError) as e:
        print("agy 실행 오류:", type(e).__name__)
    now = time.time()
    # 실패하면 앞 값을 그대로 두고 물어본 시각만 남겨, 10분 안에 거듭 부르지 않는다
    store.write_atomic(cache, json.dumps({"at": now, "tried": now, "rows": rows} if rows else dict(old, tried=now)).encode("utf-8"))


def gemini():
    cache, d = band_dir() / "gemini-usage.json", {}
    try:
        d = json.loads(cache.read_text("utf-8"))
    except (OSError, ValueError):
        pass
    at = d.get("at") or 0
    if not 0 <= time.time() - (d.get("tried") or at) < GEMINI_EVERY and _agy.acquire(blocking=False):
        def job():
            try:
                _run_agy(cache, d)
            finally:
                _agy.release()
        threading.Thread(target=job, daemon=True).start()  # 6초쯤 걸리므로 화면은 기다리지 않는다
    wins = [_window(KINDS[r[0]], r[1], _epoch(r[2]) if r[2] else None) for r in d.get("rows") or [] if r[0] in KINDS and r[1] != "none"]
    return {"at": at, "source": "agy", "windows": wins} if wins else None


def sources():
    """Claude 값이 어디까지 들어왔는지와 Codex·agy가 이 PC에 있는지. 안 나올 때 화면에서 바로 원인을 알 수 있게 한다."""
    a, b = _statusline(), band_claude()
    return {"terminal": a["at"] if a else None, "band": b["at"] if b else None, "band_file": claude_file().exists(),
            "codex": bool(shutil.which("codex")), "agy": bool(agy_exe())}


def claude():
    a, b = _statusline(), band_claude()
    return max((x for x in (a, b) if x), key=lambda x: x["at"], default=None)


def _statusline():
    p = store.DATA / "claude-usage.json"
    try:
        d = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    wins = []
    for k, label in (("five_hour", "5시간"), ("seven_day", "주간")):
        w = (d.get("rate_limits") or {}).get(k)
        if w and w.get("used_percentage") is not None:
            wins.append(_window(label, w["used_percentage"], w.get("resets_at")))
    return {"at": d.get("at", 0), "source": "Claude Code", "windows": wins} if wins else None


def manual(d):
    wins = []
    for k, label in (("short", "5시간"), ("week", "주간")):
        w = d.get(k)
        if w:
            x = _window(label, w["pct"], w.get("reset_at"))
            if not x.get("renewed"):
                x["text"] = w.get("reset", "")
            wins.append(x)
    return {"at": d["at"], "source": "직접 입력", "windows": wins} if wins else None


def overview():
    saved, out = store.load("usage"), {}
    for k, auto in (("claude", claude), ("chatgpt", codex), ("gemini", gemini)):
        try:
            a = auto()
        except Exception as x:
            print("사용량 기록을 읽지 못했습니다:", k, x)
            a = None
        m = manual(saved[k]) if saved.get(k) else None
        out[k] = max((x for x in (a, m) if x), key=lambda x: x["at"], default=None)
    return out
