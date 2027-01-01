"""iCal(.ics) 읽기. 구글 캘린더 비공개 주소 여러 개를 합치며, 하나가 실패해도 나머지는 보여 준다."""
import datetime as dt, hashlib, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from dateutil import tz
from dateutil.rrule import rrulestr
from . import net, store

_mem, _lock = {}, threading.Lock()
TTL = 600


def _lines(text):
    return re.sub(r"\r?\n[ \t]", "", text).replace("\r\n", "\n").split("\n")


def _prop(line):
    m = re.match(r'([A-Za-z0-9-]+)((?:;[^=;:]+=(?:"[^"]*"|[^;:]*)(?:,(?:"[^"]*"|[^;:,]*))*)*):(.*)$', line)
    if not m:
        return None
    params = {k.upper(): v.strip('"') for k, v in re.findall(r';([^=;:]+)=("[^"]*"|[^;:]*)', m[2])}
    return m[1].upper(), params, m[3]


def _text(v):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1] in "nN" else m[1], v).strip()


def _when(params, v, default=None):
    """(값, 종일 여부). 시간대가 없으면 캘린더 기본 시간대, 그것도 없으면 PC 시간대."""
    v = v.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        return dt.datetime.strptime(v[:8], "%Y%m%d"), True
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        return d.replace(tzinfo=tz.UTC), False
    return d.replace(tzinfo=(tz.gettz(params["TZID"]) if params.get("TZID") else None) or default or tz.tzlocal()), False


def _dur(v):
    m = re.match(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", v.strip())
    if not m:
        return None
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def parse(text, start, end):
    """start(포함)~end(제외) 날짜에 걸치는 일정을 PC 시간대로 펼쳐 돌려준다."""
    if "BEGIN:VCALENDAR" not in text[:3000]:
        raise ValueError("iCal 형식이 아닙니다")
    events, cur, depth, default = [], None, 0, None
    for line in _lines(text):
        if line.startswith("BEGIN:"):
            kind = line[6:].strip()
            if kind == "VEVENT":
                cur, depth = {"EX": []}, 0
            elif cur is not None:
                depth += 1
            continue
        if line.startswith("END:"):
            if line[4:].strip() == "VEVENT" and cur is not None:
                events.append(cur)
                cur = None
            elif cur is not None:
                depth -= 1
            continue
        p = _prop(line)
        if not p:
            continue
        if cur is None:
            if p[0] == "X-WR-TIMEZONE":
                default = tz.gettz(p[2].strip())
        elif depth == 0:
            cur["EX"].append(p) if p[0] == "EXDATE" else cur.setdefault(p[0], p)
    local = tz.tzlocal()
    lo, hi = dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time())
    moved = {}
    for e in events:
        if "RECURRENCE-ID" in e and "UID" in e:
            r = e["RECURRENCE-ID"]
            try:
                moved.setdefault(e["UID"][2], set()).add(_key(*_when(r[1], r[2], default)))
            except ValueError:
                pass
    out = []
    for e in events:
        try:
            out += _expand(e, lo, hi, local, moved, default)
        except Exception as x:
            print("일정 하나를 건너뜁니다:", type(x).__name__, x)
    return out


def _key(d, allday):
    return d.strftime("%Y%m%d") if allday else d.astimezone(tz.UTC).strftime("%Y%m%dT%H%M")


def _expand(e, lo, hi, local, moved, default):
    if "DTSTART" not in e or e.get("STATUS", ("", "", ""))[2].upper() == "CANCELLED":
        return []
    s, allday = _when(e["DTSTART"][1], e["DTSTART"][2], default)
    if "DTEND" in e:
        length = _when(e["DTEND"][1], e["DTEND"][2], default)[0] - s
    else:
        length = (_dur(e["DURATION"][2]) if "DURATION" in e else None) or dt.timedelta(days=1 if allday else 0)
    title = _text(e.get("SUMMARY", ("", {}, ""))[2]) or "(제목 없음)"
    uid = e.get("UID", ("", {}, ""))[2] or title
    starts = [s]
    if "RRULE" in e and "RECURRENCE-ID" not in e:
        zone, naive, rule = s.tzinfo, s.replace(tzinfo=None), e["RRULE"][2]
        m = re.search(r"UNTIL=(\d{8}(?:T\d{6}Z?)?)", rule)
        if m:
            # 반복 끝을 일정과 같은 시간대의 값으로 맞춰야 마지막 회차가 맞는다
            u, uday = _when({}, m[1], zone)
            u = u + dt.timedelta(hours=23, minutes=59, seconds=59) if uday else (u.astimezone(zone) if zone else u).replace(tzinfo=None)
            rule = rule.replace(m[0], "UNTIL=" + u.strftime("%Y%m%dT%H%M%S"))
        skip = set(moved.get(uid, ()))
        for _, pr, val in e["EX"]:
            for v in val.split(","):
                skip.add(_key(*_when(pr, v, default)))
        pad = length + dt.timedelta(days=2)
        starts = []
        for o in rrulestr(rule, dtstart=naive).xafter(lo - pad, inc=True):
            if o > hi + dt.timedelta(days=2) or len(starts) > 800:
                break
            o = o.replace(tzinfo=zone) if zone else o
            if _key(o, allday) not in skip:
                starts.append(o)
    cats = (e.get("CATEGORIES", ("", {}, ""))[2] + " " + title).lower()
    res = []
    for o in starts:
        a = o if allday else o.astimezone(local).replace(tzinfo=None)
        b = a + length
        if a < hi and (b > lo or (a >= lo and b == a)):
            res.append({"uid": uid, "title": title, "start": a.isoformat(timespec="minutes"), "end": b.isoformat(timespec="minutes"),
                        "allday": allday, "place": _text(e.get("LOCATION", ("", {}, ""))[2]),
                        "birthday": "생일" in cats or "birthday" in cats})
    return res


