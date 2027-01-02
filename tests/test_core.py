import base64, datetime as dt, json, os, re, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ["HOMEDESK_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hd import cal, claudelink, dock, mac, peicon, shortcuts, store, usage
import server


class Percent(unittest.TestCase):
    def test_values(self):
        for line, want in (("100% 남음", 0), ("97% 남음", 3), ("97%가 남았습니다", 3), ("14% used", 14), ("23% 사용됨", 23), ("35% remaining", 65), ("12% left", 88),
                           ("남은 사용량 40%", 60), ("남은 시간 2시간, 30% 사용", 30), ("남은 사용량 40% 사용", 40), ("사용량 없음", None), ("250% 할인", None)):
            self.assertEqual(usage.percent(line), want, line)

    def test_reset(self):
        for line, want in (("초기화될 때까지 여유 있게 사용하세요", None), ("오후 4:35에 초기화", "오후 4:35"), ("초기화: 1월 6일 오후 8:35", "1월 6일 오후 8:35"),
                           ("5시간 1분 후 초기화", "5시간 1분 후"), ("Resets in 2 hr 14 min", "in 2 hr 14 min"), ("Resets Thu 4:00 PM", "Thu 4:00 PM"),
                           ("(목) 오후 4:00에 재설정", "목 오후 4:00"), ("Resets Jan 6, 8:35 PM", "Jan 6, 8:35 PM")):
            self.assertEqual(usage.reset_text(line), want, line)
        now = dt.datetime(2027, 1, 1, 15, 0)
        self.assertEqual(usage.reset_time("오후 4:35", now), dt.datetime(2027, 1, 1, 16, 35).timestamp())
        self.assertEqual(usage.reset_time("오전 12:10", now), dt.datetime(2027, 1, 2, 0, 10).timestamp())
        self.assertEqual(usage.reset_time("5시간 1분 후", now), dt.datetime(2027, 1, 1, 20, 1).timestamp())
        self.assertEqual(usage.reset_time("in 2 hr 14 min", now), dt.datetime(2027, 1, 1, 17, 14).timestamp())
        self.assertEqual(usage.reset_time("1월 6일 오후 8:35", now), dt.datetime(2027, 1, 6, 20, 35).timestamp())

    def test_reset_with_date(self):
        now = dt.datetime(2027, 1, 2, 11, 0)  # 토요일
        at = lambda s: (lambda t: t and dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"))(usage.reset_time(s, now))
        for s, want in (("1월 6일 오후 8:35", "2027-01-06 20:35"), ("1월 6일 수요일 오전 12:05", "2027-01-06 00:05"), ("Jan 6, 8:35 PM", "2027-01-06 20:35"), ("Jan 6 at 9 AM", "2027-01-06 09:00"),
                        ("목 오후 4:00", "2027-01-07 16:00"), ("Thu 4:00 PM", "2027-01-07 16:00"), ("토요일 오전 9:00", "2027-01-09 09:00"), ("토요일 오후 1:00", "2027-01-02 13:00"), ("1월 1일 오전 9:00", "2027-01-01 09:00"), ("12월 31일 오후 3:00", "2026-12-31 15:00"),
                        ("1월 6일", None), ("Jan 6", None), ("2월 30일 오후 1:00", None), ("1월 6일 오후 99:00", None), ("3시간 후", "2027-01-02 14:00"), ("오후 4:35", "2027-01-02 16:35"), ("in 2 hr 14 min", "2027-01-02 13:14")):
            self.assertEqual(at(s), want, s)
        now = dt.datetime(2026, 12, 30, 11, 0)
        self.assertEqual(at("1월 3일 오후 1:00"), "2027-01-03 13:00")

    def test_paste(self):
        en = "Plan usage limits\nCurrent session\nResets in 2 hr 14 min\n46% used\nWeekly limits\nAll models\nResets Thu 4:00 PM\n31% used\nOpus only\n5% used"
        self.assertEqual(usage.parse_paste(en), {"short": {"pct": 46, "reset": "in 2 hr 14 min"}, "week": {"pct": 31, "reset": "Thu 4:00 PM"}})
        ko = "5시간 사용 한도\n97% 남음\n초기화 오후 4:35\n주간 사용 한도\n80% 남음\n초기화 1월 6일 오후 8:35"
        self.assertEqual(usage.parse_paste(ko), {"short": {"pct": 3, "reset": "오후 4:35"}, "week": {"pct": 20, "reset": "1월 6일 오후 8:35"}})
        self.assertEqual(usage.parse_paste("아무 내용"), {"short": None, "week": None})

    def test_codex(self):
        home = Path(tempfile.mkdtemp())
        d = home / "sessions/2027/01/01"
        d.mkdir(parents=True)
        soon = int(time.time()) + 3600
        row = lambda p: json.dumps({"timestamp": "2027-01-01T01:00:00Z", "payload": {"type": "token_count", "rate_limits": p}})
        (d / "rollout-a.jsonl").write_text(row({"primary": {"used_percent": 9, "window_minutes": 300, "resets_at": soon}}) + "\n" +
                                           row({"primary": {"used_percent": 12, "window_minutes": 300, "resets_at": soon}, "secondary": {"used_percent": 50, "window_minutes": 10080, "resets_at": 1000}}) + "\n" + row(None) + "\n{깨진 줄 \"rate_limits\"")
        got = usage.codex_log(home)["windows"]
        self.assertEqual((got[0]["pct"], got[0]["label"]), (12, "5시간"))
        self.assertEqual((got[1]["pct"], got[1].get("renewed")), (0, True))
        self.assertIsNone(usage.codex_log(home / "none"))

    def test_codex_live(self):
        soon = int(time.time()) + 3600
        ans = {"rateLimits": {"limitId": "codex", "primary": {"usedPercent": 55, "windowDurationMins": 300, "resetsAt": soon}, "secondary": None}}
        for bad in (None, {}, {"rateLimits": None}, {"rateLimits": {"limitId": "other", "primary": {"usedPercent": 1}}}, {"rateLimits": {"primary": {"usedPercent": None}}}):
            self.assertIsNone(usage.parse_codex(bad))
        h = Path(tempfile.mkdtemp())
        old = {"at": time.time() - 18000, "source": "Codex 기록", "windows": [{"label": "5시간", "pct": 54, "reset": soon}], "home": h}
        state = {"tried": 0, "at": 0, "limits": None}

        def settle():
            end = time.time() + 5
            while usage._codex_lock.locked() and time.time() < end:
                time.sleep(0.01)
        with mock.patch.dict(usage._codex, state), mock.patch.object(usage, "codex_log", lambda: dict(old)), mock.patch.object(usage, "_codex_ask", side_effect=[ans, None]) as ask:
            first = usage.codex()
            settle()
            self.assertNotIn("home", first)
            got = usage.codex()
            self.assertEqual((got["source"], got["windows"][0]["pct"], got["windows"][0]["label"]), ("Codex", 55, "5시간"))
            self.assertEqual(ask.call_count, 1)  # 4분 안에는 다시 묻지 않는다
            usage._codex["tried"] = 0
            usage.codex()
            settle()
            self.assertEqual(usage.codex()["windows"][0]["pct"], 55)  # 못 읽으면 앞 값을 그대로 쓴다
            self.assertEqual(ask.call_count, 2)
        with mock.patch.dict(usage._codex, state), mock.patch.object(usage, "codex_log", lambda: dict(old)), mock.patch.object(usage, "_codex_ask", side_effect=OSError):
            usage.codex()
            settle()
            self.assertEqual(usage.codex()["source"], "Codex 기록")


class Band(unittest.TestCase):
    def test_sources_without_cli(self):  # CLI가 없는 PC에서는 계정으로 넣으라고 안내할 수 있어야 한다
        with mock.patch.object(usage.shutil, "which", return_value=None), mock.patch.object(usage.Path, "home", return_value=Path(tempfile.mkdtemp())):
            s = usage.sources()
            self.assertEqual((s["codex"], s["agy"]), (False, False))
        with mock.patch.object(usage.shutil, "which", return_value=sys.executable):
            s = usage.sources()
            self.assertEqual((s["codex"], s["agy"]), (True, True))

    def test_shared_files(self):
        os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
        d = usage.band_dir()
        d.mkdir()
        home = Path(tempfile.mkdtemp())
        from unittest import mock
        soon, past = (dt.datetime.fromtimestamp(time.time() + n, dt.timezone.utc).isoformat() for n in (3600, -60))
        f = home / ".handoff-band" / "claude-usage.json"
        with mock.patch.object(usage.Path, "home", lambda: home):
            (d / "claude-usage.json").write_text(json.dumps({"at": time.time(), "limits": [{"kind": "five_hour", "percentUsed": 99, "resetsAt": soon}]}))
            self.assertIsNone(usage.band_claude())  # 옛 자리는 읽지 않는다
            f.parent.mkdir()
            put = lambda at, *L: f.write_text(json.dumps({"at": at, "limits": list(L)}))
            five, week = {"kind": "five_hour", "percentUsed": 46.2, "resetsAt": soon}, {"kind": "seven_day", "percentUsed": 31, "resetsAt": None}
            put(time.time() - 1500, week, five)
            got = usage.claude()
            self.assertEqual([(w["label"], w["pct"]) for w in got["windows"]], [("5시간", 46.2), ("주간", 31)])
            self.assertTrue(1490 < time.time() - got["at"] < 1510)
            put(time.time(), dict(five, resetsAt=past), week)
            self.assertEqual([w["pct"] for w in usage.claude()["windows"]], [0, 31])  # 초기화 시각이 지나면 0%
            put(time.time(), {"kind": "five_hour", "percentUsed": 0, "resetsAt": None, "none": True}, week)
            self.assertEqual([w["label"] for w in usage.claude()["windows"]], ["주간"])
            put(time.time(), {"kind": "five_hour"}, 5, week)
            self.assertEqual([w["label"] for w in usage.claude()["windows"]], ["주간"])  # 한 줄이 이상해도 나머지는 보인다
            for bad in ("{", "[]", "{}", '{"at": 1, "limits": null}', ""):
                f.write_text(bad)
                self.assertIsNone(usage.band_claude(), bad)
            put(time.time(), week)
            self.assertEqual(usage.claude()["windows"][0]["pct"], 31)  # 다음에 다시 읽으면 나온다
        out = "Gemini models\tFive Hour Limit Remaining\t97%\t" + soon + "\nGemini models\tWeekly Limit Remaining\t80%\t1970-01-01T00:00:00Z\nOther models\tWeekly Limit Remaining\t1%\tx"
        rows = usage.parse_agy(out)
        self.assertEqual([r[:2] for r in rows], [["five_hour", 3], ["seven_day", 20]])
        (d / "gemini-usage.json").write_text(json.dumps({"at": time.time(), "rows": rows + [["seven_day", "none", None]]}))
        g = usage.gemini()["windows"]
        self.assertEqual([(w["pct"], bool(w["reset"])) for w in g], [(3, True), (20, False)])
        # 실패하면 앞 값을 두고 물어본 시각만 남긴다. 기록 파일은 하나만 쓴다
        cache, old = d / "gemini-usage.json", {"at": time.time() - 3600, "rows": rows}
        with mock.patch.object(usage.shutil, "which", lambda n: sys.executable):
            for bad in (mock.Mock(side_effect=usage.subprocess.TimeoutExpired("agy", 45)), mock.Mock(return_value=mock.Mock(stdout=""))):
                with mock.patch.object(usage.subprocess, "run", bad):
                    usage._run_agy(cache, old)
                got = json.loads(cache.read_text("utf-8"))
                self.assertEqual((got["at"], got["rows"]), (old["at"], [list(r) for r in rows]))
                self.assertLess(time.time() - got["tried"], 5)
                self.assertIn("--log-file", bad.call_args[0][0])
            with mock.patch.object(usage.subprocess, "run", mock.Mock(return_value=mock.Mock(stdout=out))):
                usage._run_agy(cache, old)
            self.assertLess(time.time() - json.loads(cache.read_text("utf-8"))["at"], 5)


ICS = """BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VTIMEZONE\r
TZID:Asia/Seoul\r
BEGIN:STANDARD\r
DTSTART:19700101T000000\r
END:STANDARD\r
END:VTIMEZONE\r
BEGIN:VEVENT\r
UID:weekly\r
DTSTART;TZID=Asia/Seoul:20261204T100000\r
DTEND;TZID=Asia/Seoul:20261204T110000\r
RRULE:FREQ=WEEKLY;BYDAY=FR;UNTIL=20270115T010000Z\r
EXDATE;TZID=Asia/Seoul:20270108T100000\r
SUMMARY:주간 회의\\, 원고\r
BEGIN:VALARM\r
DESCRIPTION:알림\r
END:VALARM\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:weekly\r
RECURRENCE-ID;TZID=Asia/Seoul:20270101T100000\r
DTSTART;TZID=Asia/Seoul:20270102T150000\r
DTEND;TZID=Asia/Seoul:20270102T160000\r
SUMMARY:주간 회의(옮김)\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:birth\r
DTSTART;VALUE=DATE:20200110\r
RRULE:FREQ=YEARLY\r
SUMMARY:엄마 생일\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:utc\r
DTSTART:20270131T160000Z\r
DTEND:20270131T170000Z\r
SUMMARY:긴 제목이 다음 줄로 이어\r
 지는 일정\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:trip\r
DTSTART;VALUE=DATE:20261230\r
DTEND;VALUE=DATE:20270103\r
SUMMARY:여행\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:bad\r
DTSTART:엉터리\r
SUMMARY:깨진 일정\r
END:VEVENT\r
END:VCALENDAR\r
"""


class Calendar(unittest.TestCase):
    def setUp(self):
        os.environ["TZ"] = "Asia/Seoul"
        if not hasattr(time, "tzset"):
            self.skipTest("Windows에서는 시간대를 바꿔 시험할 수 없음")
        time.tzset()

    def test_expand(self):
        got = {(e["title"], e["start"]) for e in cal.parse(ICS, dt.date(2027, 1, 1), dt.date(2027, 2, 1))}
        self.assertEqual(got, {("주간 회의, 원고", "2027-01-15T10:00"), ("주간 회의(옮김)", "2027-01-02T15:00"), ("엄마 생일", "2027-01-10T00:00"), ("여행", "2026-12-30T00:00")})
        feb = cal.parse(ICS, dt.date(2027, 2, 1), dt.date(2027, 3, 1))
        self.assertEqual([(e["title"], e["start"]) for e in feb], [("긴 제목이 다음 줄로 이어지는 일정", "2027-02-01T01:00")])

    def test_partial_failure(self):
        real = cal.net.get
        cal.net.get = lambda u, **k: (ICS.encode(), u, {}) if "ok" in u else (_ for _ in ()).throw(OSError("끊김"))
        try:
            cs = [{"id": str(i), "url": store.seal(u), "on": True} for i, u in enumerate(("https://ok/a.ics", "https://bad/b.ics", "https://ok/c.ics"))]
            r = cal.collect(cs, dt.date(2027, 1, 1), dt.date(2027, 2, 1))
        finally:
            cal.net.get = real
        self.assertEqual(len(r["events"]), 4)
        self.assertEqual([bool(s["error"]) for s in r["status"]], [False, True, False])

    def test_secret_not_exposed(self):
        s = server.calendars({"op": "add", "name": "개인", "url": "https://calendar.google.com/private-abc/basic.ics"})
        self.assertNotIn("private-abc", json.dumps(s))
        self.assertNotIn("url", s["calendars"][0])
        self.assertNotIn("private-abc", (Path(TMP) / "settings.json").read_text("utf-8"))


class Shortcuts(unittest.TestCase):
    @mock.patch.object(shortcuts, "MAC", False)  # Windows 바로가기를 읽는 부분
    def test_import_and_forget(self):
        desk = Path(tempfile.mkdtemp())
        (desk / "교보 CMS.url").write_bytes("[InternetShortcut]\r\nURL=https://example.com/교보\r\n".encode("cp949"))
        (desk / "게임.url").write_text("[InternetShortcut]\nURL=steam://rungameid/10\n")
        (desk / "프로그램.lnk").write_bytes(b"L\0\0\0")
        (desk / "메모.txt").write_text("x")
        os.environ["HOMEDESK_DESKTOP"] = str(desk)
        shortcuts.fetch_icons = lambda items: None
        found = shortcuts.scan("desktop")
        self.assertEqual({(f["name"], f["kind"]) for f in found}, {("교보 CMS", "web"), ("게임", "app"), ("프로그램", "app")})
        tab = store.load("bookmarks")["tabs"][1]["id"]
        r = shortcuts.edit({"op": "import", "tab": tab, "ids": [f["id"] for f in found]})
        self.assertEqual(r["added"], 3)
        for f in desk.iterdir():
            f.unlink()
        items = store.load("bookmarks")["tabs"][1]["items"]
        app = next(i for i in items if i["name"] == "프로그램")
        self.assertTrue(shortcuts.target_of(app).exists())
        shortcuts.edit({"op": "drop", "id": app["id"]})
        self.assertFalse(shortcuts.target_of(app).exists())

    def test_quick(self):
        shortcuts.fetch_icons = lambda items: None
        store.save("bookmarks", {"tabs": [{"id": "a", "name": "가", "items": []}, {"id": "b", "name": "나", "items": []}]})  # 빠른 실행이 없던 예전 파일
        src = Path(tempfile.mkdtemp()) / "앱.lnk"
        src.write_bytes(b"L\0\0\0")
        app = shortcuts.edit({"op": "add", "tab": "a", "name": "앱", "target": str(src)})["bookmarks"]["tabs"][0]["items"][0]
        shortcuts.edit({"op": "icon", "id": app["id"], "data": "data:," + base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()})
        b = shortcuts.edit({"op": "pin", "id": app["id"], "name": "새 이름"})["bookmarks"]
        self.assertEqual((b["tabs"][0]["items"][0]["name"], b["quick"][0]["name"]), ("앱", "새 이름"))
        b = shortcuts.edit({"op": "rename", "id": b["quick"][0]["id"], "name": "앱"})["bookmarks"]
        old, new = b["tabs"][0]["items"][0], b["quick"][0]
        self.assertTrue(new["id"] != old["id"] and new["link"] != old["link"] and new["icon"] != old["icon"])
        for bad in (old["id"], new["id"]):
            with self.assertRaises(ValueError):
                shortcuts.edit({"op": "pin", "id": bad})
        shortcuts.edit({"op": "drop", "id": old["id"]})  # 즐겨찾기에서 빼도 빠른 실행은 남는다
        self.assertEqual(shortcuts.find(store.load("bookmarks"), new["id"])[1]["name"], "앱")
        self.assertTrue(shortcuts.target_of(new).exists() and (store.DATA / "icons" / new["icon"]).exists())
        shortcuts.edit({"op": "add", "tab": "quick", "name": "사이트", "target": "example.com"})
        b = shortcuts.edit({"op": "move", "id": new["id"], "tab": "quick", "index": 1})["bookmarks"]
        self.assertEqual([i["name"] for i in b["quick"]], ["사이트", "앱"])
        b = shortcuts.edit({"op": "move", "id": new["id"], "tab": "b"})["bookmarks"]
        self.assertEqual(([i["name"] for i in b["quick"]], b["tabs"][1]["items"][0]["name"], "src" in b["tabs"][1]["items"][0]), (["사이트"], "앱", False))
        for op in ("drop_tab", "rename_tab", "move_tab"):
            with self.assertRaises(ValueError):
                shortcuts.edit({"op": op, "tab": "quick", "name": "x"})
        with self.assertRaises(ValueError):  # 없는 색인으로 옮기라고 해도 잃지 않는다
            shortcuts.edit({"op": "move", "id": new["id"], "tab": "zz"})
        self.assertTrue(shortcuts.find(store.load("bookmarks"), new["id"])[1])
        store.save("bookmarks", store.DEFAULTS["bookmarks"])

    @mock.patch.object(shortcuts, "MAC", False)  # Windows 바로가기를 읽는 부분
    def test_game_icons(self):
        d, png = Path(tempfile.mkdtemp()), b"\x89PNG\r\n\x1a\n" + b"0" * 40
        ico = d / "게임 아이콘.ico"
        ico.write_bytes(b"\0\0\1\0" + b"1" * 40)
        u = d / "a.url"
        u.write_bytes(("[{000214A0-0000-0000-C000-000000000046}]\r\nProp3=19,0\r\n[InternetShortcut]\r\nIDList=\r\nIconIndex=0\r\nURL=steam://rungameid/292030\r\nIconFile=%s\r\n" % ico).encode("utf-8"))
        self.assertEqual(shortcuts.url_icon(u), ico.read_bytes())
        ico.unlink()
        os.environ["HOMEDESK_STEAM"] = str(d)
        self.assertIsNone(shortcuts.url_icon(u))
        c = d / "appcache/librarycache/292030"
        c.mkdir(parents=True)
        (c / "header.jpg").write_bytes(b"\xff\xd8\xffheader")
        (c / ("a" * 40 + ".jpg")).write_bytes(b"\xff\xd8\xfficon")
        self.assertEqual(shortcuts.url_icon(u), b"\xff\xd8\xfficon")
        store.ensure()
        (store.DATA / "links" / "g.url").write_bytes(u.read_bytes())
        self.assertEqual(shortcuts.app_icons([{"id": "g", "name": "위쳐", "kind": "app", "link": "g.url"}]), {"g": b"\xff\xd8\xfficon"})

    def test_program_icon(self):
        try:
            import setuptools
        except ImportError:
            self.skipTest("아이콘이 든 시험용 exe 없음")
        self.assertEqual(peicon.read_lnk(Path(__file__).parent / 'sample.lnk')['target'], 'E:\\GAME\\Diablo IV\\Diablo IV Launcher.exe')
        # 아이콘이 없는 exe와 망가진 파일에서도 멈추지 않아야 한다
        self.assertIsNone(peicon.ico_from_pe(Path(setuptools.__file__).parent / "cli-64.exe"))
        bad = Path(tempfile.mkdtemp()) / "b.exe"
        bad.write_bytes(b"MZ" + b"\xff" * 200)
        self.assertIsNone(peicon.ico_from_pe(bad))

    def test_rejects(self):
        for t in ("javascript:alert(1)", "file:///c:/x", "/etc/없는파일", "C:\\없는파일.exe", "ftp://a"):
            with self.assertRaises(ValueError):
                shortcuts.make("x", t)
        self.assertEqual(shortcuts.make("", "example.com/a")["url"], "https://example.com/a")

    @unittest.skipUnless(sys.platform == "win32", "Windows 경로")
    def test_document(self):  # 프로그램이 아닌 파일도 넣는다. 주소창에서 복사한 file:// 주소와 / 로 적은 위치도 받는다
        d = Path(tempfile.mkdtemp()) / "자료 모음"
        d.mkdir()
        f = d / "화면.html"
        f.write_text("<p>x</p>", "utf-8")
        for t in (str(f), '"%s"' % f, str(f).replace("\\", "/"), f.as_uri(), f.as_uri() + "#a"):
            i = shortcuts.make("", t)
            self.assertEqual((i["name"], i["kind"], Path(i["path"])), ("화면", "app", f), t)
        self.assertEqual(shortcuts.make("", str(d.parent / "자료 모음"))["name"], "자료 모음")
        (d / "3. 출판").mkdir()
        self.assertEqual(shortcuts.make("", str(d / "3. 출판"))["name"], "3. 출판")  # 폴더 이름의 점은 확장자가 아니다
        self.assertEqual(len(shortcuts.exe_names(i)), 1)
        self.assertIn(i["id"], shortcuts.app_icons([i]))

    def test_icon_links(self):
        h = '<link rel="shortcut icon" href="/s.ico"><link rel=apple-touch-icon href="/a.png"><link sizes="192x192" rel="icon" href="b.png?x=1&amp;y=2"><link rel="stylesheet" href="c.css">'
        self.assertEqual(shortcuts.icon_links(h, "https://e.com/p/"), ["https://e.com/a.png", "https://e.com/p/b.png?x=1&y=2", "https://e.com/s.ico"])


class Store(unittest.TestCase):
    def test_layout(self):
        pos = {"clock": [1, 1, 4, 5], "weather": [1, 5, 4, 15], "bm": [4, 1, 9, 15], "cal": [1, 15, 7, 25], "sto": [9, 1, 13, 6], "ai": [9, 6, 13, 15], "memo": [7, 15, 13, 20], "th": [7, 20, 13, 25], "vid": [10, 1, 13, 15], "res": [10, 1, 13, 15]}
        server.set_settings({"pos": pos, "off": ["th", "이상한값"]})
        server.set_settings({"theme": "dark"})
        s = store.load("settings")
        self.assertEqual((s["pos"], s["off"], s["theme"]), (pos, ["th"], "dark"))
        with self.assertRaises(ValueError):
            server.set_settings({"pos": dict(pos, bm=[4, 1, 99, 15])})

    def test_broken_file_restores(self):
        server.notes({"op": "add", "text": "백업될 메모"})
        store.backup_daily()
        (Path(TMP) / "notes.json").write_text("{깨짐", "utf-8")
        self.assertEqual(store.load("notes")["notes"][0]["text"], "백업될 메모")
        self.assertTrue(list(Path(TMP).glob("notes.broken-*")))

    def test_mirror(self):
        """다른 드라이브 백업: 날짜 폴더만 정리하고, 드라이브가 빠져도 멈추지 않는다."""
        d = Path(tempfile.mkdtemp())
        s = store.load("settings"); keep = json.loads(json.dumps(s))
        try:
            s["mirror"] = str(d); store.save("settings", s)
            base = d / store.MIRROR
            for n in range(1, 21):
                (base / ("2026-11-%02d" % n)).mkdir(parents=True)
            (base / "내 폴더").mkdir()
            store.mirror(now=True)
            names = {p.name for p in base.iterdir()}
            self.assertEqual((len(names), "내 폴더" in names, "2026-11-01" in names), (15, True, False))
            self.assertTrue((base / store.mirrored()["at"] / "settings.json").is_file())
            s["mirror"] = str(d / "없음"); store.save("settings", s)
            store.mirror(now=True)
            self.assertIn("연결", store.mirrored()["error"])
            self.assertFalse((d / "없음").exists())
            with self.assertRaises(ValueError):
                server.backup({"root": str(d)})
        finally:
            store.save("settings", keep); store.mirror()

    def test_pages_and_places(self):
        """웹 카드의 항목과 즐겨찾기를 여는 곳."""
        d = Path(tempfile.mkdtemp()); f = d / "내 화면.html"; f.write_text("x", "utf-8"); (d / "a.exe").write_bytes(b"MZ")
        g = server.pages({"op": "add", "target": str(f)})["pages"]
        self.assertEqual((g["list"][-1]["name"], g["list"][-1]["url"], g["now"]), ("내 화면", f.as_uri(), g["list"][-1]["id"]))
        for bad in (str(d / "a.exe"), str(d / "없음.html"), "javascript:alert(1)"):
            with self.assertRaises(ValueError):
                server.pages({"op": "add", "target": bad})
        self.assertEqual(server.pages({"op": "drop", "id": g["now"]})["pages"]["list"], g["list"][:-1])
        from unittest import mock
        with mock.patch.object(shortcuts, "fetch_icons"):
            t = store.load("bookmarks")["tabs"][0]["id"]
            add = lambda **q: shortcuts.edit(dict(q, op="add", tab=t))["bookmarks"]["tabs"][0]["items"][-1]
            self.assertEqual(add(name="가", target="example.com", open="win")["open"], "win")
            self.assertEqual(add(name="나", target=str(f), open="in")["open"], "in")
            self.assertNotIn("open", add(name="다", target=str(d / "a.exe"), open="in"))
            i = add(name="라", target="example.com", open="")
            self.assertNotIn("open", i)
            self.assertEqual(shortcuts.find(shortcuts.edit({"op": "rename", "id": i["id"], "name": "라", "open": "out"})["bookmarks"], i["id"])[1]["open"], "out")

    def test_site_browser(self):
        """고른 브라우저로 열기. 프로그램 파일이나 이상한 주소는 넘기지 않는다."""
        with mock.patch.object(server, "browser", lambda exe: "C:/x/" + exe), mock.patch.object(server.subprocess, "Popen") as go, mock.patch.object(shortcuts, "MAC", False):
            self.assertEqual(server.site({"url": "https://example.com/a", "with": "edge"}), {"exe": ["msedge"]})
            self.assertEqual(go.call_args[0][0], ["C:/x/msedge.exe", "https://example.com/a"])
            for bad in ({"url": "https://example.com"}, {"url": "javascript:alert(1)", "with": "chrome"}, {"url": "--flag x", "with": "chrome"}, {"url": "C:/Windows/notepad.exe", "with": "chrome"}):
                with self.assertRaises(ValueError):
                    server.site(bad)
            self.assertEqual(go.call_count, 1)
            with mock.patch.object(server, "browser", lambda exe: None), self.assertRaises(ValueError):
                server.site({"url": "https://example.com", "with": "chrome"})

    def test_marks(self):
        """크롬·엣지의 즐겨찾기를 폴더를 골라 가져온다. 두 번 가져와도 겹치지 않는다."""
        from hd import marks
        d = Path(tempfile.mkdtemp()); f = d / "chrome" / "Default"; f.mkdir(parents=True)
        url = lambda n, u: {"type": "url", "name": n, "url": u}
        (f / "Bookmarks").write_text(json.dumps({"roots": {"bookmark_bar": {"children": [url("가", "https://a.com/"), url("설정", "chrome://settings"), {"type": "folder", "name": "뉴스", "children": [url("나", "https://b.com/"), {"type": "folder", "name": "해외", "children": [url("", "https://c.com/x")]}]}]},
                                                           "other": {"children": [url("다", "https://d.com/"), url("스크립트", "javascript:alert(1)")]}}}), "utf-8")
        with mock.patch.dict(os.environ, {"HOMEDESK_BROWSERS": str(d)}):
            self.assertEqual([(x["id"], x["who"]) for x in marks.sources({})], [("chrome:Default", "기본 프로필")])
            self.assertNotIn("file", marks.sources({})[0])
            self.assertEqual([(x["folder"], x["all"]) for x in marks.sources({"id": "chrome:Default"})], [("즐겨찾기 모음", 1), ("뉴스", 1), ("뉴스 / 해외", 1), ("기타 즐겨찾기", 1)])
            r = marks.edit({"op": "import", "from": "chrome:Default", "folders": ["뉴스", "뉴스 / 해외"]})
            self.assertEqual((r["added"], [m["name"] for m in r["marks"]]), (2, ["나", "c.com"]))
            self.assertEqual(marks.edit({"op": "import", "from": "chrome:Default", "folders": ["뉴스", "기타 즐겨찾기"]})["added"], 1)
            for bad in ("chrome:../..", "", None):
                with self.assertRaises(ValueError):
                    marks.edit({"op": "import", "from": bad, "folders": ["뉴스"]})
        self.assertEqual(marks.edit({"op": "add", "url": "https://a.com/", "name": "가"})["marks"][0]["folder"], "내가 더한 것")
        self.assertEqual(marks.edit({"op": "drop", "url": "https://a.com/"})["marks"][0]["name"], "나")
        self.assertEqual(len(marks.edit({"op": "drop_folder", "folder": "뉴스"})["marks"]), 2)
        with self.assertRaises(ValueError):
            marks.edit({"op": "add", "url": "javascript:alert(1)"})
        store.save("marks", {"marks": []})

    def test_recent(self):
        from hd import recent
        from unittest import mock
        d = Path(tempfile.mkdtemp())
        (d / "안").mkdir(); (d / "node_modules").mkdir()
        for n, at in (("옛.docx", 100), ("안/새.xlsx", 300), ("프로그램.exe", 400), ("~$옛.docx", 500), ("node_modules/a.html", 600)):
            (d / n).write_bytes(b"x"); os.utime(d / n, (at, at))
        s = store.load("settings"); keep = json.loads(json.dumps(s))
        try:
            s["recent"] = [str(d)]; store.save("settings", s)
            with mock.patch.object(recent, "opened", lambda: []):
                r = recent.overview()
                self.assertEqual([(x["name"], x["kind"]) for x in r["files"]], [("새.xlsx", "표"), ("옛.docx", "문서")])
                self.assertNotIn("path", r["files"][0])
                with mock.patch.object(recent.shortcuts, "launch") as go:
                    recent.launch({"id": r["files"][0]["id"]})
                    self.assertEqual(Path(go.call_args[0][0]["path"]), d / "안" / "새.xlsx")
                    with self.assertRaises(ValueError):
                        recent.launch({"id": "없는번호"})
                self.assertEqual(recent.folders({"op": "drop", "path": str(d)}), {"files": [], "folders": []})
        finally:
            store.save("settings", keep)

    def test_busy_file_is_not_broken(self):
        """다른 프로그램이 파일을 붙잡고 있을 때 어제 백업으로 덮지 않는다."""
        from unittest import mock
        server.notes({"op": "add", "text": "오늘 적은 메모"})
        raw, read, left = (Path(TMP) / "notes.json").read_bytes(), Path.read_text, [2]

        def busy(p, *a, **k):
            if p.name == "notes.json" and left[0]:
                left[0] -= 1
                raise PermissionError(13, "사용 중")
            return read(p, *a, **k)
        with mock.patch.object(store.time, "sleep"), mock.patch.object(Path, "read_text", busy):
            self.assertEqual(store.load("notes")["notes"][0]["text"], "오늘 적은 메모")
            left[0] = 99
            with self.assertRaises(PermissionError):
                store.load("notes")
        self.assertEqual((Path(TMP) / "notes.json").read_bytes(), raw)

    def test_family(self):
        from hd import system
        rows = [(1, 0, "explorer.exe"), (2, 1, "HomeDesk.exe"), (3, 2, "msedgewebview2.exe"), (4, 3, "msedgewebview2.exe"), (5, 2, "pythonw.exe"), (6, 5, "pythonw.exe"),
                (7, 6, "Game.exe"), (8, 7, "msedgewebview2.exe"), (9, 1, "msedgewebview2.exe")]
        self.assertEqual(system.family(rows, 6), {2, 3, 4, 5, 6})

    def test_notes(self):
        d = server.notes({"op": "add", "text": "계약서 확인", "tags": ["#유통"], "due": "2027-01-04", "time": "09:30"})
        n = d["notes"][0]
        self.assertEqual((n["tags"], n["due"], n["time"]), (["유통"], "2027-01-04", "09:30"))
        server.notes({"op": "trash", "id": n["id"]})
        self.assertIsNone(next(x for x in server.notes({"op": "restore", "id": n["id"]})["notes"] if x["id"] == n["id"])["trash"])
        with self.assertRaises(ValueError):
            server.notes({"op": "add", "text": "  "})


class Link(unittest.TestCase):
    def test_keeps_previous_statusline(self):
        home = Path(tempfile.mkdtemp())
        os.environ["CLAUDE_CONFIG_DIR"] = str(home)
        f, orig = home / "settings.json", {"model": "opus", "statusLine": {"type": "command", "command": "cat >/dev/null; echo 원래상태줄", "padding": 1}}
        f.write_text(json.dumps(orig), "utf-8")
        self.assertTrue(claudelink.connect()["linked"])
        claudelink.connect()
        now = json.loads(f.read_text("utf-8"))
        self.assertEqual((now["model"], now["statusLine"]["padding"]), ("opus", 1))
        import subprocess
        r = subprocess.run(["sh", "-c", now["statusLine"]["command"]], input=json.dumps({"rate_limits": {"five_hour": {"used_percentage": 46.4, "resets_at": time.time() + 900}}}).encode(), capture_output=True)
        self.assertEqual(r.stdout.decode().strip(), "원래상태줄", r.stderr)
        self.assertEqual(usage.claude()["windows"][0]["pct"], 46.4)
        claudelink.disconnect()
        self.assertEqual(json.loads(f.read_text("utf-8")), orig)
        f.write_text("{// 주석\n}", "utf-8")
        with self.assertRaises(ValueError):
            claudelink.connect()
        self.assertEqual(f.read_text("utf-8"), "{// 주석\n}")


class FakeWin:
    """최소 폭 500, 그림자 여백 없음, 작업 영역 2560x1392인 가짜 화면."""
    def __init__(self, order):
        self.order, self.r, self.big, self.dead = order, {}, [], set()
    def ready(self): pass
    def windows(self): return [(h, t) for h, t in self.order if h not in self.dead]
    def alive(self, h): return h not in self.dead
    def minimized(self, h): return False
    def work(self, h): return 0, 0, 2560, 1392
    def scale(self, h): return 1
    def bounds(self, h): return self.r[h]
    def place(self, h, r): self.r[h] = (r[0], r[1], max(r[2], r[0] + 500), r[3])
    def maximize(self, h): self.big.append(h)


class Dock(unittest.TestCase):
    def run_side(self, side, moved=False):
        w = FakeWin([(1, "홈 • Threads"), (2, "Home Desk"), (3, "Threads 오래된 탭 - Chrome")])
        seen = {}
        def sleep(s):
            if s == 1:
                seen.update(w.r)
                if moved:
                    w.r[2] = (5, 5, 900, 900)
                w.dead.add(1)
        self.assertTrue(dock.arrange(w, side, dock._now["id"], sleep))
        return w, seen
    def test_side_by_side(self):
        w, r = self.run_side("right")
        self.assertEqual((r[2], r[1]), ((0, 0, 2060, 1392), (2060, 0, 2560, 1392)))
        self.assertEqual(w.big, [2])
        w, r = self.run_side("left")
        self.assertEqual((r[1], r[2]), ((0, 0, 500, 1392), (500, 0, 2560, 1392)))
        self.assertEqual(self.run_side("right", moved=True)[0].big, [])
    @mock.patch.object(shortcuts, "MAC", False)  # Windows 바로가기를 읽는 부분
    def test_one_bad_icon_does_not_stop_others(self):
        from unittest import mock
        a, b = ({"id": x, "name": x, "kind": "app", "path": "/" + x + ".exe"} for x in "ab")
        def read(p):
            if p.name[0] == "a":
                raise IndexError("깨진 파일")
            return b"PNG"
        with mock.patch.object(shortcuts, "direct_icon", read):
            self.assertEqual(shortcuts.app_icons([a, b]), {"b": b"PNG"})

    @unittest.skipUnless(sys.platform == "win32", "Windows에서만")
    def test_icon_tool(self):  # Windows가 거꾸로 저장된 그림을 주어도 꺼지지 않는다
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "a.png"
            (Path(d) / "list.json").write_text(json.dumps([{"src": os.path.expandvars(r"%windir%\explorer.exe"), "out": str(out)}]), "ascii")
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(store.ROOT / "tools" / "icons.ps1"), str(Path(d) / "list.json")], capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[:300])
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))

    def test_gemini_beside_desktop_window(self):
        w = FakeWin([(9, "홈 • Threads"), (1, "Google Gemini"), (2, "Home Desk")])
        self.assertTrue(dock.arrange(w, "right", dock._now["id"], lambda s: w.dead.add(1) if s == 1 else None, site="gemini", width=620))
        self.assertEqual((w.r[2], w.r[1], 9 in w.r), ((0, 0, 1940, 1392), (1940, 0, 2560, 1392), False))
        s = server.set_settings({"threads": {"open": ["gemini", "이상한값"], "shares": {"threads": 40}, "width": 500}})["threads"]
        self.assertEqual((s["open"], s["shares"], s["width"]), (["gemini"], {"threads": 40, "gemini": 50, "claude": 50, "chatgpt": 50}, 500))
        self.assertEqual((s["away"], s["layout"], s["layout2"], s["wide"], s["cuts"]), ([], "stack", "stack", 900, [50, 50, 50, 50]))
        self.assertEqual((s["lefts"], s["left"]), ([], [460, 900, 1618, 50, 50]))
        self.assertEqual(server.set_settings({"threads": {"side": "left"}})["threads"]["lefts"], list(server.SIDE))   # 2.16까지는 모두 한쪽이었다
        s = server.set_settings({"threads": {"side": "left", "lefts": ["claude", "이상한값"], "left": [800, 900]}})["threads"]
        self.assertEqual((s["lefts"], s["left"]), (["claude"], [800, 900, 1618, 50, 50]))
        self.assertEqual([server.set_settings({"font": f})["font"] for f in ("Noto Sans KR", "a';x:url(y)", 3)], ["Noto Sans KR", "", ""])
        s = server.set_settings({"threads": {"bot": "claude", "open": ["chatgpt", "threads", "gemini", "claude"], "away": ["claude", "이상한값"], "layout": "row", "layout2": "이상한값", "wide": 1200, "broad": 1700, "cuts": [40, 60, 50, 50]}})["threads"]
        self.assertEqual((s["open"], s["away"], s["layout"], s["layout2"], s["wide"], s["broad"], s["cuts"]), (["threads", "gemini", "claude", "chatgpt"], ["claude"], "row", "stack", 1200, 1700, [40, 60, 50, 50]))
        self.assertNotIn("bot", s)
        with self.assertRaises(ValueError):
            server.set_settings({"threads": {"wide": 500}})

    def test_background(self):
        import base64
        jpg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"0" * 50).decode()
        g = server.background({"op": "add", "data": jpg})["bg"]
        f = store.DATA / "backgrounds" / g["now"]
        self.assertTrue(f.exists())
        self.assertEqual(server.background({"op": "look", "dim": 40, "daily": True})["bg"]["dim"], 40)
        with self.assertRaises(ValueError):
            server.background({"op": "add", "data": base64.b64encode(b"<svg></svg>").decode()})
        g = server.background({"op": "drop", "name": g["now"]})["bg"]
        self.assertEqual((g["files"], g["now"], f.exists()), ([], "", False))

    def test_missing(self):
        self.assertFalse(dock.arrange(FakeWin([(2, "Home Desk")]), "right", dock._now["id"], lambda s: None))


