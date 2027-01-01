"""화면 시험. 시험용 폴더만 쓰고 실제 data는 건드리지 않는다. 필요: pip install playwright"""
import datetime as dt, json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
DATA, DESK = tempfile.mkdtemp(), Path(tempfile.mkdtemp())
for i, n in enumerate(("교보 CMS", "아주 길어서 카드 밖으로 나갈 수도 있는 사이트 이름입니다 정말로")):
    (DESK / (n + ".url")).write_text("[InternetShortcut]\nURL=http://127.0.0.1:5099/%d\n" % i, "utf-8")
(DESK / "게임.lnk").write_bytes(b"L")
PORT = "5078"
BASE = "http://127.0.0.1:%s" % PORT
env = dict(os.environ, HOMEDESK_DATA=DATA, HOMEDESK_DESKTOP=str(DESK), HOMEDESK_PORT=PORT, TZ="Asia/Seoul", LOCALAPPDATA=DATA, HOME=DATA, USERPROFILE=DATA, CODEX_HOME=DATA, PYTHONIOENCODING="utf-8")
srv = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--auto-exit"], env=env)
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).replace(tzinfo=None)
H = [(now.replace(minute=0) + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(-3, 60)]
WX = {"at": time.time(), "stale": False, "current": {"time": now.strftime("%Y-%m-%dT%H:00"), "temperature_2m": -3.2, "apparent_temperature": -8, "relative_humidity_2m": 42, "wind_speed_10m": 3.1, "weather_code": 0, "is_day": 1},
      "hourly": {"time": H, "temperature_2m": [(i % 24) / 3 - 5 for i in range(len(H))], "precipitation_probability": [i % 7 * 12 for i in range(len(H))], "weather_code": [(0, 2, 3, 61, 75)[i // 5 % 5] for i in range(len(H))]},
      "daily": {"time": [(now + dt.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)], "weather_code": [0, 1, 3, 75, 61, 81, 95], "temperature_2m_max": [1, 2, 3, 0, 1, 3, 4],
                "temperature_2m_min": [-8, -7, -4, -5, -6, -6, -5], "precipitation_probability_max": [0, 0, 20, 70, 60, 30, 10], "uv_index_max": [2.1] * 7}}
SYS = {}
OVER = """() => [...document.querySelectorAll('.card:not([hidden])')].flatMap(c => { const r = c.getBoundingClientRect(); return [...c.querySelectorAll('*')].filter(e => {
 if (e.closest('svg') && e.tagName !== 'svg') return false; const b = e.getBoundingClientRect(); if (!b.width) return false;
 for (let p = e.parentElement; p && p !== c; p = p.parentElement) if (/auto|scroll|hidden/.test(getComputedStyle(p).overflowX + getComputedStyle(p).overflowY)) return false;
 return b.right > r.right + 1 || b.bottom > r.bottom + 1 || b.left < r.left - 1; }).map(e => c.dataset.card + ':' + e.tagName + '.' + e.className) })"""
fails = []
def check(name, ok, info=""):
    print("통과" if ok else "실패", name, "" if ok else info)
    if not ok: fails.append(name)
try:
    for _ in range(50):
        try: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BASE + "/api/ping", timeout=1); break
        except OSError: time.sleep(.1)
    with sync_playwright() as p:
        b = p.chromium.launch(); cx = b.new_context(viewport={"width": 1920, "height": 950}, timezone_id="Asia/Seoul", locale="ko-KR"); g = cx.new_page(); err = []
        cx.route("**/api/storage*", lambda r: r.fulfill(json=[{"name": c + ":", "total": 2 * 10**12, "used": u * 10**10, "free": 2 * 10**12 - u * 10**10} for c, u in zip("CDEFGH", (120, 60, 190, 20, 100, 150))])); cx.route("**/api/system", lambda r: r.fulfill(json={"cpu": 12.4, "mem": {"used": 13 * 2**30, "total": 32 * 2**30}, "mine": {"cpu": .6, "mem": 540 * 2**20}, "cpu_temp": None, "gpu": {"name": "GeForce", "load": 37, "temp": 61, "mem": {"used": 3 * 2**30, "total": 12 * 2**30}}, "lhm": False, **SYS})); cx.route("**/api/weather*", lambda r: r.fulfill(json=WX)); cx.route("http://127.0.0.1:5099/**", lambda r: r.fulfill(body="ok", content_type="text/html")); cx.route("https://**", lambda r: r.fulfill(body="ok", content_type="text/html"))
        g.on("pageerror", lambda e: err.append(str(e))); g.on("console", lambda m: err.append(m.text) if m.type == "error" else None); g.on("dialog", lambda d: d.accept())
        def until(js):
            for _ in range(80):
                if g.evaluate(js): return
                g.wait_for_timeout(100)
            raise AssertionError("기다려도 바뀌지 않음: " + js)
        g.goto(BASE); g.wait_for_selector(".wx .deg")
        check("기본 카드 9개, Threads 카드는 빠짐", g.locator(".card:visible").count() == 9 and not g.locator(".th").is_visible()); gap = "(()=>{const b=document.querySelector('#grid').getBoundingClientRect();return [...document.querySelectorAll('.card:not([hidden])')].reduce((a,c)=>{const r=c.getBoundingClientRect();return a+r.width*r.height},0)/(b.width*b.height)})()"; check("빈자리 없이 채움", g.evaluate(gap) > .93, str(g.evaluate(gap)))
        g.click("#laybtn"); g.click("text=Threads 다시 표시"); g.click("#laybtn"); check("Threads 카드를 다시 꺼냄", g.locator(".th").is_visible() and g.evaluate(gap) > .92, str(g.evaluate(gap))); check("한 화면에 맞음", g.evaluate("document.documentElement.scrollHeight<=innerHeight"))
        post = lambda path, body: g.evaluate("([p,b])=>fetch('/api/'+p,{method:'POST',headers:{'X-HD-Token':document.querySelector('meta[name=hd-token]').content,'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.status)", [path, body])
        # 메모
        g.fill("#memo-in", "표지 시안 고르기 #제작 @내일 10:30 !"); g.keyboard.press("Enter"); g.wait_for_selector(".nt")
        check("빠른 메모 해석", g.input_value("#mview [name=tags]") == "#제작" and g.input_value("#mview [name=time]") == "10:30" and g.locator("#mview [name=pin]").is_checked()); check("목록은 제목과 작성일 한 줄", g.locator(".nt").first.inner_text().split() == ["표지", "시안", "고르기", "%d.%d" % (now.month, now.day)] and g.locator(".nt").first.bounding_box()["height"] < 40, g.locator(".nt").first.inner_text())
        g.fill("#memo-in", "아주 긴 메모입니다 " * 12 + "#유통 @오늘"); g.keyboard.press("Enter"); until("document.querySelectorAll('.nt').length==2")
        check("목록과 내용 분리", g.evaluate("(()=>{const a=document.querySelector('.mlist').getBoundingClientRect(),b=document.querySelector('.mview').getBoundingClientRect();return a.right<=b.left+1&&b.width>a.width})()")); check("새 메모가 오른쪽에 열림", g.input_value("#mview [name=title]").startswith("아주 긴 메모"))
        g.click("text=새 메모"); g.keyboard.type("신간 등록"); g.fill("#mview [name=body]", "- [ ] 교보\n- [x] 리디"); until("document.querySelector('#vstate').textContent=='저장됨'"); g.locator("#vchecks input").first.check(); check("체크 항목", "- [x] 교보" in g.input_value("#mview [name=body]")); until("document.querySelector('#vstate').textContent=='저장됨'")
        check("저장은 한 건", g.locator(".nt").count() == 3); g.fill("#mview [name=title]", "신간 등록 준비"); g.click(".nt >> text=표지 시안"); until("document.querySelector('#mview [name=title]').value=='표지 시안 고르기'"); check("옮겨 가도 고친 내용 저장", g.locator(".nt", has_text="신간 등록 준비").count() == 1)
        g.click(".nt >> text=신간 등록 준비"); until("document.querySelector('#mview [name=body]').value.includes('- [x] 교보')"); g.fill("#mview [name=title]", "신간 등록"); g.reload(); g.wait_for_selector(".wx .deg"); until("document.querySelectorAll('.nt').length==3"); check("바로 닫아도 저장", g.locator(".nt", has_text="신간 등록 준비").count() == 0 and g.locator(".nt", has_text="신간 등록").count() == 1)
        g.click(".nt >> text=신간 등록"); g.locator("#mview [name=done]").check(); g.wait_for_selector(".nt.done"); check("완료 수", g.inner_text("#memo-sub") == "완료 1 / 전체 3")
        g.click(".nt >> text=신간 등록"); g.click("#mview >> text=삭제"); g.click("text=휴지통 1"); g.click("text=되살리기"); until("document.querySelector('#memo-sub').textContent.includes('전체 3')"); check("휴지통 되살리기", True)
        # 즐겨찾기
        g.click(".tb:has-text('CMS')"); g.click("text=가져오기"); g.wait_for_selector("#pick .ck"); g.locator("[name=all]").check(); check("가져오기 개수", g.inner_text("#pickn") == "3개 넣기", g.inner_text("#pickn")); g.click("#pickn"); g.wait_for_selector(".wrap"); check("가져온 항목", g.locator(".wrap").count() == 3)
        g.click(".tile.plus"); g.fill("[name=target]", "javascript:alert(1)"); g.click("dialog .df .dark"); g.wait_for_selector("#toast.on"); check("위험한 주소 거절", g.locator("dialog[open]").count() == 1)
        g.fill("[name=name]", "<img src=x onerror=alert(1)>"); g.fill("[name=target]", "example.com"); g.click("dialog .df .dark"); until("document.querySelectorAll('.wrap').length==4"); check("특수문자 이름", g.locator(".tile img[src=x]").count() == 0)
        g.click(".tb.add"); g.fill("[name=name]", "은행"); g.keyboard.press("Enter"); g.wait_for_selector(".tb.on:has-text('은행')"); check("색인 추가", True)
        g.click(".tb:has-text('CMS')"); g.click("#bm-edit"); g.drag_and_drop(".wrap >> nth=0", ".tb:has-text('은행')"); until("document.querySelectorAll('.wrap').length==3"); check("끌어서 색인 옮기기", True)
        g.locator(".wrap .x").last.click(); until("document.querySelectorAll('.wrap').length==2"); g.click("#bm-edit")
        with cx.expect_page() as pop: g.locator(".tile[title*='http']").first.click()
        pop.value.wait_for_url("**:5099/**"); check("사이트 새 탭", True); pop.value.close()
        # 구독·AI
        g.click("text=구독 추가"); g.fill("[name=name]", "구독 서비스"); g.fill("[name=price]", "29000"); g.fill("[name=day]", "31"); g.click("dialog .df .dark"); g.wait_for_selector(".line"); check("월·연 합계", g.inner_text("#ai-sub") == "월 29,000원 · 연 348,000원", g.inner_text("#ai-sub"))
        check("넓은 AI 카드는 색인 없이 둘 다", not g.locator("#ai-tabs").is_visible() and g.locator("#ai-page section").count() == 2 and g.locator(".ais").is_visible() and g.locator(".line").is_visible()); g.click("#ai-page [data-k=gemini]"); g.fill("[name=paste]", "5시간 한도\n97% 남음\n초기화 3시간 후\n주간 한도\n80% 남음"); until("document.querySelector('[name=sp]').value=='3'"); g.click("dialog .df .dark"); until("(document.querySelector('#ai-page [data-k=gemini]')||{textContent:''}).textContent.includes('97%')"); x = g.inner_text("#ai-page [data-k=gemini]").split(); check("남은 양과 남은 시간", x[:4] == ["Gemini", "주간", "80%", "5시간"] and "97%" in x and ("3h" in x or "2h" in x), str(x))
        band = Path(DATA) / ".handoff-band"; band.mkdir(); (band / "claude-usage.json").write_text(json.dumps({"at": time.time() - 1500, "limits": [{"kind": "five_hour", "percentUsed": 42, "resetsAt": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).isoformat()}, {"kind": "seven_day", "percentUsed": 18, "resetsAt": None}]}))
        g.reload(); g.wait_for_selector(".wx .deg"); until("document.querySelector('#ai-page [data-k=claude]').textContent.includes('58%')"); x = g.inner_text("#ai-page [data-k=claude]"); check("Claude 사용량과 오래된 값 표시", x.split() == ["Claude", "25분", "전", "주간", "82%", "5시간", "58%"] + x.split()[7:] and x.split()[7] in ("1h", "2h"), x)
        # 일정 추가: 브라우저를 띄우지 않고 팝업에서
        n0 = len(cx.pages); g.click("text=일정 추가"); g.fill("dialog [name=title]", "출간 기념 미팅"); g.locator("dialog [name=allday]").uncheck(); g.fill("dialog [name=start]", "14:00"); g.fill("dialog [name=end]", "15:30"); g.select_option("dialog [name=repeat]", "WEEKLY"); g.screenshot(path=SHOTS / "event.png"); g.click("dialog .df .dark"); g.wait_for_selector(".ev:has-text('출간 기념 미팅')")
        check("팝업으로 일정 추가", len(cx.pages) == n0 and "14:00" in g.inner_text(".ev") and "업무" in g.inner_text(".ev"), g.inner_text(".ev")); col = lambda: g.evaluate("getComputedStyle(document.querySelector('.ev>i')).backgroundColor"); c0 = col()
        g.click(".ev:has-text('출간 기념')"); g.click("dialog .kinds >> text=개인"); g.click("dialog .df .dark"); until("!document.querySelector('dialog').open"); check("종류를 고르면 색이 바뀜", col() != c0 and "개인" in g.inner_text(".ev"), c0 + col())
        g.click("text=일정 추가"); g.fill("dialog [name=title]", "거꾸로"); g.locator("dialog [name=allday]").uncheck(); g.fill("dialog [name=start]", "14:00"); g.fill("dialog [name=end]", "13:00"); g.click("dialog .df .dark"); g.wait_for_selector("#toast.on"); check("거꾸로 된 시간 거절", g.locator("dialog[open]").count() == 1); g.click("dialog [aria-label=닫기]")
        g.click(".ev:has-text('출간 기념')"); g.click("dialog >> text=삭제"); until("!document.querySelector('.ev:not(.note)')"); check("일정 삭제", True)
        # 일정: 화면 확인용 값
        ev = [{"title": "원고 검수 회의", "start": now.strftime("%Y-%m-%dT10:00"), "end": now.strftime("%Y-%m-%dT11:00"), "allday": False, "place": "", "birthday": False, "cal": "a", "uid": "g1", "kind": "work"}]
        cx.route("**/api/calendar*", lambda r: r.fulfill(json={"events": ev, "status": [{"id": "a", "error": None}]})); g.click("[data-act=cal-today]"); g.wait_for_selector(".ev:has-text('원고 검수 회의')"); check("오늘 일정과 메모 마감", g.locator("#ag .ev").count() == 2, str(g.locator("#ag .ev").count()))
        # Threads, 도시, 테마
        g.fill("#th-in", "@example"); g.keyboard.press("Enter"); g.wait_for_selector(".kw >> text=@example"); check("Threads 계정 추가", True); g.click("[data-act=th-side][data-k=left]"); g.wait_for_selector("[data-act=th-side][data-k=left].on")
        with cx.expect_page() as pop: g.click("text=옆에 열기")
        pop.value.wait_for_url("**threads.com/**"); check("Threads 옆에 열기", "threads.com" in pop.value.url); pop.value.close(); g.click("[data-act=th-side][data-k=right]")
        check("드라이브 6개 스크롤 없음", g.evaluate("(e=>e.scrollHeight<=e.clientHeight+1)(document.querySelector('#sto'))")); check("AI 카드에서 잘리지 않음", g.evaluate("(e=>e.scrollHeight<=e.clientHeight)(document.querySelector('#ai-page'))")); check("넘침 없음(밝게)", not g.evaluate(OVER), str(g.evaluate(OVER))); g.mouse.move(5, 5); g.wait_for_timeout(3400); g.screenshot(path=SHOTS / "light.png")
        # 카드 편집
        g.click("#laybtn"); m = g.get_by_label("메모 왼쪽 크기 조절").bounding_box(); x, y = m["x"] + m["width"] / 2, m["y"] + m["height"] / 2; w0 = g.locator(".memo").bounding_box()["width"]
        g.mouse.move(x, y); g.mouse.down(); g.mouse.move(x - 90, y); g.mouse.move(x - 160, y); g.mouse.up(); check("크기 조절", g.locator(".memo").bounding_box()["width"] > w0 + 100)
        a, c = g.locator(".th").bounding_box(), g.locator(".clock").bounding_box(); g.mouse.move(a["x"] + 60, a["y"] + 60); g.mouse.down(); g.mouse.move(c["x"] + 90, c["y"] + 90, steps=4); g.mouse.up(); check("자리 바꾸기", g.locator(".th").bounding_box()["y"] < 200); g.screenshot(path=SHOTS / "edit.png")
        # 놓일 자리 미리보기와 자동 조정
        solid = """() => { const c = [...document.querySelectorAll('.ov')].map(o => o.style.getPropertyValue('--a').split('/').map(Number)), m = {}; let bad = 0;
          for (const z of c) { if (z[2]-z[0] < 2 || z[3]-z[1] < 3) bad++; for (let y = z[0]; y < z[2]; y++) for (let x = z[1]; x < z[3]; x++) m[y+','+x] = (m[y+','+x]||0) + 1; } return [Object.keys(m).length, Object.values(m).filter(v => v > 1).length, bad]; }"""
        g.click("text=처음 배치로"); a, c = g.locator(".ov[data-k=ai]").bounding_box(), g.locator(".ov[data-k=memo]").bounding_box(); g.mouse.move(a["x"] + 60, a["y"] + 70); g.mouse.down(); g.mouse.move(c["x"] + c["width"] / 2, c["y"] + 14, steps=6); check("놓을 자리 표시", g.locator(".gh").is_visible() and "AI·구독" in g.inner_text(".gh"), ""); g.screenshot(path=SHOTS / "move.png"); g.keyboard.press("Escape"); check("Esc로 취소", g.locator(".gh").count() == 0 and abs(g.locator(".ov[data-k=ai]").bounding_box()["x"] - a["x"]) < 2); g.mouse.up()
        g.mouse.move(a["x"] + 60, a["y"] + 70); g.mouse.down(); g.mouse.move(c["x"] + c["width"] / 2, c["y"] + 14, steps=6); g.mouse.up(); n = g.locator(".ov[data-k=ai]").bounding_box(); check("가장자리에 끼워 넣고 빈자리는 채움", n["x"] > c["x"] - 5 and n["y"] < c["y"] + 5 and g.evaluate(solid) == [288, 0, 0], str((n, g.evaluate(solid))))
        rects = lambda: g.evaluate("Object.fromEntries([...document.querySelectorAll('.ov')].map(o=>[o.dataset.k,o.style.getPropertyValue('--a')]))")
        def pull(k, side, dx, dy):
            h = g.locator(".ov[data-k=%s] .e%d" % (k, side)).bounding_box(); x, y = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2; g.mouse.move(x, y); g.mouse.down(); g.mouse.move(x + dx / 2, y + dy / 2); g.mouse.move(x + dx, y + dy); g.mouse.up()
        diff = lambda a, b: sorted(k for k in a if a[k] != b[k])
        g.click("text=처음 배치로"); r0 = rects(); pull("vid", 3, -160, 0); r1 = rects(); check("줄이면 그 카드만", diff(r0, r1) == ["vid"], str(diff(r0, r1)))
        g.click("text=처음 배치로"); pull("ai", 1, -160, 0); r1 = rects(); check("늘리면 자리를 내주는 카드만", diff(r0, r1) == ["ai", "vid"], str(diff(r0, r1)))
        g.click("text=처음 배치로"); pull("res", 2, 0, 75); r1 = rects(); check("더 줄 수 없는 카드는 밀려남", r1["sto"] == "9/10/11/15" and r1["ai"] == "11/10/13/15" and r1["res"] == "6/10/9/15" and diff(r0, r1) == ["ai", "res", "sto"], str(r1))
        g.click("text=처음 배치로"); g.keyboard.down("Shift"); pull("vid", 3, -160, 0); g.keyboard.up("Shift"); r1 = rects(); check("Shift면 경계선째", diff(r0, r1) == ["ai", "res", "sto", "vid"] and g.evaluate(solid) == [288, 0, 0], str(diff(r0, r1))); g.click("text=처음 배치로")
        import random
        rnd, worst = random.Random(7), []
        for step in range(70):
            o = g.locator(".ov").nth(rnd.randrange(g.locator(".ov").count())); q = o.bounding_box(); w = g.locator("#grid").bounding_box()
            if rnd.random() < .5: g.mouse.move(q["x"] + q["width"] / 2, q["y"] + q["height"] / 2); g.mouse.down(); g.mouse.move(w["x"] + rnd.random() * w["width"], w["y"] + rnd.random() * w["height"], steps=3); g.mouse.up()
            else: h = o.locator(".ed").nth(rnd.randrange(4)).bounding_box(); x, y = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2; g.mouse.move(x, y); g.mouse.down(); g.mouse.move(x + rnd.randint(-300, 300), y + rnd.randint(-250, 250), steps=3); g.mouse.up()
            v = g.evaluate(solid)
            if v[1] or v[2]: worst.append((step, v))
        check("70번 옮기고 늘려도 겹침·찌그러짐 없음", not worst, str(worst[:3])); print("   채운 칸", g.evaluate(solid)[0], "/ 288")
        for k in ("bm", "ai"): g.locator(".ov[data-k=%s] .hide" % k).click()
        g.click("text=즐겨찾기 다시 표시"); g.click("text=AI·구독 다시 표시"); v = g.evaluate(solid); check("숨겼다 꺼내도 겹치지 않음", v[1] == 0 and v[2] == 0, str(v)); g.click("text=처음 배치로"); g.click("text=Threads 다시 표시"); a, c = g.locator(".ov[data-k=th]").bounding_box(), g.locator(".ov[data-k=clock]").bounding_box(); g.mouse.move(a["x"] + 60, a["y"] + 60); g.mouse.down(); g.mouse.move(c["x"] + c["width"] / 2, c["y"] + c["height"] / 2, steps=4); g.mouse.up()
        g.locator(".ov[data-k=sto] .hide").click(); g.click("#laybtn"); g.click("[data-t=dark]"); g.wait_for_timeout(400); g.reload(); g.wait_for_selector(".wx .deg")
        check("배치·숨김·다크 저장", g.locator(".th").bounding_box()["y"] < 200 and not g.locator(".sto").is_visible() and g.evaluate("document.documentElement.dataset.theme") == "dark")
        g.click("#laybtn"); g.click("text=처음 배치로"); g.click("#laybtn"); check("처음 배치로", g.locator(".sto").is_visible() and not g.locator(".th").is_visible())
        g.click(".tb:has-text('CMS')"); check("넘침 없음(어둡게)", not g.evaluate(OVER), str(g.evaluate(OVER))); g.wait_for_timeout(300); g.screenshot(path=SHOTS / "dark.png")
        g.click("[data-t=light]"); g.click("button:text-is('설정')"); g.wait_for_selector(".sets"); g.click("[data-act=scale][data-k='1.25']"); g.wait_for_timeout(300); check("글자 크기 바꾸기", g.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--k')").strip() == "1.25" and not g.evaluate(OVER), str(g.evaluate(OVER))[:300]); g.click("[data-act=scale][data-k='1']");
        sh = lambda: g.evaluate("getComputedStyle(document.querySelector('.card')).boxShadow"); seen = set()
        for k in ("flat", "soft", "slab", "puffy", "float"): g.click("[data-act=depth][data-k=%s]" % k); until("document.documentElement.dataset.depth=='%s'" % k); seen.add(sh())
        check("입체감 다섯 가지", len(seen) == 5 and "none" in seen, str(seen)); g.screenshot(path=SHOTS / "set_look.png")
        for k in ("cal", "side", "ai", "etc"): g.click(".sets nav [data-k=%s]" % k); check("설정 항목 " + k, g.locator(".parts section:visible").count() == 1 and g.evaluate("(e=>e.scrollWidth<=e.clientWidth+1)(document.querySelector('.db'))")); g.screenshot(path=SHOTS / ("set_%s.png" % k))
        g.click(".sets nav [data-k=look]"); g.screenshot(path=SHOTS / "settings.png"); g.click("[aria-label=닫기]")
        g.click("[data-t=dark]")
        for n, w, h in (("qhd-dark", 2560, 1330),):
            g.set_viewport_size({"width": w, "height": h}); g.wait_for_timeout(300); g.screenshot(path=SHOTS / "qhd-dark.png")
        g.click("[data-t=light]")
        for n, w, h in (("qhd", 2560, 1330), ("docked", 2060, 1330), ("docked-fhd", 1420, 950), ("wide", 2560, 1080), ("portrait", 1080, 1920), ("small", 1366, 650), ("phone", 420, 900)):
            g.set_viewport_size({"width": w, "height": h}); g.wait_for_timeout(300); o = g.evaluate(OVER); check("넘침 없음(%s)" % n, not o and g.evaluate("document.documentElement.scrollWidth<=innerWidth"), str(o[:5])); g.screenshot(path=SHOTS / (n + ".png"), full_page=True)
        # PC 리소스
        g.set_viewport_size({"width": 1920, "height": 950}); t = g.inner_text("#res"); check("CPU·GPU·메모리", all(x in t for x in ("CPU", "37", "61°C", "41", "온도+")), t); g.click("text=온도+"); check("온도 연결 안내", "LibreHardwareMonitor" in g.inner_text("dialog")); g.screenshot(path=SHOTS / "temp.png"); g.click("dialog [aria-label=닫기]")
        SYS.update(cpu_temp=88.5); until("document.querySelector('#res .tp.hot')"); check("뜨거우면 붉게", g.inner_text("#res .tp.hot") in ("88°C", "89°C")); SYS.update(cpu_temp=52); g.evaluate("for(let i=0;i<40;i++){}"); g.wait_for_timeout(25000); g.set_viewport_size({"width": 2060, "height": 1330}); g.screenshot(path=SHOTS / "res.png", clip={"x": 780, "y": 590, "width": 420, "height": 420})
        # 날씨 지역, 이름, 제목 크기
        cx.route("**/api/geocode*", lambda r: r.fulfill(json=[{"name": "제주시", "area": "대한민국 제주특별자치도", "lat": 33.5, "lon": 126.5}])); check("처음에는 서울만", g.inner_text("#cities") == "＋ 지역"); g.click("text=＋ 지역"); g.fill("dialog [name=city]", "제주"); g.keyboard.press("Enter"); g.click("#cityres button"); until("document.querySelector('#cities').textContent.includes('제주시')"); check("지역 추가", g.locator(".clist>div").count() == 2); g.screenshot(path=SHOTS / "city.png"); g.click(".clist >> text=삭제 >> nth=-1"); until("document.querySelectorAll('.clist>div').length==1"); g.click("dialog [aria-label=닫기]"); check("지역 삭제", g.inner_text("#cities") == "＋ 지역")
        g.click("#me"); g.fill("dialog [name=name]", "나의 <책상>"); g.click("dialog .df .dark"); until("document.title=='나의 <책상>'"); g.reload(); g.wait_for_selector(".wx .deg"); check("이름 바꾸기", g.inner_text("#me") == "나의 <책상>" and g.title() == "나의 <책상>" and "나의 <책상> 540MB" in g.inner_text("#res-sub")); post("settings", {"name": ""}); g.reload(); g.wait_for_selector(".wx .deg")
        check("검색·알림 없음", g.locator("#q, #bell").count() == 0 and "누르면 갱신" not in g.inner_text("body")); check("위쪽 막대가 낮음", g.locator(".top").bounding_box()["height"] < 42, str(g.locator(".top").bounding_box()))
        # 날씨 색인
        g.set_viewport_size({"width": 1920, "height": 950}); check("시간별 날씨", g.locator(".wk>div").count() == 8 and "지금" in g.inner_text(".wk")); g.click("#wx-tabs >> text=주간"); check("주간 날씨", g.locator(".wk>div").count() == 7 and "오늘" in g.inner_text(".wk")); g.screenshot(path=SHOTS / "week.png"); g.click("#wx-tabs >> text=시간별")
        # 색인을 접고 함께 보이기
        wide2 = {"clock": [1, 1, 5, 5], "weather": [1, 5, 5, 15], "bm": [5, 1, 9, 15], "sto": [9, 1, 13, 4], "ai": [9, 4, 13, 15], "cal": [1, 15, 7, 25], "memo": [7, 15, 13, 25], "th": [10, 1, 13, 15], "vid": [10, 1, 13, 15], "res": [10, 1, 13, 15]}
        post("settings", {"pos": wide2, "off": ["th", "vid", "res"]}); g.set_viewport_size({"width": 2060, "height": 1330}); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(300); check("높은 날씨 카드는 시간별·주간 함께", g.locator("#wx section").count() == 2 and g.locator("#wx .wk>div").count() == 15 and not g.evaluate(OVER), str(g.evaluate(OVER))); g.screenshot(path=SHOTS / "open2.png")
        post("settings", {"pos": dict(wide2, clock=[7, 15, 9, 19], weather=[1, 1, 3, 25], bm=[3, 1, 9, 15], cal=[3, 15, 7, 25], memo=[9, 15, 13, 25]), "off": ["th", "vid", "res"]}); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(300); check("넓은 날씨 카드는 나란히", g.evaluate("document.querySelector('.wx .index').dataset.m") == "row" and not g.evaluate(OVER)); g.screenshot(path=SHOTS / "open2row.png"); post("settings", {"pos": None, "off": ["th"]}); g.reload(); g.wait_for_selector(".wx .deg")
        # 카드 크기에 따른 글자 크기
        px = lambda q: g.evaluate("q=>{const e=document.querySelector(q),c=e.closest('.card');return parseFloat(getComputedStyle(e).fontSize)*(+c.style.zoom||1)}", q.replace(" h2", {".bm h2": " .empty", ".ai h2": " .an b", ".memo h2": " .tt", ".cal h2": " .mnav b", ".sto h2": " .r b"}.get(q, " h2"))); base2 = {"clock": [1, 1, 3, 5], "weather": [1, 5, 3, 15], "bm": [3, 1, 6, 15], "vid": [6, 1, 13, 10], "res": [6, 10, 8, 15], "sto": [8, 10, 10, 15], "ai": [10, 10, 13, 15], "cal": [1, 15, 7, 25], "memo": [7, 15, 13, 25], "th": [10, 1, 13, 15]}
        g.set_viewport_size({"width": 2560, "height": 1330}); f0 = {k: px(".%s h2" % k) for k in ("bm", "ai", "memo", "cal", "sto")}; print("   보통 배치 배율", g.evaluate("Object.fromEntries([...document.querySelectorAll('.card')].map(c=>[c.dataset.card,+c.style.zoom||1]))"))
        post("settings", {"pos": dict(base2, weather=[1, 5, 3, 11], res=[1, 11, 3, 15], bm=[3, 1, 5, 7], sto=[3, 7, 5, 10], ai=[3, 10, 5, 15], vid=[5, 1, 13, 15], cal=[1, 15, 5, 21], memo=[1, 21, 4, 25]), "off": ["th"]}); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(500)
        f1 = {k: px(".%s h2" % k) for k in f0}; z1 = g.evaluate("JSON.stringify([...document.querySelectorAll('.card')].map(c=>c.style.zoom))"); g.wait_for_timeout(600); check("카드가 작으면 글자도 작게", all(f1[k] < f0[k] * .92 for k in f0) and f1["memo"] < f0["memo"] * .75 and min(f1.values()) > 11, str((f0, f1))); check("크기가 떨리지 않음", z1 == g.evaluate("JSON.stringify([...document.querySelectorAll('.card')].map(c=>c.style.zoom))"), z1); g.screenshot(path=SHOTS / "tiny.png")
        post("settings", {"pos": dict(base2, memo=[1, 1, 13, 25]), "off": [k for k in base2 if k != "memo"]}); g.reload(); g.wait_for_timeout(900); check("크게 늘려도 한도까지만", g.evaluate("+document.querySelector('.memo').style.zoom") == 1.2); post("settings", {"pos": None, "off": ["th"]}); g.reload(); g.wait_for_selector(".wx .deg")
        post("settings", {"pos": {"clock": [1, 1, 3, 5], "weather": [1, 5, 3, 13], "cal": [1, 13, 6, 25], "res": [3, 1, 5, 5], "sto": [3, 5, 6, 9], "ai": [3, 9, 6, 13], "bm": [6, 1, 9, 13], "memo": [9, 1, 13, 13], "vid": [6, 13, 13, 25], "th": [10, 1, 13, 15]}, "off": ["th"], "theme": "dark"}); g.set_viewport_size({"width": 2556, "height": 1370}); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(500); hs = g.evaluate("[...document.querySelectorAll('.card:not([hidden]) .hd h2')].map(e=>Math.round(parseFloat(getComputedStyle(e).fontSize)*(+e.closest('.card').style.zoom||1)*10)/10)"); check("카드 제목 크기가 모두 같음", max(hs) - min(hs) < .3, str(hs)); check("여러 카드를 섞은 배치", not g.evaluate(OVER), str(g.evaluate(OVER))); g.screenshot(path=SHOTS / "mine.png"); post("settings", {"pos": None, "off": ["th"], "theme": "light"}); g.reload(); g.wait_for_selector(".wx .deg")
        # 시계 크기와 날씨 장면
        fs = lambda: g.evaluate("parseFloat(getComputedStyle(document.querySelector('#ck-time')).fontSize)"); base = {k: v for k, v in zip(("clock", "weather", "bm", "cal", "sto", "ai", "memo", "th", "vid", "res"), ([1, 1, 3, 5], [1, 5, 3, 15], [3, 1, 7, 15], [1, 15, 7, 25], [7, 1, 10, 6], [7, 6, 10, 15], [7, 15, 13, 25], [10, 1, 13, 15], [10, 1, 13, 15], [10, 1, 13, 15]))}
        g.set_viewport_size({"width": 2060, "height": 1330}); sizes = []; post("settings", {"off": ["th", "vid", "res"]})
        for w, h in ((3, 2), (4, 2), (6, 3)):
            post("settings", {"pos": dict(base, clock=[1, 1, 1 + h, 1 + w], weather=[1, 1 + w, 1 + h, 15], bm=[1 + h, 1, 7, 15])}); g.reload(); g.wait_for_selector(".scene"); g.wait_for_timeout(200); sizes.append(fs()); o = g.evaluate(OVER)
            cut = g.evaluate("['#ck-time','#ck-date'].filter(q=>{const e=document.querySelector(q);return e.scrollWidth>e.clientWidth+2})"); check("시계 %dx%d" % (w, h), not o and not cut, str((o, cut))); g.screenshot(path=SHOTS / ("clock%d%d.png" % (w, h)), clip={"x": 0, "y": 60, "width": 1210, "height": 320})
        check("크게 늘리면 시각도 커짐", sizes[0] < sizes[1] < sizes[2] and sizes[2] > sizes[1] * 1.3, str(sizes)); post("settings", {"pos": None, "off": ["th"]})
        html = "<body style='margin:0;display:grid;grid-template-columns:repeat(4,1fr);gap:8px;background:#ddd'>"
        for code, day_ in ((0, 1), (2, 1), (3, 1), (45, 1), (61, 1), (75, 1), (95, 1), (0, 0)):
            WX["current"].update(weather_code=code, is_day=day_); g.reload(); g.wait_for_selector(".scene"); g.wait_for_timeout(150); g.locator(".scene").screenshot(path=SHOTS / ("sc%d_%d.png" % (code, day_)))
        WX["current"].update(weather_code=0, is_day=1); g.reload(); g.wait_for_selector(".scene")
        # 배경 사진
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (3000, 1900), "#7fa6c9"); dr = ImageDraw.Draw(im); dr.ellipse((2200, 200, 2500, 500), fill="#ffe3a8")
        for k, c in enumerate(("#5d83a8", "#3f6487", "#274864", "#16314a")): dr.polygon([(0, 900 + k * 220)] + [(x, 900 + k * 220 + int(160 * __import__("math").sin(x / (300 + 90 * k) + k * 2))) for x in range(0, 3001, 40)] + [(3000, 1900), (0, 1900)], fill=c)
        im.save(SHOTS / "bg.png"); g.set_viewport_size({"width": 2060, "height": 1330}); g.click("button:text-is('배경')"); g.wait_for_selector("dialog[open]"); g.wait_for_timeout(200)
        for a in ("dawn", "nightsea", "forest", "dune", "paper", "ink"):
            g.click("[data-n='art:%s']" % a); until("document.querySelector('.bgs .on').dataset.n=='art:%s'" % a); ok = g.evaluate("document.querySelector('.bgs .on img').naturalWidth>0"); check("기본 그림 " + a, ok)
        g.screenshot(path=SHOTS / "bgpick.png"); g.set_input_files("[name=bgfile]", str(SHOTS / "bg.png")); g.wait_for_selector(".bgs span img"); g.wait_for_timeout(600)
        check("배경 사진 적용", g.evaluate("document.documentElement.classList.contains('pic')") and g.evaluate("document.querySelector('.bgs span img').naturalWidth") <= 2560); g.screenshot(path=SHOTS / "bgset.png"); g.click("[aria-label=닫기]"); g.wait_for_timeout(3500); g.screenshot(path=SHOTS / "pic.png"); g.click("button:text-is('배경')"); g.wait_for_timeout(200); g.click("[data-n='art:dawn']"); g.wait_for_timeout(300); g.click("[aria-label=닫기]"); g.click("[data-t=dark]"); g.wait_for_timeout(500); g.screenshot(path=SHOTS / "picdark.png"); g.click("[data-t=light]")
        # 독립 창: 창 프로그램과 주고받는 말만 흉내 낸다
        g.add_init_script("if(location.port=='%s'){window.chrome=window.chrome||{};window.__m=[];window.chrome.webview={postMessage:m=>{__m.push(m);if(m.ask&&!window.__no)setTimeout(()=>__f({data:{threads:{open:m.open,away:m.away,layout:m.layout,layout2:m.layout2,width:m.width,wide:m.wide,broad:m.broad,cuts:m.cuts,shares:m.shares}}}))},addEventListener:(t,f)=>{window.__f=f}}}" % PORT)
        g.set_viewport_size({"width": 2000, "height": 1330}); g.goto(BASE); g.wait_for_selector(".wx .deg"); last = lambda: g.evaluate("__m.filter(m=>m.op=='threads').pop()")
        check("독립 창 시작 신호", last()["open"] == ["threads", "gemini"] and last()["width"] == 460 and last()["shares"]["threads"] == 55 and last()["every"] == 600, str(last())); check("독립 창 테마 신호", g.evaluate("__m.some(m=>m.op=='theme'&&m.dark===false)"))
        on = "[...document.querySelectorAll('#panes .on')].map(x=>x.textContent).join()"
        g.click("#panes >> text=Threads"); until(on + "=='Gemini'"); check("Threads만 닫기", last()["open"] == ["gemini"], str(last()))
        g.click("#panes >> text=Claude"); until(on + "=='Gemini,Claude'"); g.click("#panes >> text=ChatGPT"); until(on + "=='Gemini,Claude,ChatGPT'"); check("AI 셋을 함께", last()["open"] == ["gemini", "claude", "chatgpt"] and last()["ask"] is True, str(last()))
        g.click("#botbtn"); g.click("#bots [data-act=th-lay][data-k=grid]"); until("!!document.querySelector('#bots [data-act=th-lay][data-k=grid].on')"); check("좌우 2열", last()["layout"] == "grid" and last()["layout2"] == "stack" and g.locator("#bots").is_visible(), str(last())); g.screenshot(path=SHOTS / "bots.png")
        g.click("#bots [data-k='claude:1']"); until("!!document.querySelector(\"#bots [data-k='claude:1'].on\")"); check("새 창으로", last()["away"] == ["claude"], str(last())); g.click("#bots [data-act=th-all][data-k='1']"); until("document.querySelectorAll(\"#bots [data-k$=':1'].on\").length==4"); g.click("#bots [data-act=th-all][data-k='0']"); until("document.querySelectorAll(\"#bots [data-k$=':0'].on\").length==4")
        g.evaluate("window.__no=1"); g.click("#bots [data-act=th-lay2][data-k=grid]"); g.wait_for_timeout(300); check("창 프로그램이 막으면 그대로", g.locator("#bots [data-act=th-lay2][data-k=stack].on").count() == 1); g.evaluate("window.__no=0"); g.click("#bots [data-act=th-lay][data-k=stack]"); g.keyboard.press("Escape"); g.click("#panes >> text=Claude"); g.wait_for_timeout(300); g.click("#panes >> text=ChatGPT"); until(on + "=='Gemini'")
        post("settings", {"off": []}); g.reload(); g.wait_for_selector(".wx .deg"); g.click("[data-act=th-go] >> nth=0"); until(on + "=='Threads,Gemini'"); g.wait_for_timeout(200); check("키워드를 누르면 Threads로", last()["pane"] == "threads" and last()["url"].startswith("https://www.threads.com/search?q=") and "threads" in last()["open"], str(last()))
        vid = lambda: g.evaluate("__m.filter(m=>m.op=='video').pop()")
        check("전체 화면이 아니면 막대 없음", not g.locator("#tray").is_visible()); g.click("#fullbtn"); check("전체 화면 신호", g.evaluate("__m.filter(m=>m.op=='full').pop().on") is True)
        W = [{"id": str(i), "title": t, "exe": e, "icon": ""} for i, (t, e) in enumerate((("원고 - Word", "winword"), ("밀리의서재", "millie"), ("<b>홈 • 크롬", "chrome")))]; g.evaluate("w=>{__f({data:{full:true}});__f({data:{wins:w}})}", W); g.wait_for_selector("#tray"); check("켜진 창 목록", g.locator(".w1").count() == 3 and "<b>홈" in g.inner_text("#wins"))
        sh = lambda op: g.evaluate("o=>__m.filter(m=>m.op==o).pop()||null", op); g.click(".w1 >> nth=1"); check("창 앞으로", sh("win") == {"op": "win", "id": "1", "end": False}, str(sh("win"))); g.hover(".w1 >> nth=2"); g.locator(".w1 .x").nth(2).click(); check("창 닫기", sh("win") == {"op": "win", "id": "2", "end": True}, str(sh("win")))
        g.click("[data-k=files]"); check("탐색기", sh("shell")["name"] == "files"); g.click("[data-k=bluetooth]"); check("블루투스", sh("shell")["name"] == "bluetooth"); check("창 이름 신호", sh("name")["text"] == "Home Desk"); g.click("#tk-power"); g.wait_for_timeout(200); g.screenshot(path=SHOTS / "tray.png"); g.click("#power >> text=PC 종료"); g.wait_for_timeout(200); check("종료는 물어본 뒤에", sh("shell")["name"] == "shutdown")
        check("막대가 있어도 한 화면", g.evaluate("document.documentElement.scrollHeight<=innerHeight") and not g.evaluate(OVER)); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(200); check("전체 화면 기억", sh("full") == {"op": "full", "on": True}, str(sh("full"))); g.evaluate("__f({data:{full:false}})"); g.wait_for_timeout(300)
        check("위쪽 단추는 Threads와 AI 셋, 배치", g.locator("#panes button").count() == 5); g.click(".vpick >> text=YouTube"); g.wait_for_timeout(400); b2 = g.locator("#vid").bounding_box(); v = vid(); check("영상 카드 자리를 알림", v["site"] == "youtube" and v["show"] and abs(v["x"] - b2["x"]) < 2 and abs(v["w"] - b2["width"]) < 2, str((v, b2)))
        g.click("button:text-is('설정')"); g.wait_for_selector("dialog[open]"); g.wait_for_timeout(200); check("설정을 열면 영상을 감춤", vid()["show"] is False); g.click(".sets nav [data-k=side]"); g.select_option("dialog [name=every]", "30"); g.wait_for_timeout(300); check("Threads 새로 고침 간격", last()["every"] == 30, str(last())); g.screenshot(path=SHOTS / "settings2.png"); g.click("dialog [aria-label=닫기]"); g.wait_for_timeout(200); check("닫으면 다시 보임", vid()["show"] is True)
        g.click("#laybtn"); g.wait_for_timeout(200); check("카드 편집 중에는 감춤", vid()["show"] is False); g.click("#laybtn"); g.reload(); g.wait_for_selector(".wx .deg"); g.wait_for_timeout(300); check("다시 켜도 보던 곳", vid()["site"] == "youtube"); g.click("#vid-tabs >> text=끄기"); g.wait_for_timeout(300); check("영상 끄기", vid()["site"] == "")
        g.evaluate("__f({data:{threads:{open:['gemini'],width:700,shares:{threads:40,gemini:50}}}})"); until(on + "=='Gemini'"); g.reload(); g.wait_for_selector(".wx .deg"); check("배치 기억", last()["open"] == ["gemini"] and last()["width"] == 700 and last()["shares"]["threads"] == 40, str(last()))
        asked = []; cx.route("**/api/dock", lambda r: (asked.append(r.request.post_data_json), r.fulfill(json={}))); g.evaluate("__f({data:{outside:'gemini'}})"); g.wait_for_timeout(300); check("크롬으로 나란히 열기", asked == [{"pane": "gemini", "side": "right", "open": True}], str(asked))
        check("넘침 없음(독립 창)", not g.evaluate(OVER), str(g.evaluate(OVER))); g.screenshot(path=SHOTS / "host.png")
        # 보안
        rq = cx.request
        check("다른 사이트 요청 거절", rq.post(BASE + "/api/notes", data="{}", headers={"Origin": "https://evil.example"}).status == 403 and rq.get(BASE + "/api/state").status == 403 and rq.get(BASE + "/", headers={"Host": "evil.example"}).status == 403)
        check("파일 바깥 접근 거절", rq.get(BASE + "/..%2fserver.py").status == 404 and rq.get(BASE + "/icon/..%2f..%2fsettings.json").status == 404)
        check("화면 오류 0건", not [e for e in err if "400" not in e], str(err)); g.goto("about:blank"); g.wait_for_timeout(300); b.close()
    t = time.time(); srv.wait(20); check("창을 닫으면 자동 종료", 4 < time.time() - t < 12, "%.1f초" % (time.time() - t))
finally:
    if srv.poll() is None: srv.kill()
print("결과:", "모두 통과" if not fails else "실패 " + ", ".join(fails)); sys.exit(bool(fails))
