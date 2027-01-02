"""실제 맥에서 설치본을 확인한다(GitHub Actions). 켜져 있는 Home Desk에 접속해 맥 전용 기능을 차례로 써 본다."""
import json, re, subprocess, sys, time, urllib.request
from pathlib import Path

URL = "http://127.0.0.1:5077"
bad = []


def call(name, body=None):
    r = urllib.request.Request(URL + "/api/" + name, None if body is None else json.dumps(body).encode(), {"X-HD-Token": token})
    return json.loads(urllib.request.urlopen(r, timeout=60).read())


def check(what, ok, note=""):
    print("통과" if ok else "실패", "|", what, "|", note, flush=True)
    if not ok:
        bad.append(what)


for _ in range(60):
    try:
        ping = json.loads(urllib.request.urlopen(URL + "/api/ping", timeout=2).read())
        break
    except OSError:
        time.sleep(.5)
else:
    sys.exit("서버가 켜지지 않았습니다")
page = urllib.request.urlopen(URL + "/").read().decode()
token = re.search(r'name="hd-token" content="([^"]+)"', page)[1]
check("앱을 누르면 서버가 켜진다", ping["app"] == "HomeDesk", ping["version"])
check("맥 화면 문구", 'data-os="mac"' in page and "Mac 저장공간" in page and "바탕화면의" not in page)

found = call("scan?where=start")
names = [x["name"] for x in found]
check("응용 프로그램 찾기", "Calculator" in names and "Safari" in names, "%d개" % len(found))
t = call("bookmarks")["bookmarks"]["tabs"][0]["id"]
call("bookmarks", {"op": "import", "tab": t, "ids": [x["id"] for x in found if x["name"] in ("Calculator", "Safari", "Terminal")]})
call("bookmarks", {"op": "add", "tab": "quick", "name": "", "target": "/System/Applications/TextEdit.app"})
call("bookmarks", {"op": "add", "tab": "quick", "name": "안내", "target": "file://" + str(Path.home() / "HomeDesk" / "README.md")})
call("bookmarks", {"op": "add", "tab": t, "name": "", "target": "~/HomeDesk"})
for _ in range(60):
    d = call("bookmarks")
    if not d["pending"]:
        break
    time.sleep(.5)
b = d["bookmarks"]
items = b["tabs"][0]["items"] + b["quick"]
check("항목 여섯 개", len(items) == 6, ", ".join(i["name"] for i in items))
for i in items:
    png = urllib.request.urlopen(URL + "/icon/" + i["icon"]).read() if i.get("icon") else b""
    size = int.from_bytes(png[16:20], "big")
    check("아이콘: " + i["name"], png[:4] == b"\x89PNG" and size == 256 and len(png) > 3000, "%d바이트" % len(png))

calc = next(i for i in items if i["name"] == "Calculator")
call("launch", {"id": calc["id"]})
time.sleep(4)
check("프로그램 실행", subprocess.run(["pgrep", "-x", "Calculator"], capture_output=True).returncode == 0)
subprocess.run(["pkill", "-x", "Calculator"])

call("system")
time.sleep(3)
s = call("system")
check("CPU", s["cpu"] is not None and 0 <= s["cpu"] <= 100, "%s%%" % s["cpu"])
m = s["mem"]
check("메모리", .05 < m["used"] / m["total"] <= 1, "%.1f / %.1fGB" % (m["used"] / 2**30, m["total"] / 2**30))
check("Home Desk 몫", 5 < s["mine"]["mem"] / 2**20 < 400 and s["mine"]["cpu"] is not None, "%.0fMB %s%%" % (s["mine"]["mem"] / 2**20, s["mine"]["cpu"]))
print("참고 | 그래픽 |", s["gpu"])
v = call("storage")
check("저장공간", v and v[0]["total"] > 5e10 and 0 < v[0]["used"] < v[0]["total"], json.dumps(v, ensure_ascii=False)[:300])

check("자동 실행 켜기", call("autostart", {"on": True})["on"])
plist = Path.home() / "Library/LaunchAgents/io.github.unwritten-kr.homedesk.plist"
check("자동 실행 파일", subprocess.run(["plutil", "-lint", str(plist)], capture_output=True).returncode == 0)
check("자동 실행 끄기", not call("autostart", {"on": False})["on"] and not plist.exists())
w = call("weather?lat=37.5&lon=127")
check("날씨", bool(w))
call("notes", {"op": "add", "text": "맥에서 쓴 메모", "tags": ["시험"]})
call("calendars", {"op": "add", "name": "시험", "url": "https://example.com/a.ics"})
mode = (Path.home() / "HomeDesk/data").stat().st_mode & 0o777
check("자료 폴더는 나만 읽기", mode == 0o700, oct(mode))
sys.exit("실패: " + ", ".join(bad) if bad else 0)