class Mac(unittest.TestCase):  # 맥에서 읽은 글을 해석하는 부분. 실제 동작은 tests/mac_check.py가 맥에서 확인한다
    def test_reading(self):
        self.assertEqual([mac.seconds(x) for x in ("0:01.50", "12:34.56", "1:02:03", "1-02:03:04")], [1.5, 754.56, 3723, 93784])
        text = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:  10.\nPages wired down:   200.\nPages purgeable:   30.\n\"Translation faults\":  99.\nAnonymous pages:   500.\nPages occupied by compressor:   100.\n"
        self.assertEqual(mac.used_memory(text), 16384 * 770)
        text = """/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
devfs on /dev (devfs, local, nobrowse)
/dev/disk3s6 on /System/Volumes/VM (apfs, local, noexec, journaled, noatime, nobrowse)
//me@nas/share on /Volumes/share (smbfs, nodev, nosuid, mounted by me)
/dev/disk4s1 on /Volumes/사진 모음 (apfs, local, nodev, nosuid, journaled, noowners)
/dev/disk5s1 on /Volumes/Installer (hfs, local, nodev, nosuid, read-only, noowners, mounted by me)"""
        self.assertEqual(mac.volumes(text), ["/", "/Volumes/사진 모음"])


class Newer(unittest.TestCase):
    def test_migrate(self):
        f = store.DATA / "settings.json"
        keep = f.read_bytes() if f.exists() else None
        old = {"cities": [{"name": "서울", "lat": 37.5665, "lon": 126.978}], "off": ["th"], "bg": {"files": ["a.jpg"], "now": "a.jpg", "daily": False, "dim": 25, "glass": 86}, "threads": {"keywords": ["전자책"], "accounts": [], "open": ["threads", "youtube"]},
               "pos": {"clock": [1, 1, 3, 5], "weather": [1, 5, 3, 15], "bm": [3, 1, 9, 15], "cal": [1, 15, 7, 25], "sto": [9, 1, 13, 6], "ai": [9, 6, 13, 15], "memo": [7, 15, 13, 25], "th": [10, 1, 13, 15]}}
        f.write_text(json.dumps(old), "utf-8")
        store.migrate()
        s = store.load("settings")
        self.assertEqual([c["name"] for c in s["cities"]], ["서울"])
        self.assertEqual((s["pos"]["bm"], s["pos"]["vid"], s["pos"]["res"], s["pos"]["sto"], s["threads"]["open"], s["threads"]["keywords"]), ([3, 1, 5, 15], [5, 1, 9, 15], [9, 1, 11, 6], [11, 1, 13, 6], ["threads"], ["전자책"]))
        self.assertEqual((s["bg"]["glass"], s["bg"]["now"]), (62, "a.jpg"))
        server.clean_pos(s["pos"])
        self.assertEqual([k for k in ("web", "rec", "tm") if k in s["off"]], ["web", "rec", "tm"])
        self.assertEqual(s["threads"]["every"], 600)
        s["cities"] = [{"name": "서울", "lat": 37.5665, "lon": 126.978}]
        store.save("settings", s)
        store.migrate()  # 그 뒤에 직접 뺀 도시는 다시 넣지 않는다
        self.assertEqual([c["name"] for c in store.load("settings")["cities"]], ["서울"])
        f.write_bytes(keep) if keep else f.unlink()

    def test_installer_icon(self):
        import struct
        from unittest import mock
        ico = lambda w: struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", w % 256, w % 256, 0, 0, 1, 32, 4, 22) + b"data"
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "NewShortcut1_85.exe", Path(d) / "ProTools.exe"
            a.write_bytes(ico(48)); b.write_bytes(ico(256))
            with mock.patch.object(shortcuts.peicon, "read_lnk", lambda p: {"icon": str(a), "index": 0, "target": str(b)}):
                self.assertEqual(shortcuts.direct_icon("x.lnk"), ico(48))  # 이름은 .exe, 속은 그림
                a.write_bytes(ico(32))
                self.assertEqual(shortcuts.ico_width(shortcuts.direct_icon("x.lnk")), 256)
                a.write_bytes(b"MZ")
                self.assertEqual(shortcuts.ico_width(shortcuts.direct_icon("x.lnk")), 256)
                b.unlink()
                self.assertIsNone(shortcuts.direct_icon("x.lnk"))

    def test_name(self):
        self.assertEqual(server.set_settings({"name": "  나의   책상 "})["name"], "나의 책상")
        w = FakeWin([(1, "Google Gemini"), (2, "나의 책상"), (3, "Home Desk")])
        self.assertTrue(dock.arrange(w, "right", dock._now["id"], lambda s: w.dead.add(1) if s == 1 else None, site="gemini", width=620, me="나의 책상"))
        self.assertIn(2, w.r)
        self.assertEqual(server.set_settings({"name": " "})["name"], "Home Desk")

    def test_exe_names(self):
        from unittest import mock
        for t, a, want in (("C:\\M\\Millie.exe", "", ["millie"]), ("C:\\M\\Update.exe", '--processStart "Millie Book.exe"', ["book", "update"]), ("C:\\a\\b.docx", "", [])):
            with mock.patch.object(shortcuts, "target_of", lambda i: Path("x.lnk")), mock.patch.object(shortcuts.peicon, "read_lnk", lambda p: {"target": t, "args": a}):
                self.assertEqual(shortcuts.exe_names({}), want)

    def test_system(self):
        from hd import system
        class W:
            t, c = (100, 1000), {10: 5, 11: 50, 12: 7}
            def times(self): return self.t
            def memory(self): return 6, 16
            def rows(self): return [(1, 0, "explorer.exe"), (10, 1, "HomeDesk.exe"), (11, 10, "msedgewebview2.exe"), (12, 11, "msedgewebview2.exe"), (13, 1, "msedgewebview2.exe")]
            def process(self, p): return (self.c[p], 100) if p in self.c else None
        w = W()
        a = system.measure(w, 999)
        self.assertEqual((a["cpu"], a["mine"]), (None, {"mem": 300, "cpu": None}))
        w.t, w.c = (150, 1200), {10: 7, 11: 58, 14: 900}
        a = system.measure(w, 999)
        self.assertEqual((a["cpu"], a["mine"]["cpu"], a["mem"]["total"]), (25.0, 5.0, 16))

    def test_sensors(self):
        from hd import sensors
        S = lambda t, v, i: {"Text": t, "Value": v, "SensorId": i, "Children": []}
        tree = {"Text": "Sensor", "Children": [{"Text": "PC", "ImageURL": "images_icon/computer.png", "Children": [
            {"Text": "AMD Ryzen 7", "ImageURL": "images_icon/cpu.png", "Children": [{"Text": "Temperatures", "Children": [S("Core (Tctl/Tdie)", "61,4 °C", "/amdcpu/0/temperature/2"), S("CCD1", "70.0 °C", "/amdcpu/0/temperature/3")]}]},
            {"Text": "Radeon", "ImageURL": "images_icon/amd.png", "Children": [S("GPU Core", "48.0 °C", "/gpu-amd/0/temperature/0"), S("GPU Core", "33.0 %", "/gpu-amd/0/load/0")]}]}]}
        d = sensors.read_lhm(tree)
        self.assertEqual((d["cpu"], d["gpu"]["name"], d["gpu"]["temp"], d["gpu"]["load"]), (61.4, "Radeon", 48.0, 33.0))
        intel = {"Children": [S("CPU Core #1 Distance to TjMax", "53 °C", "/intelcpu/0/temperature/1"), S("CPU Package", "47 °C", "/intelcpu/0/temperature/0")]}
        self.assertEqual(sensors.read_lhm(intel)["cpu"], 47)
        self.assertEqual(sensors.read_lhm({}), {"cpu": None, "gpu": None})
        self.assertEqual(sensors.merge({"name": "GPU", "load": 12, "temp": None, "mem": None}, d), {"name": "Radeon", "load": 12, "temp": 48.0, "mem": None})
        self.assertIsNone(sensors.merge({"name": "GPU", "load": None, "temp": None, "mem": None}, None))
        n = "pid_%d_luid_0x0_0xAB_phys_0_eng_%d_engtype_%s"
        self.assertEqual(sensors.busiest([(n % (1, 0, "3D"), 20.0), (n % (2, 0, "3D"), 15.5), (n % (1, 3, "VideoDecode"), 30.0), ("_Total", 99)]), 35.5)
        self.assertIsNone(sensors.busiest([]))

    def test_events(self):
        r = server.events({"op": "add", "title": "계약; 회의, 둘", "date": "2027-02-03", "start": "09:00", "end": "10:00", "repeat": "WEEKLY"})["events"][-1]
        L = server.agenda({"from": "2027-02-01", "to": "2027-02-15"})["events"]
        self.assertEqual([(e["start"], e["title"], e["kind"]) for e in L], [("2027-02-03T09:00", "계약; 회의, 둘", "work"), ("2027-02-10T09:00", "계약; 회의, 둘", "work")])
        server.events({"op": "kind", "uid": "my-" + r["id"], "kind": "-"})
        self.assertEqual(server.agenda({"from": "2027-02-01", "to": "2027-02-05"})["events"][0]["kind"], "-")
        for bad in ({"title": ""}, {"title": "a", "date": ""}, {"title": "a", "date": "2027-02-03", "until": "2027-02-01"}):
            with self.assertRaises(ValueError):
                server.events(dict({"op": "add"}, **bad))
        self.assertEqual(server.events({"op": "drop", "id": r["id"]})["events"], [])


