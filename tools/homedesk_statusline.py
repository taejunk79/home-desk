"""Claude Code가 상태줄을 그릴 때마다 부르는 짧은 스크립트.
사용률과 초기화 시각만 data/claude-usage.json에 적고, 원래 쓰던 상태줄이 있으면 이어서 실행한다."""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hd import claudelink, store


def main():
    raw = sys.stdin.buffer.read()
    lim = {}
    try:
        lim = json.loads(raw).get("rate_limits") or {}
        if lim:
            store.ensure()
            store.write_atomic(store.DATA / "claude-usage.json", json.dumps({"at": time.time(), "rate_limits": lim}).encode())
    except Exception:
        pass
    try:
        prev = json.loads((store.DATA / "claude-statusline-prev.json").read_text("utf-8"))
    except Exception:
        prev = None
    if prev and prev.get("command") and claudelink.MARK not in prev["command"]:
        cmd = prev["command"]
        if sys.platform == "win32":
            bash = claudelink.git_bash()
            args = [bash, "-c", cmd] if bash else ["powershell.exe", "-NoProfile", "-Command", cmd]
        else:
            args = ["sh", "-c", cmd]
        r = subprocess.run(args, input=raw, stdout=subprocess.PIPE, creationflags=0x08000000 if os.name == "nt" else 0)
        sys.stdout.buffer.write(r.stdout)
        return
    bits = [n + " %d%%" % round(lim[k]["used_percentage"]) for k, n in (("five_hour", "5시간"), ("seven_day", "주간"))
            if (lim.get(k) or {}).get("used_percentage") is not None]
    sys.stdout.buffer.write(" · ".join(bits).encode("utf-8"))


main()
