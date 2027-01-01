"""실행 파일(.exe, .dll) 안의 아이콘을 .ico로 꺼내고, 바로가기(.lnk)에 적힌 경로를 읽는다. 파일만 읽으므로 실행하지 않는다."""
import locale, mmap, os, struct


def _u(fmt, b, o):
    return struct.unpack_from("<" + fmt, b, o)


def ico_from_pe(path, index=0):
    """index: 0 이상이면 순서, 음수면 리소스 번호(바로가기에 적히는 방식과 같다)."""
    with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        try:
            return _ico(m, index)
        except (struct.error, IndexError):
            return None


def _ico(m, index):
    pe = _u("I", m, 60)[0]
    if m[:2] != b"MZ" or m[pe:pe + 4] != b"PE\0\0":
        return None
    nsec, optsize = _u("H", m, pe + 6)[0], _u("H", m, pe + 20)[0]
    opt = pe + 24
    rsrc = _u("I", m, opt + (128 if _u("H", m, opt)[0] == 0x20B else 112))[0]
    if not rsrc:
        return None
    secs = [_u("IIII", m, opt + optsize + 40 * i + 8) for i in range(nsec)]  # 메모리 크기, 메모리 위치, 파일 크기, 파일 위치

    def off(rva):
        for vs, va, rs, ro in secs:
            if va <= rva < va + max(vs, rs):
                return rva - va + ro
        raise IndexError
    base = off(rsrc)

    def entries(o):
        n = sum(_u("HH", m, base + o + 12))
        return [_u("II", m, base + o + 16 + 8 * i) for i in range(n)]

    def leaf(o):
        while o & 0x80000000:
            o = entries(o & 0x7FFFFFFF)[0][1]
        rva, size = _u("II", m, base + o)
        a = off(rva)
        return m[a:a + size]
    kinds = dict(entries(0))
    if 14 not in kinds or 3 not in kinds:
        return None
    groups = entries(kinds[14] & 0x7FFFFFFF)
    pick = next((o for i, o in groups if i == -index), groups[0][1]) if index < 0 else groups[index if index < len(groups) else 0][1]
    images, g, rows, blobs = dict(entries(kinds[3] & 0x7FFFFFFF)), leaf(pick), [], []
    for i in range(_u("H", g, 4)[0]):
        row = g[6 + 14 * i:20 + 14 * i]
        iid = _u("H", row, 12)[0]
        if iid in images:
            b = leaf(images[iid])
            rows.append(row[:8] + struct.pack("<I", len(b)))
            blobs.append(b)
    if not blobs:
        return None
    out, at = struct.pack("<HHH", 0, 1, len(blobs)), 6 + 16 * len(blobs)
    for r, b in zip(rows, blobs):
        out += r + struct.pack("<I", at)
        at += len(b)
    return out + b"".join(blobs)


def _idlist(b, o, end):
    """경로가 목록으로만 적힌 바로가기(배틀넷 등)에서 드라이브와 폴더 이름을 이어 붙인다."""
    parts = []
    while o + 2 <= end:
        n = _u("H", b, o)[0]
        if n < 3:
            break
        item, kind = b[o:o + n], b[o + 2]
        if kind & 0x70 == 0x20 and item[4:5] == b":":
            parts = [item[3:5].decode("ascii", "replace")]
        elif kind & 0x70 == 0x30 and parts:
            k = item.find(b"\x04\x00\xef\xbe")
            if k < 4:
                return ""
            s = e = k - 4 + {3: 20, 7: 38, 8: 42}.get(_u("H", item, k - 2)[0], 46)
            while item[e:e + 2] not in (b"\0\0", b"") and e < n:
                e += 2
            parts.append(item[s:e].decode("utf-16-le", "replace"))
        o += n
    return "\\".join(parts) if len(parts) > 1 else ""


def read_lnk(path):
    """바로가기의 대상과 아이콘 위치. 찾지 못한 값은 빈 문자열."""
    b = open(path, "rb").read(1_000_000)
    out = {"target": "", "icon": "", "index": 0}
    try:
        if _u("I", b, 0)[0] != 76:
            return out
        flags = _u("I", b, 20)[0]
        out["index"] = _u("i", b, 56)[0]
        o, listed = 76, ""
        if flags & 1:
            n = _u("H", b, o)[0]
            listed = _idlist(b, o + 2, o + 2 + n)
            o += 2 + n
        if flags & 2:
            size, head, lf, _, local, _, tail = _u("7I", b, o)
            if lf & 1:
                enc = "mbcs" if os.name == "nt" else locale.getpreferredencoding()

                def z(x):
                    return b[o + x:b.index(b"\0", o + x)].decode(enc, "replace")

                def zw(x):
                    e = o + x
                    while b[e:e + 2] not in (b"\0\0", b""):
                        e += 2
                    return b[o + x:e].decode("utf-16-le", "replace")
                if head >= 0x24:
                    wl, wt = _u("II", b, o + 28)
                    out["target"] = (zw(wl) if wl else z(local)) + (zw(wt) if wt else z(tail))
                else:
                    out["target"] = z(local) + z(tail)
            o += size
        wide, text = bool(flags & 0x80), {}
        for bit, name in ((4, "name"), (8, "rel"), (16, "dir"), (32, "args"), (64, "icon")):
            if flags & bit:
                n = _u("H", b, o)[0] * (2 if wide else 1)
                text[name] = b[o + 2:o + 2 + n].decode("utf-16-le" if wide else "latin-1", "replace")
                o += 2 + n
        out["args"] = text.get("args", "")
        out["icon"] = os.path.expandvars(text.get("icon", ""))
        out["target"] = out["target"] or listed
        if not out["target"] and text.get("rel") and text.get("dir"):
            out["target"] = text["dir"].rstrip("\\") + "\\" + text["rel"].split("\\")[-1]
    except (struct.error, ValueError, IndexError):
        pass
    return out