class AutoExit(unittest.TestCase):
    def test_window_process_gone(self):
        import subprocess
        p = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        w = server.Watch(p.pid)
        self.assertFalse(w.gone())
        p.communicate(b"\n")
        self.assertTrue(w.gone())
        self.assertFalse(w.gone())  # 한 번만 알린다
        t = [0]
        T = server.Tabs(lambda: t[0])
        T.beat("a"); T.forget()
        t[0] = 7
        self.assertTrue(T.expired())

    def test_renew(self):  # 켜 둔 채 새 판을 덮어쓰면 화면을 여는 순간 새 서버로 바뀐다
        import shutil, socket, subprocess, urllib.request
        d = Path(tempfile.mkdtemp())
        with socket.socket() as s:  # 비어 있는 포트
            s.bind(("127.0.0.1", 0))
            port = str(s.getsockname()[1])
        for n in ("hd", "web"):
            shutil.copytree(store.ROOT / n, d / n)
        shutil.copy2(store.ROOT / "server.py", d)
        env = dict(os.environ, HOMEDESK_DATA=str(d / "data"), HOMEDESK_PORT=port, LOCALAPPDATA=str(d), USERPROFILE=str(d), HOME=str(d), CODEX_HOME=str(d))
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        get = lambda path: op.open("http://127.0.0.1:%s%s" % (port, path), timeout=30).read().decode("utf-8")
        p = subprocess.Popen([sys.executable, str(d / "server.py"), "--auto-exit"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                get("/api/ping")
                break
            except OSError:
                time.sleep(.1)
        (d / "hd" / "__init__.py").write_text('VERSION = "99.0"\n', "utf-8")
        page = get("/")
        self.assertIn("app.js?v=99.0", page)
        self.assertEqual(json.loads(get("/api/ping"))["version"], "99.0")
        self.assertEqual(p.wait(10), 0)
        token = re.search(r'name="?hd-token"? content="([^"]+)"', page)[1]  # 탭이 열렸다 닫힌 것으로 알려 스스로 꺼지게 한다
        for name in ("heartbeat", "tab-close"):
            op.open(urllib.request.Request("http://127.0.0.1:%s/api/%s" % (port, name), json.dumps({"tab": "t", "token": token}).encode()), timeout=5).read()
        for _ in range(150):
            try:
                get("/api/ping")
            except OSError:
                return
            time.sleep(.1)
        self.fail("새 서버가 꺼지지 않았습니다")

    def test_tabs(self):
        t = [0]
        T = server.Tabs(lambda: t[0])
        def go(s):
            r = False
            for _ in range(s):
                t[0] += 1
                r = T.expired()
            return r
        self.assertFalse(go(60))
        T.beat("a"); T.beat("b"); T.close("a")
        self.assertFalse(go(100))
        T.close("b")
        self.assertFalse(go(5))
        T.beat("c")  # 새로고침
        self.assertFalse(go(20))
        t[0] += 9999  # 절전
        self.assertFalse(T.expired())
        self.assertFalse(go(30))
        T.beat("c"); T.close("c")
        self.assertTrue(go(8))


if __name__ == "__main__":
    unittest.main()
