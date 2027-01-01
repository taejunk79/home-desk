"""Claude Code 상태줄에 사용량 기록을 덧붙인다. 쓰던 상태줄은 그대로 이어서 실행한다."""
import json, os, re, shutil, sys
from pathlib import Path
from . import store

MARK = "homedesk_statusline.py"


def _file():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _read():
    p = _file()
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text("utf-8-sig"))
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise ValueError("Claude Code 설정 파일을 읽을 수 없어 바꾸지 않았습니다")
    return d


def _prev():
    return store.DATA / "claude-statusline-prev.json"


def status():
    try:
        line = _read().get("statusLine")
    except ValueError:
        return {"installed": True, "linked": False}
    return {"installed": _file().parent.is_dir(), "linked": MARK in str((line or {}).get("command", ""))}


def git_bash():
    for c in (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"), r"C:\Program Files\Git\bin\bash.exe"):
        if c and Path(c).exists():
            return c
    g = shutil.which("git")
    if g:
        for up in Path(g).resolve().parents:
            if (up / "bin" / "bash.exe").exists():
                return str(up / "bin" / "bash.exe")
    return None


def command():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    parts = [str(x).replace("\\", "/") for x in (exe, store.ROOT / "tools" / MARK)]
    if not any(re.search(r"[^\w./:-]", p, re.A) for p in parts):
        return " ".join(parts)
    line = " ".join('"%s"' % p for p in parts)
    # Git Bash가 없으면 PowerShell이 실행하므로 호출 연산자가 필요하다
    return line if sys.platform != "win32" or git_bash() else "& " + line


def _write(d):
    p = _file()
    if p.exists():
        shutil.copy2(p, p.with_name("settings.homedesk-backup.json"))
    store.write_atomic(p, json.dumps(d, ensure_ascii=False, indent=2).encode("utf-8"))


def connect():
    if not _file().parent.is_dir():
        raise ValueError("이 PC에서 Claude Code 설정을 찾지 못했습니다")
    d = _read()
    old = d.get("statusLine")
    if MARK not in str((old or {}).get("command", "")):
        store.ensure()
        store.write_atomic(_prev(), json.dumps(old, ensure_ascii=False).encode("utf-8"))
    d["statusLine"] = dict(old or {}, type="command", command=command())
    _write(d)
    return status()


def disconnect():
    d = _read()
    if MARK in str((d.get("statusLine") or {}).get("command", "")):
        try:
            old = json.loads(_prev().read_text("utf-8"))
        except (OSError, ValueError):
            old = None
        if old:
            d["statusLine"] = old
        else:
            d.pop("statusLine")
        _write(d)
    return status()
