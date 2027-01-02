"""Home Desk 앱이 부른다. 서버를 따로 떼어 켜고 바로 끝나므로, 앱을 다시 누르면 화면이 다시 열린다."""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Finder에서 켠 앱은 터미널과 달리 이 폴더들을 모른다. Codex, Claude Code, agy가 여기에 있다
EXTRA = ("/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local" / "bin"))

data = Path(os.environ.get("HOMEDESK_DATA") or ROOT / "data")
data.mkdir(parents=True, exist_ok=True)
log = data / "server.log"
if log.exists() and log.stat().st_size > 1_000_000:
    os.replace(log, log.with_name("server.old.log"))
with open(log, "ab") as out:
    subprocess.Popen([sys.executable, "-X", "utf8", "-u", str(ROOT / "server.py"), "--auto-exit", "--open-browser"], cwd=str(ROOT), stdin=subprocess.DEVNULL,
                     stdout=out, stderr=out, start_new_session=True, env=dict(os.environ, PATH=os.pathsep.join([os.environ.get("PATH", "/usr/bin:/bin"), *EXTRA])))