def _fetch(c, force):
    url = store.unseal(c["url"])
    key = hashlib.sha256(url.encode()).hexdigest()[:20]
    with _lock:
        hit = _mem.get(key)
    if hit and not force and time.time() - hit[0] < TTL:
        return hit[1], None
    path = store.DATA / "cache" / (key + ".ics")
    try:
        text = net.get(url.replace("webcal://", "https://", 1), timeout=20, limit=30_000_000)[0].decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in text[:3000]:
            raise ValueError("iCal 주소가 아닙니다")
        store.ensure()
        store.write_atomic(path, text.encode("utf-8"))
        with _lock:
            _mem[key] = (time.time(), text)
        return text, None
    except Exception as x:
        code = getattr(x, "code", None)
        msg = "주소가 만료되었거나 잘못되었습니다" if code in (401, 403, 404) else (str(x) if isinstance(x, ValueError) else "연결하지 못했습니다")
        if path.exists():
            text = path.read_text("utf-8")
            with _lock:
                _mem[key] = (time.time() - TTL + 60, text)
            return text, msg + ". 전에 받은 일정을 보여 드립니다"
        return None, msg


def _esc(v):
    return re.sub(r"([\\,;])", r"\\\1", str(v)).replace("\n", "\\n")


def ics(events):
    """직접 적은 일정을 iCal로 바꿔, 반복과 기간 계산을 구글 일정과 똑같이 한다."""
    out = ["BEGIN:VCALENDAR"]
    for e in events:
        a, b = e["date"].replace("-", ""), (e.get("until") or e["date"])
        if e.get("start"):
            s, t = a + "T" + e["start"].replace(":", "") + "00", b.replace("-", "") + "T" + (e.get("end") or e["start"]).replace(":", "") + "00"
            span = ["DTSTART:" + s, "DTEND:" + t]
        else:
            span = ["DTSTART;VALUE=DATE:" + a, "DTEND;VALUE=DATE:" + (dt.date.fromisoformat(b) + dt.timedelta(days=1)).strftime("%Y%m%d")]
        out += ["BEGIN:VEVENT", "UID:my-" + e["id"], "SUMMARY:" + _esc(e["title"]), "LOCATION:" + _esc(e.get("place", ""))] + span
        if e.get("repeat"):
            out.append("RRULE:FREQ=" + e["repeat"])
        out.append("END:VEVENT")
    return "\n".join(out + ["END:VCALENDAR"])


def paint(events, kinds, chosen):
    """종류를 붙인다. 직접 고른 종류가 먼저이고, 없으면 제목에 든 낱말로 정한다."""
    have = {k["id"] for k in kinds}
    for e in events:
        k = chosen.get(e["uid"])
        e["kind"] = k if k in have or k == "-" else next((x["id"] for x in kinds if any(w and w.lower() in e["title"].lower() for w in x["words"])), "")
    return events


def collect(calendars, start, end, force=False, mine=(), kinds=(), chosen=None):
    on = [c for c in calendars if c.get("on", True)]
    events, status, seen = [], [], set()
    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(lambda c: _safe(c, force), on))
    for c, (text, err) in zip(on, got):
        n = 0
        if text:
            try:
                for ev in parse(text, start, end):
                    k = (ev["uid"], ev["start"])
                    if k not in seen:
                        seen.add(k)
                        events.append(dict(ev, cal=c["id"]))
                        n += 1
            except ValueError as x:
                err = str(x)
        status.append({"id": c["id"], "error": err, "count": n})
    if mine:
        events += [dict(ev, cal="my") for ev in parse(ics(mine), start, end)]
    paint(events, kinds, chosen or {})
    events.sort(key=lambda x: (x["start"][:10], not x["allday"], x["start"]))
    return {"events": events, "status": status}


def _safe(c, force):
    try:
        return _fetch(c, force)
    except Exception:
        return None, "저장된 주소를 읽지 못했습니다. 설정에서 다시 넣어 주세요"
