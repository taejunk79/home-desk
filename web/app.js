'use strict';
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');
const MAC = document.documentElement.dataset.os === 'mac', PC = MAC ? 'Mac' : 'PC', KEY = MAC ? '⌘' : 'Ctrl';
const TOKEN = $('meta[name=hd-token]').content, TAB = crypto.randomUUID(), pad = (n) => String(n).padStart(2, '0');
const iso = (d) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
const day = (s) => { const [y, m, d] = s.slice(0, 10).split('-').map(Number); return new Date(y, m - 1, d); };
const plus = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const diff = (s) => Math.round((day(s) - day(iso(new Date()))) / 864e5), DOW = '일월화수목금토';
const today = () => iso(new Date());
const ago = (ts) => { const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60)); return m < 1 ? '방금' : m < 60 ? m + '분 전' : m < 1440 ? Math.round(m / 60) + '시간 전' : Math.round(m / 1440) + '일 전'; };
const S = { set: null, bm: null, notes: [], subs: [], tab: 0, bmEdit: false, city: 0, day: today(), month: today().slice(0, 7), week: false, list: 'day', ev: [], calStatus: [], usage: {}, aiTab: 0, tag: '전체', lay: false, wins: [], full: false, wxTab: 0, mine: [] };

const me = () => (S.set && S.set.name) || 'Home Desk';
let toastT;
function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 3200); }
async function api(path, body) {
  const r = await fetch('/api/' + path, body === undefined ? { headers: { 'X-HD-Token': TOKEN } } : { method: 'POST', headers: { 'X-HD-Token': TOKEN, 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({ error: '응답을 읽지 못했습니다' }));
  if (r.status === 403 && d.error === 'expired' && Date.now() - (+sessionStorage.hdReload || 0) > 10000) { sessionStorage.hdReload = Date.now(); location.reload(); }
  if (!r.ok) throw new Error(d.error || '처리하지 못했습니다');
  return d;
}
const say = (e) => toast(e instanceof TypeError ? '서버에 연결하지 못했습니다' : e.message);
const run = (fn) => Promise.resolve().then(fn).catch(say);

/* ── 움직임 ── 처음 켤 때 카드가 차례로 떠오르고, 옆 칸을 여닫아 폭이 바뀌면 카드가 새 자리로 미끄러진다.
   Windows나 Mac의 설정에서 움직임을 줄였으면 바로 바뀐다 */
const EASE = 'cubic-bezier(.32,.72,0,1)', still = () => matchMedia('(prefers-reduced-motion:reduce)').matches;
const cardsNow = () => $$('#grid .card').filter((c) => !c.hidden);
let moving = 0, spots = new Map(), spotY = 0, spotW = 0, glideBy = 0, press = null;
const mark = () => { if (!moving) spotU = unit() * barZ, spots = new Map(cardsNow().map((c) => [c, c.getBoundingClientRect()])), spotY = scrollY, spotW = innerWidth; };
/* 움직이는 동안에는 자리를 재지 않는다. 다 멎으면 영상 자리와 색인 이음새를 다시 맞춘다 */
let held = null;   // 채비하는 동안 멈춰 둔 움직임. 새 배치를 다 그린 뒤에 옆 칸과 한꺼번에 떠난다
const play = (el, keys, o) => { const a = el.animate(keys, o); if (held) { a.pause(); held.push(a); } return a; };
const together = (seats, n) => { const L = held; held = null; const off = () => { if (!L) return; L.forEach((a) => a.play()); tell({ op: 'slid', seats, n }); }; requestAnimationFrame(() => requestAnimationFrame(off)); };
async function move(list) { if (!list.length) return; moving++; placeVideo(); await Promise.allSettled(list.map(([el, from, o]) => play(el, [from, { opacity: 1, transform: 'none' }], { easing: EASE, fill: 'backwards', ...o }).finished)); if (!--moving) { mark(); seam(); placeVideo(); } }
function reveal() {
  const r = document.documentElement; if (!r.classList.contains('boot')) return;
  if (document.hidden) { document.addEventListener('visibilitychange', reveal, { once: true }); return; }
  const fits = r.scrollHeight <= innerHeight; r.classList.remove('boot'); if (still()) return mark(); if (fits) r.style.overflow = 'hidden';   // 떠오르는 동안 스크롤 막대가 비치지 않게
  const L = cardsNow().map((c) => [c, c.getBoundingClientRect()]).sort((a, b) => a[1].top + a[1].left * .6 - b[1].top - b[1].left * .6);
  move([[$('.top'), { opacity: 0, transform: 'translateY(-10px)' }, { duration: 500 }], ...L.map(([c], i) => [c, { opacity: 0, transform: 'translateY(26px) scale(.96)' }, { duration: 620, delay: 40 + i * 38 }])]).then(() => { r.style.overflow = ''; });
}
/* 옆 칸과 카드가 같은 곡선으로 함께 움직인다. app/HomeDesk.cs의 Motion.Ease와 같은 식이다 */
const spring = (t, k = 6.5) => (1 - (1 + k * t) * Math.exp(-k * t)) / (1 - (1 + k) * Math.exp(-k)), SPRING = `linear(${Array.from({ length: 41 }, (_, i) => spring(i / 40).toFixed(4)).join(',')})`;
const unit = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
/* 카드의 글자는 메인 화면의 폭에 맞추지만, 위쪽 메뉴와 색인, 옆 정보는 창 전체의 폭에 맞춘다. 옆 칸을 여닫아도 글자 크기가 그대로다 */
let barZ = 1;
function barSize() {
  const r = document.documentElement.style, w = parseFloat(r.getPropertyValue('--bgw')), h = innerHeight, k = parseFloat(r.getPropertyValue('--k')) || 1; if (!w || !h) return;
  const full = k * (zone(w).split(',')[1] === 'true' ? 14 : Math.min(26, Math.max(13, Math.min(.00755 * w, .0124 * h)))), set = (z) => { barZ = z; r.setProperty('--z', z.toFixed(4)); };
  let z = Math.max(.8, Math.min(1.7, full / unit())); if (Math.abs(z - barZ) < .002) return; set(z);
  const mid = (q) => { const b = $(q).getBoundingClientRect(); return b.top + b.height / 2; };
  while (z > 1 && mid('.top .tools>:last-child') - mid('.top h1') > 8) set(z = Math.max(1, z - .04));   // 좁아서 두 줄이 되면 한 줄에 들어갈 만큼만 줄인다
}
function flip(ms, dx = 0) {
  const L = [];
  for (const [c, a] of spots) { const b = c.getBoundingClientRect(), z = +(c.style.zoom || 1); if (!a.width || !b.width || Math.abs(a.width - b.width) + Math.abs(a.left + dx - b.left) < 2) continue; const w = a.width / b.width, h = a.height / b.height;
    if (Math.min(w, h) < .7 || Math.max(w, h) > 1.45) { L.push([c, { opacity: 0, transform: 'translateY(18px) scale(.98)' }, { duration: ms }]); continue; }   // 배치가 크게 바뀌면 글자가 찌그러지므로 제자리에서 떠오른다
    c.style.transformOrigin = '0 0'; L.push([c, { transform: `translate(${(a.left + dx - b.left) / z}px,${(a.top + spotY - b.top - scrollY) / z}px) scale(${w},${h})` }, { duration: ms, easing: SPRING }]); }
  if (L.length) move(L).then(() => L.forEach(([c]) => { c.style.transformOrigin = ''; }));
}
/* 위쪽 막대의 바탕은 늘이고, 그 안의 것은 옮긴다. 폭이나 여백을 움직이면 매번 배치를 다시 셈해 프레임이 반으로 떨어진다 */
function bars(px, left, ms, k) {
  const o = { duration: ms, easing: SPRING, fill: 'backwards' }, end = { transform: 'none' };
  for (const [q, pseudo] of [['.top', '::before'], ['#sites', '::after'], ['#stage', '::before']]) { const el = $(q), w = el.getBoundingClientRect().width; if (w) { play(el, [{ transform: `scaleX(${(w - px) / w})` }, end], { ...o, pseudoElement: pseudo }); el.style.setProperty('--from', left ? '100%' : '0'); } }
  for (const [q, at, goes] of [['.top h1', '0 50%', left], ['.top .tools', '100% 50%', !left], ['#sites .home', '0 50%', left], ['#sites .sts', '0 50%', left], ['.sta', '100% 50%', !left], ['#side2', '100% 0', !left]]) { const el = $(q); if (!el) continue; const s = q.startsWith('.') ? k : 1; play(el, [{ transform: `translateX(${goes ? (left ? px : -px) / barZ : 0}px) scale(${s})`, transformOrigin: at }, { transform: 'none', transformOrigin: at }], o); }
}
const zone = (w, h = innerHeight) => [w <= 900, w <= 1199 || (w <= 1599 && w / h <= 1.3) || w / h <= 1.1, w >= 1600 && w / h >= 2.1].join();   // app.css에서 배치가 바뀌는 폭
/* 좁을 때의 배치(cz)와 아주 넓을 때의 배치(wz)는 이 표시를 따른다. 옆 칸이 들어오기 전에 미리 바꿔, 카드가 옆 칸과 함께 새 자리로 간다 */
const setZone = (w) => { const z = zone(w).split(','), c = document.documentElement.classList; c.toggle('cz', z[1] === 'true'); c.toggle('wz', z[2] === 'true'); };
setZone(innerWidth);
let pre = 0, preT, leaving = null, spotU = 0, calmT;
/* 움직이는 동안 카드를 그림 한 장씩으로 만들어 옮기고(글자를 매번 새로 그리지 않는다), 크기에 딸린 작은 효과는 멈춘다.
   카드는 늘 그림 한 장씩으로 둔다(app.css의 will-change). 움직이는 도중에 바꾸면 새로 그리는 동안 카드가 한 장면 사라진다 */
const settle = (ms) => { const c = document.documentElement.classList; c.add('sliding'); clearTimeout(calmT); calmT = setTimeout(() => c.remove('sliding'), ms); };
function unpre() { clearTimeout(preT); if (!pre) return; pre = 0; for (const k of ['--w', '--pl', '--pr']) document.documentElement.style.removeProperty(k); setZone(innerWidth); }
/* 들어올 때: 창이 아직 넓은 동안 카드만 미리 비켜 선다. 옆 칸이 멎고 창이 좁아지면 덧댄 여백을 걷으므로 보이는 것은 그대로다 */
/* 사이트와 영상은 창 프로그램이 얹은 것이라, 갈 자리를 미리 알려 카드와 함께 옮기게 한다. 옮기는 동안에는 자리를 따로 보내지 않는다 */
let ride = 0, rideT;
const alight = () => { clearTimeout(rideT); if (ride) { ride = 0; placeVideo(); } }, board = (ms) => { ride = 1; clearTimeout(rideT); rideT = setTimeout(alight, ms); };
const seats = () => (S.at ? [[S.at, '#sb']] : [['vid', '#vid'], ['card', '#web']]).map(([id, q]) => { const b = $(q).getBoundingClientRect(), r = devicePixelRatio; return { id, x: Math.round(b.left * r), y: Math.round(b.top * r), w: Math.round(b.width * r), h: Math.round(b.height * r) }; }).filter((b) => b.w > 0 && b.h > 0);
function slide(d) {
  const px = d.px / devicePixelRatio, ready = () => requestAnimationFrame(() => tell({ op: 'slid', n: d.n })), r = document.documentElement.style; glideBy = 0;
  if (still() || document.hidden || S.lay) { leaving = null; alight(); return ready(); }
  settle(d.ms + 500); board(d.ms + 900);
  if (!d.show) { leaving = { ...d, px, until: Date.now() + 700 }; if (Math.abs(innerWidth - spotW) > 40) leave(); return; }
  const w = innerWidth - px; if (zone(w)[0] !== zone(innerWidth)[0]) { glideBy = Date.now() + d.ms + 900; alight(); return ready(); }
  mark(); const u = unit() * barZ, big = zone(w) !== zone(innerWidth); pre = innerWidth; let to;
  const lay = () => { setZone(w); r.setProperty('--w', w / 100 + 'px'); r.setProperty(d.left ? '--pl' : '--pr', px + 'px'); fitCards(); to = seats(); held = []; bars(-px, d.left, d.ms, u / (unit() * barZ)); };
  clearTimeout(preT); preT = setTimeout(unpre, d.ms + 2000);
  if (big && document.startViewTransition && cardsNow().length) return morph(lay, () => together(to, d.n), d.ms);
  lay(); flip(d.ms); together(to, d.n);
}
/* 배치가 통째로 바뀔 때(둘째 옆 칸을 열어 좁은 배치가 될 때)는 카드마다 옛 모습이 새 모습으로 녹아들며 새 자리로 간다.
   전에는 옆 칸이 다 들어온 뒤에야 한꺼번에 바뀌었다 */
let vt = null;
const unmorph = () => { if (vt) { const t = vt; vt = null; t.skipTransition(); } };
function morph(lay, fire, ms) {
  unmorph(); const C = cardsNow(), root = document.documentElement, clear = () => C.forEach((c) => { c.style.viewTransitionName = ''; });
  C.forEach((c, i) => { c.style.viewTransitionName = 'c' + i; }); root.style.setProperty('--vtd', ms + 'ms'); root.style.setProperty('--vte', SPRING); moving++; placeVideo();
  let laid = 0; const t = vt = document.startViewTransition(() => { laid = 1; lay(); });
  t.ready.then(() => { for (const a of document.getAnimations()) if (held && a.effect && String(a.effect.pseudoElement).startsWith('::view-transition')) { a.pause(); held.push(a); } fire(); },
    () => { if (!laid) lay(); flip(ms); fire(); });   // 넘어가기를 못 했으면 전처럼 옮긴다
  t.finished.finally(() => { clear(); if (vt === t) vt = null; if (!--moving) { mark(); seam(); placeVideo(); } });
}
function leave() { unmorph(); const d = leaving; leaving = null; document.documentElement.style.setProperty('--bgx', -d.x / devicePixelRatio + 'px'); fitCards(); const to = seats(); held = []; flip(d.ms, d.left ? d.px : 0); bars(d.px, d.left, d.ms, spotU / (unit() * barZ)); together(to, d.n); board(d.ms + 80); }
function glide() {   // 그 밖에 폭이 바뀔 때
  if (!pre) setZone(innerWidth);
  const r = document.documentElement.style; if (innerWidth >= parseFloat(r.getPropertyValue('--bgw')) - 2) r.setProperty('--bgx', '0px');   // 왼쪽 옆 칸이 나가며 화면이 넓어진 순간에도 그림이 제자리에 있게
  const drawn = () => requestAnimationFrame(() => requestAnimationFrame(() => tell({ op: 'slid' })));   // 새로 그렸으니 덮은 것을 걷어도 된다
  if (pre && innerWidth !== pre) { unpre(); spotW = innerWidth; fitCards(); alight(); return drawn(); }
  if (leaving && Date.now() < leaving.until) return leave();
  if (still() || Date.now() > glideBy || S.lay || document.hidden) return;
  if (Math.abs(innerWidth - spotW) > 40) { glideBy = 0; flip(420); drawn(); }
}
let markT; addEventListener('resize', () => { glide(); clearTimeout(markT); markT = setTimeout(mark, 250); });
addEventListener('pointerdown', (e) => { press = [e.clientX, e.clientY, Date.now()]; }, true); addEventListener('keydown', () => { press = null; }, true);
const bounce = (id) => { const i = $(`.tile[data-id="${id}"] i,.qk>button[data-id="${id}"] i`); if (i && !still()) i.animate([{ transform: 'none' }, { transform: 'scale(1.18)', offset: .3 }, { transform: 'scale(.96)', offset: .62 }, { transform: 'none' }], { duration: 480, easing: 'ease-in-out' }); };

/* ── 그림 기호 ── */
const IC = { clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', weather: '<path d="M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 9.500 4.300 4.300 0 0 0 7 18z"/>', bm: '<path d="M6 4h12v16l-6-4-6 4z"/>', cal: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>', sto: '<rect x="4" y="5" width="16" height="6" rx="1.500"/><rect x="4" y="13" width="16" height="6" rx="1.500"/><path d="M8 8h.01M8 16h.01"/>', ai: '<path d="M12 4v4M12 16v4M4 12h4M16 12h4"/><circle cx="12" cy="12" r="3"/>', memo: '<path d="M6 4h9l4 4v12H6z"/><path d="M9 12h6M9 16h4"/>', th: '<path d="M5 6h14v10h-7l-4 3v-3H5z"/>', res: '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>', vid: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9l5 3-5 3z"/>', web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3.500 6 3.500 9s-.5 6-3.500 9c-3-3-3.500-6-3.500-9s.5-6 3.500-9z"/>', rec: '<path d="M6 3h8l4 4v14H6z"/><path d="M12 10v4l2.500 1.500"/>', tm: '<circle cx="12" cy="13.500" r="7.500"/><path d="M12 9.500v4M9.500 3h5"/>' };
$$('.card .hd').forEach((h) => h.insertAdjacentHTML('afterbegin', `<span class="ic" aria-hidden="true"><svg viewBox="0 0 24 24">${IC[h.closest('.card').dataset.card]}</svg></span>`));
function wi(c, dark) {
  const sun = (x, y, k) => dark ? `<path transform="translate(${x} ${y}) scale(${k})" d="M2-8a8 8 0 1 0 6 11A7 7 0 0 1 2-8z" fill="#8f9bc4"/>` : `<g transform="translate(${x} ${y}) scale(${k})"><circle r="4.500" fill="#f0a63c"/><path d="M0-8v2M0 6v2M-8 0h2M6 0h2M-5.700-5.700l1.400 1.400M4.300 4.300l1.400 1.400M-5.700 5.700l1.400-1.400M4.300-4.300l1.400-1.400" stroke="#f0a63c" stroke-width="2" stroke-linecap="round"/></g>`;
  const cloud = (y, f) => `<path transform="translate(0 ${y})" d="M7 17h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 8.500 4.300 4.300 0 0 0 7 17z" fill="${f}"/>`, G = '#9a9aa5', rain = '<path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3" stroke="#4b83e0" stroke-width="2" stroke-linecap="round"/>';
  const b = c === 0 ? sun(12, 12, 1.15) : c < 3 ? sun(16, 8, .8) + cloud(3, G) : c === 3 ? cloud(0, G) : c < 50 ? cloud(-3, G) + `<path d="M5 18h14M7 21h10" stroke="${G}" stroke-width="2" stroke-linecap="round"/>` : (c > 67 && c < 78) || c === 85 || c === 86 ? cloud(-2, G) + '<path d="M8 19h.01M12 21h.01M16 19h.01" stroke="#6fa8ee" stroke-width="3" stroke-linecap="round"/>' : c > 94 ? cloud(-2, G) + '<path d="M13 13l-3 5h4l-3 5" fill="none" stroke="#f0a63c" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' : cloud(-2, G) + rain;
  return `<svg class="wi" viewBox="0 0 24 24" aria-hidden="true">${b}</svg>`;
}

/* 지금 날씨를 그린 장면. 낮과 밤, 구름의 양, 비·눈·안개·번개에 따라 달라진다 */
function scene(c, lit) {
  const fog = c >= 45 && c < 50, snow = (c > 67 && c < 78) || c === 85 || c === 86, storm = c > 94, wet = (c >= 50 && !snow), dull = c === 3 || fog || snow || wet, few = c === 1 || c === 2;
  const sky = !lit ? (dull ? ['#1b2230', '#3a4558'] : ['#0d1730', '#34497a']) : storm ? ['#3a4152', '#717b8c'] : wet ? ['#4d6078', '#8fa1b3'] : snow ? ['#7f93ab', '#c9d5e1'] : dull ? ['#6a7d92', '#a9b7c4'] : ['#2f78c8', '#9fcdf0'];
  const g = !lit ? ['#16233a', '#0e1828'] : snow ? ['#e9eff5', '#f8fbfd'] : dull ? ['#4a6157', '#374b43'] : ['#4f8a63', '#376a4b'];
  const cloud = (x, y, k, f, o) => `<g class="drift"><path transform="translate(${x} ${y}) scale(${k})" opacity="${o}" fill="${f}" d="M12 40h62a16 16 0 0 0 2-32A24 24 0 0 0 31 9 17 17 0 0 0 12 40z"/></g>`;
  const f = !lit ? '#5d6a82' : storm ? '#59616f' : wet ? '#aab5c1' : '#ffffff', rows = (n, draw) => Array.from({ length: n }, (_, i) => draw((i * 67) % 250, (i * 41) % 190 - 60, i)).join('');
  const disc = lit ? '<circle cx="186" cy="38" r="30" fill="#ffe9a8" opacity=".35"/><circle cx="186" cy="38" r="18" fill="#ffd35c"/>' : '<circle cx="188" cy="34" r="15" fill="#f2f0dc"/><circle cx="181" cy="30" r="13" fill="#1b2a50"/>' + rows(16, (x, y, i) => `<circle cx="${x}" cy="${(i * 23) % 70 + 5}" r="${i % 3 ? .8 : 1.300}" fill="#fff" opacity=".8"/>`);
  return `<svg viewBox="0 0 240 130" preserveAspectRatio="xMaxYMid slice" aria-hidden="true"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient></defs><rect width="240" height="130" fill="url(#sky)"/>${dull ? '' : disc}
${few ? cloud(128, 34, .85, f, .95) + cloud(40, 14, .5, f, .7) : ''}${dull ? cloud(20, 4, 1, f, .75) + cloud(150, 2, 1.050, f, .8) + cloud(92, 20, 1.200, f, .95) : ''}
<path d="M0 104C40 84 78 92 120 100S200 88 240 96V130H0z" fill="${g[0]}"/><path d="M0 116C50 104 110 118 160 110S220 108 240 112V130H0z" fill="${g[1]}"/>
${wet ? `<g class="fall" stroke="#d7e6f7" stroke-width="${c < 58 ? 1 : 1.600}" stroke-linecap="round" opacity=".8">${rows(c < 58 ? 24 : 40, (x, y) => `<path d="M${x} ${y}v60" stroke-dasharray="8 52"/>`)}</g>` : ''}${snow ? `<g class="fall slow" fill="#fff">${rows(44, (x, y, i) => `<circle cx="${x}" cy="${y}" r="${i % 3 ? 1.500 : 2.400}"/><circle cx="${x}" cy="${y + 60}" r="${i % 3 ? 1.500 : 2.400}"/>`)}</g>` : ''}
${storm ? '<path d="M176 44l-15 27h13l-9 25 27-34h-14l9-18z" fill="#ffd35c"/>' : ''}${fog ? '<g class="drift" stroke="#eef2f5" stroke-width="7" stroke-linecap="round" opacity=".55"><path d="M10 66h150M70 82h170M0 98h180"/></g>' : ''}</svg>`;
}

/* ── 시계 ── */
function sun(date, lat, lon, alt) {
  const r = Math.PI / 180, n = Math.floor(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 864e5 - 10957), M = (357.5291 + .98560028 * (n - lon / 360)) % 360;
  const C = 1.9148 * Math.sin(M * r) + .02 * Math.sin(2 * M * r) + .0003 * Math.sin(3 * M * r), L = (M + C + 282.9372) % 360;
  const noon = n + .0008 - lon / 360 + .0053 * Math.sin(M * r) - .0069 * Math.sin(2 * L * r), dec = Math.asin(Math.sin(L * r) * Math.sin(23.4397 * r));
  const c = (Math.sin(alt * r) - Math.sin(lat * r) * Math.sin(dec)) / (Math.cos(lat * r) * Math.cos(dec));
  if (c < -1 || c > 1) return null;
  const w = Math.acos(c) / r / 360, at = (j) => new Date((j + 10957.5) * 864e5);
  return [at(noon - w), at(noon + w)];
}
function clock() {
  const d = new Date(), c = S.set.cities[0], hm = (x) => x.getHours() + ':' + pad(x.getMinutes());
  $('#ck-time').textContent = hm(d);
  $('#ck-date').textContent = `${d.getFullYear()}년 ${d.getMonth() + 1}월 ${d.getDate()}일 ${DOW[d.getDay()]}요일`;
  const mark = () => { const ln = $('#ck-sun'), mk = clock.sun; if (mk) { const v = Math.max(0, Math.min(100, (d - mk[0]) / (mk[1] - mk[0]) * 100)); $('u', ln).style.width = v + '%'; $('s', ln).style.left = v + '%'; } };
  const key = iso(d) + c.name; if (clock.key === key) return mark(); clock.key = key;
  const t = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 4 - (d.getDay() || 7)), wk = Math.ceil(((t - new Date(t.getFullYear(), 0, 1)) / 864e5 + 1) / 7);
  const a = sun(d, c.lat, c.lon, -.833), g = sun(d, c.lat, c.lon, 6), b = sun(d, c.lat, c.lon, -6);
  clock.sun = a; $('#ck-sun').innerHTML = a ? `<span aria-label="일출">${hm(a[0])}</span><i><u></u><s></s></i><span aria-label="일몰">${hm(a[1])}</span>` : '';
  const len = a && Math.round((a[1] - a[0]) / 6e4);
  $('#ck-sub').textContent = `${c.name} · ${['겨울', '봄', '여름', '가을'][Math.floor(((d.getMonth() + 1) % 12) / 3)]} · ${wk}주차` + (a ? ` · 낮 ${Math.floor(len / 60)}시간 ${len % 60}분` : '');
  mark();
  if (a && g && b) $('[data-card=clock]').title = `골든아워 ${hm(a[0])}~${hm(g[0])}, ${hm(g[1])}~${hm(a[1])}\n블루아워 ${hm(b[0])}~${hm(a[0])}, ${hm(a[1])}~${hm(b[1])}`;
}

/* 카드 크기에 맞춰 안의 글자·아이콘·여백을 함께 줄이고 늘린다. 값은 글자가 보통 크기일 때의 [가로, 세로] 칸이며,
   이보다 작아지면 바로 줄고 커지면 조금씩 는다. 시계는 스스로 맞추고, 영상은 사이트가 그리므로 뺀다 */
const COMFY = { weather: [10, 2], bm: [10, 3], cal: [10, 6], sto: [5, 2], ai: [5, 3], memo: [10, 6], res: [5, 2], th: [7, 2], rec: [5, 3], tm: [4, 2] };
function fitCards() {
  barSize();
  if (!S.set) return; const u = parseFloat(getComputedStyle(document.documentElement).fontSize), fixed = getComputedStyle($('#laybtn')).display === 'none', wide = !$('#grid').classList.contains('cu') && document.documentElement.classList.contains('wz'), low = Math.min(1, Math.max(.7, 11.2 / u)), p = P();
  for (const c of $$('.card')) {
    const k = c.dataset.card, q = COMFY[k]; if (!q || c.hidden) continue; const m = Math.min((p[k][3] - p[k][1]) / q[0], (p[k][2] - p[k][0]) / q[1]);
    const z = fixed || wide ? 1 : Math.round((m < 1 ? Math.max(low, m ** .65) : Math.min(1.2, m ** .5)) * 100) / 100;
    if (+(c.style.zoom || 1) !== z) { c.style.zoom = z; c.style.setProperty('--z', z); }
  }
}

/* 색인이 둘뿐인 카드(날씨, AI·구독)는 넓거나 높아지면 색인을 접고 둘을 함께 보여 준다. 크기는 글자 크기(rem)로 잰다 */
/* 색인과 내용이 만나는 높이를 화면의 픽셀에 딱 맞춘다. 픽셀 중간에 걸리면 반투명한 두 면 사이에 가는 줄이 보인다 */
function seam() {
  const r = devicePixelRatio || 1;
  $$('.index').forEach((x) => {
    const t = x.querySelector('.tabs'); const p = x.querySelector('.page'); if (!t || !p || !t.offsetParent) return;
    x.style.paddingTop = ''; const y = p.getBoundingClientRect().top * r; const gap = Math.ceil(y - .01) - y; if (gap < .01) return;
    const z = +(x.closest('.card').style.zoom || 1); x.style.paddingTop = `${gap / r / z}px`;
  });
}
function open2(q, wide, tall) {
  const x = $(q).closest('.index'), u = parseFloat(getComputedStyle(document.documentElement).fontSize), m = x.offsetWidth / u >= wide ? 'row' : x.offsetHeight / u >= tall ? 'col' : '';
  x.classList.toggle('open2', !!m); x.dataset.m = m; return m;
}
const both = (L) => L.map(([n, h]) => `<section><h3>${n}</h3>${h}</section>`).join('');

/* ── 날씨 ── */
const sky = (c) => c === 0 ? '맑음' : c < 3 ? '구름 조금' : c === 3 ? '흐림' : c < 50 ? '안개' : c < 58 ? '이슬비' : c < 68 ? '비' : c < 78 ? '눈' : c < 83 ? '소나기' : c < 87 ? '눈' : '뇌우';
function cities() {
  const L = S.set.cities; $('#cities').innerHTML = (L.length < 2 ? '' : L.map((c, i) => `<button data-act="city" data-i="${i}" aria-pressed="${i === S.city}" class="${i === S.city ? 'on' : ''}">${esc(c.name)}</button>`).join('')) + '<button data-act="city-open" class="more" title="날씨 지역 추가·삭제">＋ 지역</button>';
  $('#wx-tabs').innerHTML = ['시간별', '주간'].map((n, i) => `<button class="tb${i === S.wxTab ? ' on' : ''}" data-act="wx-tab" data-i="${i}" aria-pressed="${i === S.wxTab}">${n}</button>`).join('');
}
function drawWx() {
  soonInfo();
  cities(); const w = S.wx, c = S.set.cities[S.city]; if (!w) return;
  const r = Math.round, h = w.hourly, i = Math.max(0, h.time.findIndex((t) => t >= w.current.time.slice(0, 13))), at = new Date(w.at * 1000), rain = (v) => `<small class="pr${v >= 40 ? ' wet' : ''}">${v ?? 0}%</small>`;
  $('#scene').innerHTML = `${scene(w.current.weather_code, w.current.is_day !== 0)}<div class="deg">${r(w.current.temperature_2m)}°</div><b>${esc(c.name)} · ${sky(w.current.weather_code)}</b><span>체감 ${r(w.current.apparent_temperature)}° · 습도 ${w.current.relative_humidity_2m}%</span><span>${w.stale ? '전에 받은 날씨' : `${at.getHours()}:${pad(at.getMinutes())} 갱신`} · 바람 ${w.current.wind_speed_10m}m/s</span>`;
  const cell = (on, t, tip, ic, body) => `<div class="${on ? 'now' : ''}" title="${tip}"><span>${t}</span>${ic}${body}</div>`;
  const week = () => `<div class="wk">${w.daily.time.map((d, k) => cell(!k, k ? DOW[day(d).getDay()] : '오늘', sky(w.daily.weather_code[k]), wi(w.daily.weather_code[k]), `<b>${r(w.daily.temperature_2m_max[k])}° <i>${r(w.daily.temperature_2m_min[k])}°</i></b>${rain(w.daily.precipitation_probability_max[k])}`)).join('')}</div>`;
  const hours = () => `<div class="wk">${[0, 3, 6, 9, 12, 15, 18, 21].filter((k) => h.time[i + k]).map((k) => { const n = i + k, H = +h.time[n].slice(11, 13), code = (h.weather_code || [])[n] ?? 0; return cell(!k, k ? H + '시' : '지금', sky(code), wi(code, H < 7 || H > 18), `<b>${r(k ? h.temperature_2m[n] : w.current.temperature_2m)}°</b>${rain((h.precipitation_probability || [])[n])}`); }).join('')}</div>`;
  $('#wx').innerHTML = open2('#wx', 46, 16) ? both([['시간별', hours()], ['주간', week()]]) : S.wxTab ? week() : hours();
}
async function weather() {
  const mine = S.city, c = S.set.cities[mine]; cities();
  try { const w = await api(`weather?lat=${c.lat}&lon=${c.lon}`); if (mine !== S.city) return; S.wx = w; drawWx(); } catch (e) { if (mine === S.city) { S.wx = null; $('#scene').innerHTML = ''; $('#wx').innerHTML = `<div class="empty">${esc(e instanceof TypeError ? '서버에 연결하지 못했습니다' : e.message)}</div><button class="b s" data-act="wx-again">다시 시도</button>`; } }
}

/* ── 즐겨찾기 ── */
const PAL = ['#2f6b4f', '#2b62c9', '#a63d78', '#1e6f9f', '#8a5a00', '#6a4bb5', '#45526a', '#a8452a'];
const hue = (s) => PAL[[...s].reduce((a, c) => a + c.codePointAt(0), 0) % PAL.length];
const face = (i) => i.icon ? `<i class="img"><img src="/icon/${esc(i.icon)}" alt="" draggable="false"></i>` : `<i style="background:${hue(i.name)}">${esc([...i.name][0].toUpperCase())}</i>`;
const tab = () => S.bm.tabs[S.tab] || S.bm.tabs[S.tab = 0];
const isQuick = (id) => S.bm.quick.some((i) => i.id === id);
/* 카드 제목 옆의 빠른 실행. 많아지면 아이콘이 함께 작아지고, 그래도 넘치면 옆으로 넘긴다 */
function quickBar() {
  const L = S.bm.quick = S.bm.quick || [], x = ($('#bm-quick .ql') || {}).scrollLeft || 0;
  $('#bm-quick').innerHTML = (L.length ? `<div class="ql">${L.map((i, k) => `<div class="qk" data-id="${i.id}" data-k="${k}"${S.bmEdit ? ' draggable="true"' : ''}><button data-act="${S.bmEdit ? 'bm-item' : 'bm-go'}" data-id="${i.id}" title="${esc(i.name + (i.url ? '\n' + i.url : ''))}" aria-label="${esc(i.name)}">${face(i)}</button>${S.bmEdit ? `<button class="x" data-act="bm-drop" data-id="${i.id}" aria-label="${esc(i.name)} 빼기">×</button>` : ''}</div>`).join('')}</div>` : '')
    + `<button class="qa" data-act="qk-add" title="빠른 실행에 추가" aria-label="빠른 실행에 추가">+${L.length ? '' : '<span>빠른 실행</span>'}</button>`;
  $('#bm-quick').classList.toggle('edit', S.bmEdit); if (x) $('#bm-quick .ql').scrollLeft = x;
}
function bookmarks() {
  const t = tab(); quickBar(); $('#bm-edit').textContent = S.bmEdit ? '완료' : '편집'; $('#bm-edit').classList.toggle('on', S.bmEdit);
  $('#bm-tabs').innerHTML = S.bm.tabs.map((x, i) => `<button class="tb${i === S.tab ? ' on' : ''}" data-act="tab" data-i="${i}" data-tab="${x.id}" aria-pressed="${i === S.tab}" title="${esc(x.name)}">${esc(x.name)}</button>`).join('') + '<button class="tb add" data-act="tab-add" aria-label="색인 추가">+</button>';
  $('#bm-page').innerHTML = (S.bmEdit ? `<div class="tip"><span>항목을 누르면 고치고, 끌면 순서나 색인이 바뀝니다. 제목 옆으로 끌면 빠른 실행에도 들어갑니다.</span><button class="b s" data-act="tab-move" data-by="-1" aria-label="색인 왼쪽으로">← 색인</button><button class="b s" data-act="tab-move" data-by="1" aria-label="색인 오른쪽으로">색인 →</button><button class="b s" data-act="tab-name">이름 바꾸기</button><button class="b s red" data-act="tab-drop">색인 삭제</button></div>` : '')
    + `<div class="tiles">${t.items.map((i, k) => `<div class="wrap" data-id="${i.id}" data-k="${k}"${S.bmEdit ? ' draggable="true"' : ''}>${S.bmEdit ? `<button class="x" data-act="bm-drop" data-id="${i.id}" aria-label="${esc(i.name)} 빼기">×</button>` : ''}<button class="tile" data-act="${S.bmEdit ? 'bm-item' : 'bm-go'}" data-id="${i.id}" title="${esc(i.name + (i.url ? '\n' + i.url : ''))}">${face(i)}<span class="el">${esc(i.name)}</span></button></div>`).join('')}<button class="tile plus" data-act="bm-add"><i>+</i>추가</button></div>`
    + (t.items.length ? '' : '<p class="empty">아직 비어 있습니다. <b>추가</b>로 사이트나 프로그램을 넣거나, 위의 <b>가져오기</b>로 바탕화면 바로가기를 한꺼번에 넣으세요.</p>');
}
const findItem = (id) => [...S.bm.tabs.flatMap((t) => t.items), ...S.bm.quick].find((i) => i.id === id);
function openSite(u) { if (/^https?:\/\//i.test(u)) window.open(u, '_blank', 'noopener,noreferrer'); }
/* 창 프로그램 안에서 볼 수 있는 항목이면 그 주소. 프로그램이나 문서면 빈 글자 */
const fileUrl = (p) => 'file:///' + p.replace(/\\/g, '/').split('/').map((x, n) => n ? encodeURIComponent(x) : x).join('/');
const viewUrl = (i) => i.kind === 'web' ? i.url : /^[a-z]:.*\.(html?|pdf|svg)$/i.test(i.path || '') ? fileUrl(i.path) : '';
/* 여는 곳. Home Desk와 단독 창은 창 프로그램(Windows)에서만 된다 */
const inHost = (k) => k !== 'in' && k !== 'win' || (HOST && S.app), WHERE = () => [['in', 'Home Desk'], ['win', '단독 창'], ['chrome', '크롬'], ['edge', '엣지'], ['out', '기본 브라우저']].filter(([k]) => inHost(k)), sitesAt = () => inHost(S.set.sites) ? S.set.sites : 'out';
async function openIn(u, w) { tell({ op: 'launching' }); const r = await api('site', { url: u, with: w }); tell({ op: 'launched', exe: r.exe || [] }); }
const whereField = (i) => !i || viewUrl(i) ? field('여는 곳', `<select name="open"><option value="">기본값${!i || i.kind === 'web' || /\.html?$/i.test(i.path || '') ? ` (${WHERE().find((w) => w[0] === sitesAt())[1]})` : ' (기본 프로그램)'}</option>${WHERE().map(([k, n]) => `<option value="${k}"${i && i.open === k ? ' selected' : ''}>${n}</option>`).join('')}</select>`) : '';
async function go(id) { const i = findItem(id); if (!i) return; bounce(id); const u = viewUrl(i), own = u && (i.open || (i.kind === 'web' || /\.html?$/i.test(i.path) ? sitesAt() : 'out')), to = own && inHost(own) ? own : 'out'; if (to === 'chrome' || to === 'edge') return openIn(u, to); if (to === 'in') return lookAt(u, i.name); if (to === 'win') return tell({ op: 'web-win', url: u }); if (i.kind === 'web') return openSite(i.url); tell({ op: 'launching' }); const r = await api('launch', { id }); tell({ op: 'launched', exe: r.exe || [] }); toast(i.name + ' 실행'); }
async function bm(body) {
  const d = await api('bookmarks', body); S.bm = d.bookmarks;
  if (body.op === 'add_tab') S.tab = S.bm.tabs.findIndex((t) => t.id === d.tab);
  S.tab = Math.min(S.tab, S.bm.tabs.length - 1); bookmarks(); if (d.pending) icons(); if (d.errors.length) toast(d.errors[0]); return d;
}
let iconT, iconN = 0;
function icons() { clearTimeout(iconT); iconN = 0; const go = async () => { const d = await api('bookmarks').catch(() => null); if (d) { S.bm = d.bookmarks; if (!S.drag) bookmarks(); if (d.pending && iconN++ < 60) iconT = setTimeout(go, 1500); } }; iconT = setTimeout(go, 1200); }
document.addEventListener('load', (e) => { const m = e.target; if (m.tagName === 'IMG' && m.closest('.tile i,.qk i') && m.naturalWidth && m.naturalWidth < 40) m.parentNode.classList.add('small'); }, true);
document.addEventListener('error', (e) => { const m = e.target; if (m.tagName === 'IMG' && m.closest('.tile,.qk')) { const i = findItem(m.closest('[data-id]').dataset.id); if (i) m.parentNode.outerHTML = face({ ...i, icon: null }); } }, true);
function bmDrag() {
  const box = $('.bm'), SPOT = '.wrap,.qk,.qs,.tb[data-tab]'; let id; const clear = () => $$('.over', box).forEach((x) => x.classList.remove('over'));
  box.addEventListener('dragstart', (e) => { const w = e.target.closest('.wrap,.qk'); if (!w || !S.bmEdit) return; id = S.drag = w.dataset.id; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', id); });
  box.addEventListener('wheel', (e) => { const q = e.target.closest('.ql'); if (q && q.scrollWidth > q.clientWidth && e.deltaY) { e.preventDefault(); q.scrollLeft += e.deltaY; } }, { passive: false });
  box.addEventListener('dragover', (e) => { const t = e.target.closest(SPOT); if (!id || !t) return; e.preventDefault(); clear(); t.classList.add('over'); });
  box.addEventListener('drop', (e) => {
    const t = e.target.closest(SPOT); if (!id || !t) return; e.preventDefault(); const x = id; clear(); if (t.dataset.id === x) return;
    if (t.closest('.qs')) { const index = t.dataset.k ? +t.dataset.k : undefined; return run(() => isQuick(x) ? bm({ op: 'move', id: x, tab: 'quick', index }) : pin(x, index)); }
    run(() => bm(t.dataset.tab ? { op: 'move', id: x, tab: t.dataset.tab } : { op: 'move', id: x, tab: tab().id, index: +t.dataset.k }));
  });
  box.addEventListener('dragend', () => { id = S.drag = null; clear(); });
}

/* ── 대화상자 ── */
const dlg = $('#dlg'); let onSubmit = null, dirty = null;
function sheet(title, body, foot, submit, wide) {
  dlg.className = wide ? 'wide' : ''; onSubmit = submit; dirty = null;
  dlg.innerHTML = `<form novalidate style="display:contents"><div class="dh"><h2>${esc(title)}</h2><button type="button" data-act="close" aria-label="닫기">×</button></div><div class="db">${body}</div>${foot ? `<div class="df">${foot}</div>` : ''}</form>`;
  if (!dlg.open) { dlg.showModal(); const at = press && Date.now() - press[2] < 4000; dlg.style.transformOrigin = at ? `${press[0] - (innerWidth - dlg.offsetWidth) / 2}px ${press[1] - (innerHeight - dlg.offsetHeight) / 2}px` : ''; } const f = $('[autofocus]', dlg); if (f) f.focus();
}
const close = () => { if (dirty && dirty() && !confirm('저장하지 않은 내용이 있습니다. 닫을까요?')) return; dirty = null; dlg.close(); };
dlg.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
dlg.addEventListener('submit', (e) => { e.preventDefault(); if (onSubmit) run(() => onSubmit(e)); });
const val = (n) => { const x = $(`[name=${n}]`, dlg); return x ? (x.type === 'checkbox' ? x.checked : x.value.trim()) : ''; };
const field = (label, html) => `<label class="f"><span>${label}</span>${html}</label>`;
const SAVE = '<span class="sp"></span><button type="button" class="b" data-act="close">취소</button><button class="b dark">저장</button>';

async function pin(id, index, name) { await bm({ op: 'pin', id, index, name }); toast('빠른 실행에 넣었습니다. 즐겨찾기에도 그대로 있습니다'); }
function addItem(q) {
  const have = q ? S.bm.tabs.map((t) => [t.name, t.items.filter((i) => !S.bm.quick.some((x) => x.src === i.id))]).filter((t) => t[1].length) : [];
  sheet(q ? '빠른 실행에 추가' : `"${tab().name}"에 추가`, `${have.length ? field('즐겨찾기에서 고르기', `<select name="src"><option value="">고르지 않고 아래에 직접 적기</option>${have.map(([n, L]) => `<optgroup label="${esc(n)}">${L.map((i) => `<option value="${i.id}">${esc(i.name)}</option>`).join('')}</optgroup>`).join('')}</select>`) : ''}${field('이름', '<input name="name" autofocus placeholder="비워 두면 자동으로 정합니다">')}<div class="fs">${field('사이트 주소 또는 프로그램·파일 위치', '<input name="target" placeholder="https://… 또는 ' + (MAC ? '/Applications/…' : 'C:\\…') + '">')}<button type="button" class="b" data-act="pick">파일 찾기</button></div>${whereField()}<p>프로그램과 게임은 바로 실행됩니다. 문서는 기본 프로그램으로 열립니다. 아이콘은 자동으로 가져옵니다.</p>`, SAVE,
    async () => { if (val('src')) { await pin(val('src'), undefined, val('name')); return dlg.close(); } if (!val('target')) throw Error('사이트 주소나 프로그램·파일 위치를 적어 주세요'); await bm({ op: 'add', tab: q ? 'quick' : tab().id, name: val('name'), target: val('target'), open: val('open') }); dlg.close(); });
}
function editItem(i) {
  const q = isQuick(i.id);
  sheet(q ? '빠른 실행 고치기' : '항목 고치기', `${field('이름', `<input name="name" value="${esc(i.name)}" autofocus>`)}${i.kind === 'web' ? field('사이트 주소', `<input name="target" value="${esc(i.url)}">`) : `<p>${esc(i.path || '바로가기로 실행되는 프로그램')}</p>`}
<div class="fs">${q ? '' : field('색인', `<select name="tab">${S.bm.tabs.map((t) => `<option value="${t.id}"${t.items.some((x) => x.id === i.id) ? ' selected' : ''}>${esc(t.name)}</option>`).join('')}</select>`)}${field('아이콘 그림 바꾸기', '<input name="file" type="file" accept=".png,.jpg,.jpeg,.ico,.webp,.gif,.svg">')}</div>${whereField(i)}`,
  '<button type="button" class="b" data-act="reicon">아이콘 다시 가져오기</button>' + (q || S.bm.quick.some((x) => x.src === i.id) ? '' : '<button type="button" class="b" data-act="qk-pin">빠른 실행에도 넣기</button>') + SAVE, async () => {
    const f = $('[name=file]', dlg).files[0], from = q ? '' : S.bm.tabs.find((t) => t.items.some((x) => x.id === i.id)).id;
    if (f) { if (f.size > 3e6) throw Error('3MB보다 작은 그림을 골라 주세요'); const data = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f); }); await bm({ op: 'icon', id: i.id, data }); }
    await bm({ op: 'rename', id: i.id, name: val('name'), target: val('target'), ...($('[name=open]', dlg) ? { open: val('open') } : {}) }); if (!q && val('tab') !== from) await bm({ op: 'move', id: i.id, tab: val('tab') }); dlg.close();
  }); dlg.dataset.id = i.id;
}
const askName = (title, v, ok) => sheet(title, field('이름', `<input name="name" value="${esc(v)}" maxlength="60" autofocus>`), SAVE, async () => { await ok(val('name')); dlg.close(); });
async function importer(where) {
  const chrome = where === 'html'; S.found = [];
  const tabs = [...(MAC ? [['start', '응용 프로그램']] : [['desktop', '바탕화면'], ['start', '시작 메뉴']]), ['html', '크롬 즐겨찾기']].map(([k, n]) => `<button type="button" class="${k === where ? 'on' : ''}" data-act="bm-from" data-w="${k}">${n}</button>`).join('');
  sheet('가져오기', `<div class="fs">${field('넣을 색인', `<select name="tab">${S.bm.tabs.map((t, i) => `<option value="${t.id}"${i === S.tab ? ' selected' : ''}>${esc(t.name)}</option>`).join('')}<option value="quick">빠른 실행(제목 옆)</option></select>`)}</div><div class="chips">${tabs}</div>${chrome ? '<p>크롬 주소창에 chrome://bookmarks를 입력하고, 오른쪽 위 점 세 개 메뉴에서 <b>북마크 내보내기</b>로 저장한 파일을 고르세요.</p><input name="html" type="file" accept=".html,.htm">' : ''}<input name="filter" placeholder="목록에서 찾기" aria-label="목록에서 찾기"><div class="pick" id="pick"><p>${chrome ? '파일을 고르면 목록이 나옵니다.' : '찾는 중입니다…'}</p></div>`,
    `<label class="ck"><input type="checkbox" name="all">보이는 것 모두</label><span class="sp"></span><button type="button" class="b" data-act="close">닫기</button><button class="b dark" id="pickn">0개 넣기</button>`, async () => {
      const on = $$('#pick input:checked').map((x) => S.found[x.value]); if (!on.length) throw Error('넣을 항목을 골라 주세요');
      const t = val('tab'), d = await bm(chrome ? { op: 'add_many', tab: t, items: on.map((x) => ({ name: x.name, target: x.url })) } : { op: 'import', tab: t, ids: on.map((x) => x.id) });
      if (t !== 'quick') S.tab = S.bm.tabs.findIndex((x) => x.id === t); bookmarks(); dlg.close(); toast(d.added + '개를 넣었습니다' + (d.errors.length ? `. ${d.errors.length}개는 넣지 못했습니다` : ''));
    }, true);
  if (!chrome) { const f = await api('scan?where=' + where); if (dlg.open && $('#pick')) { S.found = f; picks(MAC ? '응용 프로그램을 찾지 못했습니다.' : where === 'start' ? '시작 메뉴에서 바로가기를 찾지 못했습니다.' : '바탕화면에 바로가기가 없습니다.'); } }
}
const picks = (none) => { $('#pick').innerHTML = S.found.map((x, i) => `<label class="ck" data-n="${esc(x.name.toLowerCase())}"><input type="checkbox" value="${i}"><span class="el" title="${esc(x.url || x.name)}">${esc(x.name)}</span><small>${x.url || x.kind === 'web' ? '사이트' : '프로그램'}</small></label>`).join('') || `<p>${none}</p>`; };
dlg.addEventListener('input', (e) => {
  const n = e.target.name, vis = () => $$('#pick .ck').filter((x) => !x.hidden);
  if (n === 'dim' || n === 'glass') document.documentElement.style.setProperty('--' + n, e.target.value + '%');
  if (n === 'filter') { const q = e.target.value.trim().toLowerCase(); $$('#pick .ck').forEach((x) => { x.hidden = !x.dataset.n.includes(q); }); }
  if (n === 'all') vis().forEach((x) => { $('input', x).checked = e.target.checked; });
  if ($('#pickn')) $('#pickn').textContent = $$('#pick input:checked').length + '개 넣기';
  if (n === 'text' && $('#checks')) checks();
  if (n === 'paste') parsePaste(e.target.value);
});
const readKinds = () => $$('.krow', dlg).map((x) => ({ id: x.dataset.id, name: $('[name=kname]', x).value, color: $('[name=kcolor]', x).value, words: $('[name=kwords]', x).value.split(/[,\s]+/) }));
dlg.addEventListener('change', (e) => {
  const nm = e.target.name;
  if (nm === 'allday') { for (const n of ['start', 'end']) $(`[name=${n}]`, dlg).disabled = e.target.checked; return; }
  if (nm === 'date') { const u = $('[name=until]', dlg); if (u && u.value < e.target.value) u.value = e.target.value; return; }
  if (/^k(name|color|words)$/.test(nm)) { run(async () => { S.set = await api('settings', { kinds: readKinds() }); calendar(); }); return; }
  if (nm === 'autostart') { const b = e.target; run(async () => { try { b.checked = (await api('autostart', { on: b.checked })).on; toast(b.checked ? '이제 ' + PC + (MAC ? '을' : '를') + ' 켜면 이 프로그램이 자동으로 열립니다' : '자동 실행을 껐습니다'); } catch (x) { b.checked = !b.checked; throw x; } }); return; }
  if (nm === 'src') { for (const x of $$('[name=target],[data-act=pick]', dlg)) x.disabled = !!e.target.value; return; }
  if (nm === 'webevery') { run(async () => { S.set = await api('pages', { op: 'every', every: +e.target.value }); webAt = Date.now(); }); return; }
  if (nm === 'mirror') { run(async () => { const r = await api('backup', { root: e.target.value }); if (r.error) throw Error(r.error); toast(r.root ? r.folder + '에도 백업했습니다' : '다른 드라이브 백업을 껐습니다'); settings('etc'); }); return; }
  if (nm === 'every') { run(async () => { await saveThreads({ ...pn(), every: +e.target.value }); pane(); }); return; }
  if (nm === 'bgfile') { const L = [...e.target.files]; run(async () => { for (const [i, f] of L.entries()) { toast(`사진을 넣는 중입니다 (${i + 1}/${L.length})`); await bg({ op: 'add', data: await shrink(f) }); } }); return; }
  if (nm === 'dim' || nm === 'glass') { run(async () => { S.set = await api('background', { op: 'look', [nm]: +e.target.value }); }); return; }
  if (nm === 'daily') { run(() => bg({ op: 'look', daily: e.target.checked })); return; }
  if (e.target.name === 'html' && e.target.files[0]) run(async () => { const d = new DOMParser().parseFromString(await e.target.files[0].text(), 'text/html'), seen = new Set(); S.found = $$('a[href^="http"]', d).map((a) => ({ name: a.textContent.trim() || a.href, url: a.getAttribute('href') })).filter((x) => !seen.has(x.url) && seen.add(x.url)); picks('이 파일에서 즐겨찾기를 찾지 못했습니다.'); });
  const c = e.target.dataset.cal; if (c) run(async () => { S.set = await api('calendars', { op: 'edit', id: c, [e.target.name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }); calendar(); });
});

/* ── 일정 ── */
function range() {
  const a = new Date(+S.month.slice(0, 4), +S.month.slice(5) - 1, 1), from = plus(a, -a.getDay());
  return S.week ? [plus(day(S.day), -day(S.day).getDay()), 7] : [from, Math.ceil((a.getDay() + new Date(a.getFullYear(), a.getMonth() + 1, 0).getDate()) / 7) * 7];
}
async function calendar(force) {
  const [a, n] = range(), now = day(today()), lo = a < now ? a : now, hi = new Date(Math.max(plus(a, n), plus(now, 61))); drawCal();
  const key = S.calKey = Math.random();
  try { const d = await api(`calendar?from=${iso(lo)}&to=${iso(hi)}${force ? '&force=1' : ''}`); if (key !== S.calKey) return; S.ev = d.events; if (iso(lo) <= today() && today() <= iso(hi)) S.days = d.events.filter((e) => e.end.slice(0, 10) >= today() && e.start.slice(0, 10) <= iso(plus(day(today()), 7))).sort((x, y) => x.start < y.start ? -1 : 1); if (iso(lo) <= today() && today() <= iso(hi)) S.near = d.events.filter((e) => !e.allday && e.start.slice(0, 10) >= today() && e.start.slice(0, 10) <= iso(plus(day(today()), 2))); S.mine = d.mine || []; S.calStatus = d.status; } catch (e) { say(e); }
  drawCal();
}
const live = () => S.notes.filter((n) => !n.trash);
const on = (e, d) => { const a = e.start.slice(0, 10), b = iso(new Date(new Date(e.end) - 1)); return d >= a && d <= (b < a ? a : b); };
const dueNotes = (d) => live().filter((n) => n.due === d && !n.done), late = () => live().filter((n) => n.due && !n.done && n.due < today());
const title = (n) => n.text.split('\n')[0].replace(/^(#+|- \[[ x]\])\s*/, '');
const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
const tint = (e) => (S.set.kinds.find((k) => k.id === e.kind) || S.set.calendars.find((c) => c.id === e.cal) || {}).color || '#77777f';
const evRow = (e, full) => { const t = e.allday ? '종일' : e.start.slice(11), k = S.set.kinds.find((x) => x.id === e.kind), sub = [full ? t : '', k ? k.name : '', e.place.split('\n')[0]].filter(Boolean).map(esc).join(' · '); return `<button class="ev" data-act="ev" data-u="${esc(e.uid)}" data-s="${e.start}"><time>${full ? md(e.start) : t}${!full && !e.allday && e.end !== e.start ? `<small>${e.end.slice(11)}</small>` : ''}</time><i style="background:${esc(tint(e))}"></i><div><b>${esc(e.title)}</b>${sub ? `<small>${sub}</small>` : ''}</div></button>`; };
const kindPick = (v, auto) => `<div class="kinds" role="radiogroup" aria-label="종류">${[...(auto ? [{ id: '', name: '자동', color: '' }] : []), ...S.set.kinds, { id: '-', name: '없음', color: '' }].map((k) => `<label><input type="radio" name="kind" value="${esc(k.id)}"${k.id === v ? ' checked' : ''}><i style="background:${esc(k.color) || 'none'}"></i>${esc(k.name)}</label>`).join('')}</div>`;
function eventDialog(e) {
  const mine = e && S.mine.find((x) => 'my-' + x.id === e.uid);
  if (e && !mine) return sheet('일정', `<h3 class="evt">${esc(e.title)}</h3><p>${md(e.start)}${e.allday ? ' 종일' : ` ${e.start.slice(11)} ~ ${e.end.slice(11)}`}${e.place ? '<br>' + esc(e.place) : ''}</p><h3>종류(색)</h3>${kindPick(e.kind || '', true)}<p>구글 캘린더에서 가져온 일정이라 제목과 시간은 구글에서 고칩니다. 종류는 이 프로그램에만 저장됩니다.</p>`, SAVE, async () => { await api('events', { op: 'kind', uid: e.uid, kind: ($('[name=kind]:checked', dlg) || {}).value || '' }); await calendar(); dlg.close(); });
  const h = Math.min(22, new Date().getHours() + 1), x = mine || { title: '', date: S.day, until: S.day, start: '', end: '', place: '', repeat: '' };
  sheet(mine ? '일정 고치기' : '일정 추가', `${field('제목', `<input name="title" value="${esc(x.title)}" maxlength="200" autofocus>`)}<div class="fs">${field('날짜', `<input name="date" type="date" value="${x.date}">`)}${field('끝나는 날', `<input name="until" type="date" value="${x.until || x.date}">`)}</div>
<div class="fs"><label class="ck"><input type="checkbox" name="allday"${x.start ? '' : ' checked'}>종일</label>${field('시작', `<input name="start" type="time" value="${x.start || pad(h) + ':00'}"${x.start ? '' : ' disabled'}>`)}${field('끝', `<input name="end" type="time" value="${x.end || pad(h + 1) + ':00'}"${x.start ? '' : ' disabled'}>`)}${field('반복', `<select name="repeat">${[['', '안 함'], ['WEEKLY', '매주'], ['MONTHLY', '매월'], ['YEARLY', '매년']].map(([k, n]) => `<option value="${k}"${k === x.repeat ? ' selected' : ''}>${n}</option>`).join('')}</select>`)}</div><div class="f"><span>종류(색). 자동은 제목에 든 낱말로 정합니다</span>${kindPick(mine ? e.kind || '' : '', true)}</div>${field('장소·메모', `<input name="place" value="${esc(x.place)}" maxlength="200">`)}`,
  (mine ? '<button type="button" class="b red" data-act="ev-drop">삭제</button>' : '') + SAVE, async () => {
    const all = val('allday'), b = { op: mine ? 'edit' : 'add', id: x.id, title: val('title'), date: val('date'), until: val('until'), start: all ? '' : val('start'), end: all ? '' : val('end'), repeat: val('repeat'), place: val('place'), kind: ($('[name=kind]:checked', dlg) || {}).value || '' };
    await api('events', b); S.day = b.date; S.month = b.date.slice(0, 7); S.list = 'day'; await calendar(); dlg.close();
  }); dlg.dataset.id = x.id || '';
}
const noteRow = (n, full) => `<button class="ev note" data-act="note" data-id="${n.id}"><time>${full ? md(n.due) : n.time || '마감'}</time><i></i><div><b>${esc(title(n))}</b><small>메모 마감${full && n.time ? ' ' + n.time : ''}</small></div></button>`;
function drawCal() {
  soonInfo();
  const [a, n] = range(), m = +S.month.slice(5), t = today(); $('#cal-view').textContent = S.week ? '월간' : '주간';
  $('#cal-title').textContent = `${S.month.slice(0, 4)}년 ${m}월`;
  $('#cal-grid').innerHTML = [...DOW].map((d) => `<span class="w">${d}</span>`).join('') + Array.from({ length: n }, (_, k) => {
    const d = plus(a, k), s = iso(d), dots = [...new Set(S.ev.filter((e) => on(e, s)).map(tint))].slice(0, 3); if (dueNotes(s).length) dots.push('var(--mut)');
    return `<button data-act="day" data-d="${s}" aria-pressed="${s === S.day}" aria-label="${d.getMonth() + 1}월 ${d.getDate()}일${dots.length ? ', 일정 있음' : ''}" class="${d.getDay() ? '' : 'sun '}${d.getMonth() + 1 !== m && !S.week ? 'out ' : ''}${s === t ? 'now ' : ''}${s === S.day ? 'on' : ''}">${d.getDate()}<span class="dots">${dots.map((c) => `<i style="background:${esc(c)}"></i>`).join('')}</span></button>`;
  }).join('');
  const soon = S.ev.filter((e) => e.start.slice(0, 10) > t && e.start.slice(0, 10) <= iso(plus(day(t), 30))), L = late(), B = S.ev.filter((e) => e.birthday && e.start.slice(0, 10) >= t), d = day(S.day);
  const soonNotes = live().filter((x) => x.due > t && !x.done && x.due <= iso(plus(day(t), 30)));
  const V = { day: [`${DOW[d.getDay()]}요일`, S.ev.filter((e) => on(e, S.day)).map((e) => evRow(e)).concat(dueNotes(S.day).map((x) => noteRow(x)))], soon: ['30일 안의 일정', [...soon.map((e) => [e.start, evRow(e, 1)]), ...soonNotes.map((x) => [x.due, noteRow(x, 1)])].sort((x, y) => x[0] < y[0] ? -1 : 1).map((x) => x[1])], late: ['밀린 일', L.map((x) => noteRow(x, 1))], birth: ['다가오는 생일', B.map((e) => evRow(e, 1))] }[S.list];
  $('#ag-num').textContent = S.list === 'day' ? d.getDate() : V[1].length; $('#ag-title').textContent = V[0]; $('#ag-sub').textContent = S.list === 'day' ? `${d.getFullYear()}년 ${d.getMonth() + 1}월 · ${V[1].length ? V[1].length + '건' : '일정 없음'}` : '날짜를 누르면 그날로 돌아갑니다';
  const bad = S.calStatus.filter((x) => x.error).map((x) => `<p class="mini err">${esc((S.set.calendars.find((c) => c.id === x.id) || {}).name || '캘린더')}: ${esc(x.error)}</p>`).join('');
  $('#ag').innerHTML = bad + (V[1].join('') || (S.set.calendars.length || S.mine.length || S.list === 'late' ? '<p class="empty">일정이 없습니다.</p>' : '<p class="empty">연결된 캘린더가 없습니다.</p><button class="b s" data-act="settings" data-to="cals">구글 캘린더 연결</button>'));
  $('#agf').innerHTML = [['soon', '다가오는 ' + (soon.length + soonNotes.length)], ['late', '밀린 일 ' + L.length], ['birth', '생일 ' + B.length]].map(([k, x]) => `<button data-act="cal-list" data-k="${k}" class="${S.list === k ? 'on' : ''}" aria-pressed="${S.list === k}">${x}</button>`).join('');
}

/* ── 저장공간 ── */
function fitDrives() {
  const b = $('#sto'); const most = Math.max(1, Math.floor(b.clientWidth / parseFloat(getComputedStyle(document.documentElement).fontSize) / 8)); for (const [t, c] of [[false, 1], [true, 1], ...[2, 3, 4].filter((c) => c <= most).flatMap((c) => [[false, c], [true, c]]), ...[2, 3, 4].filter((c) => c > most).map((c) => [true, c])]) { b.classList.toggle('tight', t); b.style.setProperty('--c', c); if (b.scrollHeight <= b.clientHeight + 1) return; }
}
const gb = (b) => b >= 1e12 ? (b / 2 ** 40).toFixed(1) + 'TB' : b < 2 ** 30 ? Math.round(b / 2 ** 20) + 'MB' : b < 1e11 ? (b / 2 ** 30).toFixed(1) + 'GB' : Math.round(b / 2 ** 30) + 'GB';
const meter = (n, t, p, tip) => `<div title="${esc(tip || '')}"><div class="r"><b>${esc(n)}</b><small class="el">${t}</small></div><div class="bar2" role="img" aria-label="${esc(n)} ${p}% 사용"><i style="width:${p}%;background:${p >= 80 ? '#c46a2b' : '#4f729f'}"></i></div></div>`;
function drawPC() {
  const y = S.sys || {}; $('#res-sub').textContent = y.mine ? `${me()} ${gb(y.mine.mem)}` : ''; $('#res-sub').title = y.mine ? `이 프로그램이 쓰는 몫: 메모리 ${gb(y.mine.mem)}${y.mine.cpu == null ? '' : `, CPU ${y.mine.cpu}%`}` : ''; drawRes(y);
  $('#sto').innerHTML = (S.drives || []).map((d) => { const p = Math.round(d.used / d.total * 100); return meter(d.name, `${gb(d.free)} 남음 · ${p}%`, p); }).join(''); fitDrives();
}
const HIST = { cpu: [], gpu: [], mem: [] };
function gauge(k, n, color, p, sub, tip) {
  const H = HIST[k], W = 40, X = (i) => (W - H.length + i) * 100 / (W - 1), line = H.map((v, i) => `${X(i).toFixed(1)},${(30 - v * .28).toFixed(1)}`).join(' ');
  return `<div class="gg" title="${esc(tip || '')}" style="--c1:${color}"><svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">${H.length > 1 ? `<polygon points="${X(0).toFixed(1)},30 ${line} 100,30"/><polyline points="${line}"/>` : ''}</svg><div class="gt"><b>${n}</b>${sub}</div><strong>${p == null ? '–' : Math.round(p)}<small>%</small></strong></div>`;
}
const heat = (t) => t == null ? '' : `<span class="tp${t >= 85 ? ' hot' : t >= 70 ? ' warm' : ''}">${Math.round(t)}°C</span>`;
function drawRes(y) {
  const g = y.gpu, m = y.mem; if (!m) { $('#res').innerHTML = '<p class="empty">읽는 중입니다…</p>'; return; }
  $('#res').innerHTML = gauge('cpu', 'CPU', '#2b62c9', y.cpu, y.cpu_temp == null ? MAC ? '' : '<button class="tp ask" data-act="cpu-temp" title="CPU 온도 연결" aria-label="CPU 온도 연결">온도+</button>' : heat(y.cpu_temp))
    + gauge('gpu', 'GPU', '#2f8a5f', g && g.load, g ? heat(g.temp) || '<span class="tp">온도 없음</span>' : '<span class="tp">없음</span>', g ? g.name + (g.mem ? ` · 그래픽 메모리 ${gb(g.mem.used)} / ${gb(g.mem.total)}` : '') : '그래픽카드 정보를 읽지 못했습니다')
    + gauge('mem', '메모리', '#7a58b8', m.used / m.total * 100, `<span class="tp">${Math.round(m.used / 2 ** 30)}GB</span>`, `전체 ${gb(m.total)}`);
}
function keep(y) { if (!y.mem) return; for (const [k, v] of [['cpu', y.cpu], ['gpu', y.gpu && y.gpu.load], ['mem', y.mem.used / y.mem.total * 100]]) if (v != null) { HIST[k].push(v); if (HIST[k].length > 40) HIST[k].shift(); } }
async function storage() { try { S.drives = await api('storage'); drawPC(); } catch (e) { /* 다음 주기에 다시 읽는다 */ } }
async function sys() { if (document.hidden || !shown('res')) return; try { S.sys = await api('system'); keep(S.sys); drawPC(); } catch (e) { /* 위와 같음 */ } }

/* ── AI 사용량·구독 ── */
const AIS = [['claude', 'Claude', '#b5532a', 'https://claude.ai/settings/usage'], ['chatgpt', 'ChatGPT', '#1f7a5c', 'https://chatgpt.com/settings/usage?tab=overview'], ['gemini', 'Gemini', '#2b62c9', 'https://gemini.google.com/usage']];
/* 초기화까지 남은 시간: 3d 15h, 1h 30m, 12m */
const until = (w) => { if (w.renewed) return ''; if (!w.reset) return w.text || ''; const m = Math.max(1, Math.round((w.reset - Date.now() / 1000) / 60)), d = Math.floor(m / 1440), h = Math.floor(m / 60) % 24; return d ? `${d}d ${h}h` : h ? `${h}h ${m % 60}m` : m + 'm'; };
function nextPay(s) {
  const t = day(today()), at = (y, m) => new Date(y, m, Math.min(s.day, new Date(y, m + 1, 0).getDate()));
  let d = s.cycle === 'year' ? at(t.getFullYear(), s.month - 1) : at(t.getFullYear(), t.getMonth()); if (d < t) d = s.cycle === 'year' ? at(t.getFullYear() + 1, s.month - 1) : at(t.getFullYear(), t.getMonth() + 1); return iso(d);
}
let claudeInfo = {};
const won = (n) => Math.round(n).toLocaleString('ko-KR') + '원';
async function loadUsage() { try { S.usage = await api('usage'); } catch (e) { return; } drawAI(); remindAI(); }
function drawAI() {
  soonInfo();
  $('#ai-tabs').innerHTML = ['AI 남은 양', '구독·결제'].map((n, i) => `<button class="tb${i === S.aiTab ? ' on' : ''}" data-act="ai-tab" data-i="${i}" aria-pressed="${i === S.aiTab}">${n}</button>`).join('');
  const rank = { 주간: 0, '5시간': 1 }, use = () => `<div class="ais">${AIS.map(([k, n, c]) => {
    const u = S.usage[k], W = u ? [...u.windows].sort((a, b) => (rank[a.label] ?? 2) - (rank[b.label] ?? 2)) : [], old = u && Date.now() / 1000 - u.at > (k === 'gemini' ? 1200 : 600);
    return `<button data-act="ai" data-k="${k}" title="${u ? `남은 양과 초기화까지 남은 시간\n${esc(u.source)} · ${ago(u.at)}` : '아직 값이 없습니다. 누르면 이유와 입력 방법이 나옵니다'}"><span class="an"><b>${n}</b>${old ? `<small>${ago(u.at)} 값</small>` : ''}</span><span class="aw">${W.map((w) => { const p = Math.round(100 - w.pct); return `<span class="ar ${p < 20 ? 'low' : p < 50 ? 'mid' : ''}"><em>${esc(w.label)}</em><i><u style="width:${p}%;background:${c}"></u></i><strong>${p}%</strong><small class="el">${esc(until(w))}</small></span>`; }).join('') || `<small>${k === 'gemini' && claudeInfo.agy ? '읽는 중' : '눌러서 계정으로 넣기'}</small>`}</span></button>`; }).join('')}</div>`;
  const L = S.subs.map((s) => ({ ...s, next: nextPay(s) })).sort((a, b) => b.on - a.on || (a.next < b.next ? -1 : 1)), m = L.filter((s) => s.on).reduce((a, s) => a + (s.cycle === 'year' ? s.price / 12 : s.price), 0);
  const split = open2('#ai-page', 34, 25), sum = L.length ? `월 ${won(m)} · 연 ${won(m * 12)}` : ''; $('#ai-sub').textContent = split || S.aiTab ? sum : '';
  const pay = `<div>${L.map((s) => { const d = diff(s.next); return `<button class="line" data-act="sub" data-id="${s.id}"><span class="el">${esc(s.name)}${s.account ? ` <small>${esc(s.account)}</small>` : ''}</span><small>${s.cycle === 'year' ? '연 ' : ''}${won(s.price)}</small>${s.on ? `<span class="dd${d <= 3 ? ' hot' : ''}" title="${s.next}">${d ? 'D-' + d : '오늘'}</span>` : '<span class="dd">해지</span>'}</button>`; }).join('') || '<p class="empty">등록된 구독이 없습니다.</p>'}</div><button class="b s" style="flex:none" data-act="sub-add">구독 추가</button>`;
  $('#ai-page').innerHTML = split ? both([['AI 남은 양', use()], ['구독·결제', pay]]) : S.aiTab ? pay : use();
}
async function aiDialog(k) {
  const [, n, , url] = AIS.find((a) => a[0] === k), cli = { claude: 'Claude Code', chatgpt: 'Codex', gemini: 'agy' }[k], u = S.usage[k], works = u && u.source !== '직접 입력';
  claudeInfo = await api('claude').catch(() => ({}));
  const seen = (t) => t ? ago(t) + '에 받음' : '아직 없음', has = k === 'chatgpt' ? claudeInfo.codex : claudeInfo.agy;
  const auto = `<h3>자동으로 읽기 <small>${cli}를 쓰고 있을 때</small></h3>` + (k === 'claude' ? `<div class="diag"><div><b>터미널 Claude Code</b><span>${claudeInfo.linked ? '연결됨' : '연결 안 됨'} · 값 ${seen(claudeInfo.terminal)}</span></div><div><b>handoff-band</b><span>${claudeInfo.band ? seen(claudeInfo.band) : claudeInfo.band_file ? '파일은 있지만 읽을 값이 없음' : '넘겨준 값이 없음'}</span></div></div>` + (claudeInfo.linked ? '<p>터미널에서 답변을 받을 때만 값이 바뀝니다. 데스크톱 앱에서는 handoff-band가 답을 받을 때마다 값을 넘겨줍니다.</p>' : claudeInfo.installed ? '<div class="fs"><p class="f">터미널의 Claude Code와 연결하면 쓸 때마다 자동으로 바뀝니다. 상태줄 설정에 기록 기능을 덧붙이며, 쓰던 상태줄은 그대로 나옵니다.</p><button type="button" class="b dark" data-act="claude-link" data-on="1">Claude Code 연결</button></div>' : '<p>이 ' + PC + '에 Claude Code가 없습니다. 없어도 위의 방법으로 넣을 수 있습니다.</p>')
    : `<div class="diag"><div><b>${cli}</b><span>${has ? '설치됨' : '설치 안 됨'} · 값 ${seen(works && u.at)}</span></div></div><p>${!has ? '설치하지 않아도 계정으로 넣는 방법을 쓸 수 있습니다.' : k === 'chatgpt' ? '4분마다 지금 한도를 읽습니다. 읽지 못하면 이 ' + PC + '의 Codex 기록에 남은 값을 씁니다.' : '10분마다 읽습니다.'}</p>`);
  const mine = `<h3>계정으로 넣기 <small>설치할 것 없음</small></h3><ol class="how"><li><span><b>사용량 페이지</b>를 엽니다. 로그인되어 있지 않으면 쓰시는 ${n} 계정으로 로그인합니다.</span><button type="button" class="b dark" data-act="site" data-u="${url}">사용량 페이지 열기</button></li><li><span>그 페이지에서 <kbd>${KEY}</kbd>+<kbd>A</kbd>, <kbd>${KEY}</kbd>+<kbd>C</kbd>로 모두 복사합니다.</span></li><li><span>아래 칸에 <kbd>${KEY}</kbd>+<kbd>V</kbd>로 붙여넣습니다. 숫자는 저절로 채워집니다. 확인하고 저장하세요.</span></li></ol><textarea name="paste" style="min-height:5rem" autofocus placeholder="여기에 붙여넣기" aria-label="사용량 화면 붙여넣기"></textarea><p id="pmsg">비밀번호는 묻지 않고, 붙여넣은 글은 저장하지 않습니다. 값은 다시 넣을 때 바뀝니다.</p>
<div class="fs">${field('5시간 사용 %', '<input name="sp" type="number" min="0" max="100" step="any">')}${field('초기화', '<input name="sr" placeholder="오후 4:35, 3시간 후">')}</div><div class="fs">${field('주간 사용 %', '<input name="wp" type="number" min="0" max="100" step="any">')}${field('초기화', '<input name="wr" placeholder="1월 6일 오후 8:35">')}</div>`;
  sheet(n + ' 사용량', works ? auto + mine : mine + auto, SAVE,
    async () => { S.usage = await api('usage', { ai: k, short: { pct: val('sp'), reset: val('sr') }, week: { pct: val('wp'), reset: val('wr') } }); drawAI(); dlg.close(); });
}
let pasteT;
function parsePaste(text) { clearTimeout(pasteT); pasteT = setTimeout(() => run(async () => { if (!text.trim()) return; const d = await api('usage/parse', { text }); if (!$('#pmsg')) return; for (const [k, a, b] of [['short', 'sp', 'sr'], ['week', 'wp', 'wr']]) { $(`[name=${a}]`, dlg).value = d[k] ? d[k].pct : ''; $(`[name=${b}]`, dlg).value = d[k] ? d[k].reset : ''; } $('#pmsg').textContent = d.short || d.week ? '찾은 값을 채웠습니다. 맞는지 확인하고 저장하세요.' : '사용량을 찾지 못했습니다. 아래에 직접 적어 주세요.'; }), 250); }
function subDialog(s) {
  s = s || { name: '', price: '', cycle: 'month', day: new Date().getDate(), month: new Date().getMonth() + 1, account: '', on: true };
  sheet(s.id ? '구독 고치기' : '구독 추가', `<div class="fs">${field('이름', `<input name="name" value="${esc(s.name)}" autofocus>`)}${field('금액(원)', `<input name="price" type="number" min="0" step="any" value="${s.price}">`)}</div><div class="fs">${field('주기', `<select name="cycle"><option value="month">매월</option><option value="year"${s.cycle === 'year' ? ' selected' : ''}>매년</option></select>`)}${field('결제 월(매년일 때)', `<input name="month" type="number" min="1" max="12" value="${s.month}">`)}${field('결제일', `<input name="day" type="number" min="1" max="31" value="${s.day}">`)}</div>${field('결제 계정·메모', `<input name="account" value="${esc(s.account)}">`)}<label class="ck"><input type="checkbox" name="on"${s.on ? ' checked' : ''}>지금 이용 중</label>`,
    (s.id ? '<button type="button" class="b red" data-act="sub-drop">삭제</button>' : '') + SAVE, async () => { S.subs = (await api('subs', { op: s.id ? 'edit' : 'add', id: s.id, name: val('name'), price: val('price'), cycle: val('cycle'), month: val('month'), day: val('day'), account: val('account'), on: val('on') })).subs; drawAI(); dlg.close(); }); dlg.dataset.id = s.id || '';
}

/* ── 메모 ── */
function quick(raw) {
  const o = { tags: [], pin: false, due: '', time: '' }, t = day(today());
  let s = raw.replace(/(^|\s)#([^\s#]+)/g, (_, a, b) => { o.tags.push(b); return a; });
  s = s.replace(/(^|\s)@(오늘|내일|모레|[일월화수목금토]요일|(\d{1,2})[\/월.]\s?(\d{1,2})일?)(?:\s+([01]?\d|2[0-3]):([0-5]\d))?(?=\s|$)/, (all, a, w, m, d, h, mi) => {
    let x; if (m) { x = new Date(t.getFullYear(), m - 1, +d); if (x.getMonth() !== m - 1) return all; if (x < t) x = new Date(t.getFullYear() + 1, m - 1, +d); } else if (w.endsWith('요일')) x = plus(t, (DOW.indexOf(w[0]) - t.getDay() + 7) % 7); else x = plus(t, ['오늘', '내일', '모레'].indexOf(w));
    o.due = iso(x); if (h) o.time = pad(h) + ':' + mi; return a;
  });
  s = s.replace(/(^|\s)!(?:고정)?(?=\s|$)/, (_, a) => { o.pin = true; return a; });
  o.text = s.replace(/\s+/g, ' ').trim(); return o;
}
function memos() {
  const A = live(), trash = S.notes.filter((n) => n.trash), tags = [...new Set(A.flatMap((n) => n.tags))]; if (S.tag !== '전체' && S.tag !== '휴지통' && !tags.includes(S.tag)) S.tag = '전체'; if (S.tag === '휴지통' && !trash.length) S.tag = '전체';
  soonInfo(); $('#memo-sub').textContent = `완료 ${A.filter((n) => n.done).length} / 전체 ${A.length}`;
  $('#memo-tags').innerHTML = ['전체', ...tags].map((t) => `<button data-act="tag" data-t="${esc(t)}" class="${t === S.tag ? 'on' : ''}" aria-pressed="${t === S.tag}">${esc(t)}</button>`).join('') + (trash.length ? `<button data-act="tag" data-t="휴지통" class="${S.tag === '휴지통' ? 'on' : ''}">휴지통 ${trash.length}</button>` : '');
  const bin = S.tag === '휴지통', L = (bin ? trash : A.filter((n) => S.tag === '전체' || n.tags.includes(S.tag))).slice().sort((a, b) => a.done - b.done || b.pin - a.pin || (a.due || '9') .localeCompare(b.due || '9') || b.made - a.made);
  if (!L.some((n) => n.id === S.note)) { if (S.note) { const was = S.notes.find((n) => n.id === S.note); if (!was || !!was.trash !== bin) S.note = null; } if (!S.note && !S.draft && L.length) S.note = L[0].id; }
  $('#memos').innerHTML = L.map((n) => { const m = new Date(n.made * 1000), when = (m.getFullYear() === new Date().getFullYear() ? '' : String(m.getFullYear()).slice(2) + '.') + (m.getMonth() + 1) + '.' + m.getDate(); return `<button class="nt${n.id === S.note ? ' on' : ''}${n.done ? ' done' : ''}" data-act="note-pick" data-id="${n.id}" aria-current="${n.id === S.note}" title="${esc(title(n))}"><span class="el t">${esc(title(n))}</span><small>${when}</small></button>`; }).join('') || '<p class="empty">메모가 없습니다.</p>';
  if (bin) $('#memos').insertAdjacentHTML('beforeend', '<button class="b s red" style="flex:none;margin-top:.4rem" data-act="note-empty">휴지통 비우기</button>');
  viewNote();
}
/* 오른쪽 칸: 고른 메모를 바로 고치면 저절로 저장된다 */
let saveT, pend = null;
const V = (n) => $(`#mview [name=${n}]`);
function viewNote(force) {
  const box = $('#mview'), n = S.notes.find((x) => x.id === S.note), key = S.draft ? 'new' : n ? n.id + (n.trash ? 't' : '') : '';
  if (!force && box.dataset.key === key && key) { if (n && !pend) { if (!box.contains(document.activeElement)) fillNote(n); } return; }
  box.dataset.key = key;
  if (!key) { box.innerHTML = '<div class="mnone">왼쪽에서 메모를 고르거나<br>새 메모를 적어 보세요.</div>'; return; }
  if (n && n.trash && !S.draft) { box.innerHTML = `<div class="tt" style="font-weight:700">${esc(title(n))}</div><textarea readonly aria-label="메모 내용">${esc(n.text.split('\n').slice(1).join('\n'))}</textarea><div class="ms"><button class="b s" data-act="note-back" data-id="${n.id}">되살리기</button><button class="b s red" data-act="note-erase" data-id="${n.id}">완전히 삭제</button></div>`; return; }
  box.innerHTML = `<input class="tt" name="title" aria-label="메모 제목" placeholder="제목" autocomplete="off"><div id="vchecks"></div><textarea name="body" aria-label="메모 내용" placeholder="내용을 적으세요. 저절로 저장됩니다."></textarea><div class="ms"><input class="tg" name="tags" aria-label="태그" placeholder="#태그"><input name="due" type="date" aria-label="마감일"><input name="time" type="time" aria-label="알림 시각"><label class="ck"><input type="checkbox" name="pin">고정</label><label class="ck"><input type="checkbox" name="done">완료</label><button class="b s" data-act="view-check">체크 항목</button><button class="b s red" data-act="view-trash">삭제</button><small id="vstate" role="status"></small></div>`;
  fillNote(n || { text: '', tags: [], due: '', time: '', pin: false });
}
function fillNote(n) { const L = n.text.split('\n'); V('title').value = L[0]; V('body').value = L.slice(1).join('\n'); V('tags').value = n.tags.map((t) => '#' + t).join(' '); V('due').value = n.due; V('time').value = n.time; V('pin').checked = n.pin; V('done').checked = !!n.done; V('done').closest('label').hidden = !n.id; viewChecks(); $('#vstate').textContent = n.edited ? ago(n.edited) + ' 수정' : ''; }
function viewChecks() { $('#vchecks').innerHTML = V('body').value.split('\n').map((l, i) => { const m = l.match(/^- \[([ x])\]\s*(.*)/); return m ? `<label class="ck${m[1] === 'x' ? ' did' : ''}"><input type="checkbox" data-vline="${i}"${m[1] === 'x' ? ' checked' : ''}><span class="el">${esc(m[2]) || '(빈 항목)'}</span></label>` : ''; }).join(''); }
function touchNote() {
  pend = { op: S.draft ? 'add' : 'edit', id: S.note, text: V('title').value + (V('body').value ? '\n' + V('body').value : ''), tags: V('tags').value.split(/\s+/), due: V('due').value, time: V('time').value, pin: V('pin').checked };
  $('#vstate').textContent = '저장 중…'; clearTimeout(saveT); saveT = setTimeout(() => run(flushNote), 600);
}
let saving = Promise.resolve();
function flushNote() {
  clearTimeout(saveT); return saving = saving.catch(() => {}).then(async () => {
    const b = pend; if (!b) return; pend = null; if (!b.text.trim()) { if ($('#vstate')) $('#vstate').textContent = ''; return; }
    if (b.op === 'add' && !S.draft) { b.op = 'edit'; b.id = S.note; }
    try {
      S.notes = (await api('notes', b)).notes; if (b.op === 'add') { S.note = S.notes[0].id; S.draft = false; $('#mview').dataset.key = S.note; }
      memos(); drawCal(); if (b.time) askNotify(); if (!pend && $('#vstate')) $('#vstate').textContent = '저장됨';
    } catch (e) { pend = pend || b; if ($('#vstate')) $('#vstate').textContent = '저장하지 못했습니다. 잠시 뒤 다시 저장합니다'; clearTimeout(saveT); saveT = setTimeout(() => run(flushNote), 5000); throw e; }
  });
}
async function pickNote(id) { await flushNote(); S.draft = false; S.note = id; viewNote(true); memos(); }
async function note(b) { await flushNote(); S.notes = (await api('notes', b)).notes; memos(); drawCal(); }
function checks() { const t = $('[name=text]', dlg); $('#checks').innerHTML = t.value.split('\n').map((l, i) => { const m = l.match(/^- \[([ x])\]\s*(.*)/); return m ? `<label class="ck"><input type="checkbox" data-line="${i}"${m[1] === 'x' ? ' checked' : ''}><span class="el">${esc(m[2])}</span></label>` : ''; }).join(''); }
function noteDialog(n, seed) {
  n = n || { text: seed || '', tags: [], due: '', time: '', pin: false };
  sheet(n.id ? '메모' : '새 메모', `<textarea name="text" autofocus aria-label="메모 내용" placeholder="첫 줄이 제목이 됩니다">${esc(n.text)}</textarea><div id="checks"></div><div class="fs">${field('태그(띄어쓰기로 구분)', `<input name="tags" value="${esc(n.tags.join(' '))}" list="taglist">`)}${field('마감일', `<input name="due" type="date" value="${n.due}">`)}${field('알림 시각', `<input name="time" type="time" value="${n.time}">`)}</div><div class="fs"><label class="ck"><input type="checkbox" name="pin"${n.pin ? ' checked' : ''}>맨 위에 고정</label><button type="button" class="b" data-act="note-check">체크 항목 넣기</button></div>`,
    (n.id ? '<button type="button" class="b red" data-act="note-trash">휴지통으로</button>' : '') + SAVE, async () => { const b = { op: n.id ? 'edit' : 'add', id: n.id, text: val('text'), tags: val('tags').split(/\s+/), due: val('due'), time: val('time'), pin: val('pin') }; await note(b); if (b.time) askNotify(); dirty = null; dlg.close(); });
  dlg.dataset.id = n.id || ''; const was = n.text; dirty = () => $('[name=text]', dlg) && $('[name=text]', dlg).value !== was; checks();
}
const askNotify = () => { if (window.Notification && Notification.permission === 'default') Notification.requestPermission(); };
function remind() {
  const now = new Date(), hm = pad(now.getHours()) + ':' + pad(now.getMinutes()); let done = {}; try { done = JSON.parse(localStorage.hdDone || '{}'); } catch (e) { /* 저장소를 못 써도 알림은 띄운다 */ }
  for (const n of live()) { const k = n.id + n.due + n.time; if (n.due === today() && n.time && !n.done && n.time <= hm && !done[k]) { done[k] = 1; notify(title(n), '메모 알림', k); } }
  remindEvents(done);
  try { localStorage.hdDone = JSON.stringify(Object.fromEntries(Object.entries(done).slice(-200))); } catch (e) { /* 위와 같음 */ }
}
function exportNotes() {
  const t = live().map((n) => `## ${title(n)}\n\n${[n.done ? '완료' : '', n.due && '마감 ' + n.due + ' ' + n.time, n.tags.map((x) => '#' + x).join(' ')].filter(Boolean).join(' · ')}\n\n${n.text.split('\n').slice(1).join('\n')}`).join('\n\n---\n\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff# 메모\n\n' + t], { type: 'text/markdown' })); a.download = `HomeDesk 메모 ${today()}.md`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* ── Threads와 AI: 독립 창에서는 옆 칸이나 새 창을, 브라우저에서는 옆 창을 쓴다 ── */
const PANES = [['threads', 'Threads', 'https://www.threads.com/'], ['gemini', 'Gemini', 'https://gemini.google.com/app'], ['claude', 'Claude', 'https://claude.ai/new'], ['chatgpt', 'ChatGPT', 'https://chatgpt.com/']], VIDS = [['youtube', 'YouTube', 'https://www.youtube.com/'], ['netflix', 'Netflix', 'https://www.netflix.com/browse']];
const HOST = window.chrome && window.chrome.webview;
const tell = (m) => { if (HOST) HOST.postMessage(m); };
const pn = () => { const t = S.set.threads; return { ...t, side: t.side || 'right', lefts: Array.isArray(t.lefts) ? t.lefts : t.side === 'left' ? PANES.map((p) => p[0]) : [], left: t.left || [t.width || 460, t.wide || 900, t.broad || 1618, 50, 50], width: t.width || 460, wide: t.wide || 900, broad: t.broad || 1618, open: Array.isArray(t.open) ? t.open : t.open === false ? [] : ['threads', 'gemini'], away: t.away || [], layout: t.layout || 'stack', layout2: t.layout2 || 'stack', cuts: t.cuts || [50, 50, 50, 50], shares: { threads: 55, gemini: 50, ...t.shares } }; };
/* change: 방금 고른 것. 창 프로그램이 화면에 들어가는지 보고, 안 되면 까닭을 알린 뒤 그대로 둔다. 정해진 배치는 창 프로그램이 돌려주어 그때 저장한다 */
function pane(k, url, change) { const t = { ...pn(), ...change }, m = { op: 'threads', side: t.side, lefts: t.lefts, left: t.left, width: t.width, wide: t.wide, broad: t.broad, open: t.open, away: t.away, layout: t.layout, layout2: t.layout2, cuts: t.cuts, shares: t.shares, every: t.every ?? 600 }; if (change) m.ask = true; if (url) { m.pane = k; m.url = url; } tell(m); }
if (HOST) HOST.addEventListener('message', (e) => { const d = e.data || {}, t = d.threads; if (!S.set) return; if (t) saveThreads({ ...pn(), ...t }).catch(say); if ('full' in d) setFull(d.full); if (d.wins) { S.wins = d.wins; wins(); } heard(d); if (d.spot) frame(d.spot); if (d.slide) slide(d.slide); if (d.span) { const r = document.documentElement.style; r.setProperty('--bgw', d.span.w / devicePixelRatio + 'px'); r.setProperty('--bgx', -d.span.x / devicePixelRatio + 'px'); barSize(); } if (d.bye && !still()) document.body.animate({ opacity: [1, 0], transform: ['none', 'scale(.96)'] }, { duration: 200, easing: 'ease-in', fill: 'forwards' }); if (d.outside) run(() => api('dock', { pane: d.outside, side: pn().side, open: true })); });
/* 아래 막대: 전체 화면이라 Windows 작업 표시줄이 가려질 때만 나온다 */
/* 막대를 Windows 작업 표시줄이 있던 높이에 맞춘다. 그러면 다른 프로그램을 최대화해도 막대가 그대로 보인다 */
const strip = () => { const h = screen.height - screen.availHeight; document.documentElement.style.setProperty('--strip', h >= 40 && h <= 110 ? `${h - 10}px` : '2.7rem'); };
addEventListener('resize', strip);
function setFull(on) { S.full = on; strip(); frame(); $('#tray').hidden = !on; $('#fullbtn').classList.toggle('dark', on); $('#fullbtn').textContent = on ? '전체 화면 끝내기' : '전체 화면'; if (S.set.full !== on) { S.set.full = on; api('settings', { full: on }).catch(say); } placeVideo(); }
function wins() {
  $('#wins').innerHTML = S.wins.map((w) => `<span class="w1" title="${esc(w.title)}"><button data-act="win" data-id="${esc(w.id)}">${w.icon ? `<img src="${esc(w.icon)}" alt="">` : `<i style="background:${hue(w.exe || w.title)}">${esc([...(w.exe || w.title)][0].toUpperCase())}</i>`}<span class="el">${esc(w.title)}</span></button><button class="x" data-act="win" data-end="1" data-id="${esc(w.id)}" aria-label="${esc(w.title)} 닫기">×</button></span>`).join('') || '<small class="mini">켜진 프로그램이 없습니다</small>';
}
const net = () => { $('#tk-net').classList.toggle('bad', !navigator.onLine); $('#tk-net span').textContent = navigator.onLine ? '인터넷' : '연결 끊김'; };
addEventListener('online', net); addEventListener('offline', net);

/* 영상 카드: 사이트는 카드 안에 직접 넣을 수 없어, 독립 창이 카드 자리에 맞춰 화면을 얹는다 */
const last = {};
/* 얹을 것 하나의 자리를 알린다. 바뀌었을 때만 보낸다 */
function put(id, url, el, show) {
  const b = el.getBoundingClientRect(), r = devicePixelRatio, over = $$('.pop').some((p) => { if (getComputedStyle(p).display === 'none') return false; const q = p.getBoundingClientRect(); return q.left < b.right && q.right > b.left && q.top < b.bottom && q.bottom > b.top; });
  const m = { op: 'web', id, url, show: show && !!b.width && !over, x: Math.round(b.left * r), y: Math.round(b.top * r), w: Math.round(b.width * r), h: Math.round(b.height * r) }, t = url ? JSON.stringify(m) : '';
  if (t !== (last[id] || '')) { last[id] = t; tell(m); } if (url) el.classList.toggle('up', m.show || el.classList.contains('up'));
}
const nowPage = () => S.set.pages.list.find((x) => x.id === S.set.pages.now);
function placeWebs() {
  const free = getComputedStyle(dlg).display === 'none', g = nowPage();
  put('card', HOST && g && shown('web') ? g.url : '', $('#web'), free && !S.at && !S.lay && !moving);
  const b = $('#sb'); for (const t of S.sites) put(t.id, t.url, b, free && t.id === S.at && !rise);
}
let vlast = '';
function placeVideo() {
  if (!HOST || !S.set || ride) return; placeWebs(); const k = S.set.off.includes('vid') ? '' : S.set.video, b = $('#vid').getBoundingClientRect();
  const gone = (x) => getComputedStyle(x).display === 'none', over = $$('.pop').some((p) => { if (gone(p)) return false; const q = p.getBoundingClientRect(); return q.left < b.right && q.right > b.left && q.top < b.bottom && q.bottom > b.top; });
  const m = { op: 'video', site: k || '', show: !!b.width && gone(dlg) && !S.at && !S.lay && !over && !moving, x: Math.round(b.left * devicePixelRatio), y: Math.round(b.top * devicePixelRatio), w: Math.round(b.width * devicePixelRatio), h: Math.round(b.height * devicePixelRatio) }, t = JSON.stringify(m);
  if (t !== vlast) { vlast = t; tell(m); } if (k && m.show) $('#vid').classList.add('up');
}
/* ── 열어 둔 사이트 ── 위쪽 색인으로 메인 화면과 오간다. 누른 자리에서 커지고, 다 커지면 그 자리에 사이트가 나온다 */
const stage = $('#stage'), site = (id) => S.sites.find((t) => t.id === id); S.sites = []; S.at = ''; let rise = false, seq = 0;
function lookAt(url, name) {
  let t = S.sites.find((x) => x.url === url && (!x.home || x.home === x.place));   // 같은 것이 열려 있으면 그 색인으로 간다. 다른 사이트로 옮겨 갔으면 새로 연다
  if (!t) { if (S.sites.length >= 12) return toast('사이트는 12개까지 열어 둡니다. 쓰지 않는 것을 닫아 주세요'); t = { id: 's' + ++seq, url, name: name || '', place: '' }; S.sites.push(t); $('#sb').classList.remove('up'); }
  siteGo(t.id);
}
function siteGo(id) {
  const was = S.at; S.at = id;
  if (id && !was) { scrollTo(0, 0); drawSites(); document.documentElement.classList.add('atsite'); const b = stage.parentNode.getBoundingClientRect(), at = press && Date.now() - press[2] < 4000; stage.style.transformOrigin = at ? `${press[0] - b.left}px ${press[1] - b.top}px` : ''; rise = true; setTimeout(() => { rise = false; placeVideo(); }, still() ? 0 : 430); }
  document.documentElement.classList.toggle('atsite', !!id); stage.classList.toggle('on', !!id); drawSites(); if (id && !$('#side2').firstChild) panel(); else soonInfo(); placeVideo();
}
function siteEnd(id, keep) {   // keep: 창 프로그램이 이미 치웠거나 단독 창으로 옮긴 것
  const i = S.sites.findIndex((t) => t.id === id); if (i < 0) return; S.sites.splice(i, 1); delete last[id]; if (!keep) tell({ op: 'web', id, url: '', show: false, x: 0, y: 0, w: 0, h: 0 });
  if (S.at === id) siteGo((S.sites[i] || S.sites[i - 1] || { id: '' }).id); else drawSites();
}
$('#sites').addEventListener('wheel', (e) => { const q = e.target.closest('.sts'); if (q && q.scrollWidth > q.clientWidth && e.deltaY) { e.preventDefault(); q.scrollLeft += e.deltaY; } }, { passive: false });
const label = (x) => (x.name && (!x.home || x.home === x.place) ? x.name : x.title || x.place) || x.name || '여는 중';   // 다른 사이트로 옮겨 갔으면 그 제목
function drawSites() {
  const el = $('#sites'), t = site(S.at), starred = t && S.marks.some((m) => m.url === t.now), dark = document.documentElement.dataset.theme === 'dark'; el.hidden = !S.sites.length;
  el.innerHTML = `<button class="st home" data-act="site" data-id="" aria-pressed="${!t}">메인 화면</button><div class="sts">${S.sites.map((x) => { const n = esc(label(x)); return `<div class="st${x === t ? ' on' : ''}"><button class="el" data-act="site" data-id="${x.id}" aria-pressed="${x === t}" title="${n}">${n}</button><button class="x" data-act="site-end" data-id="${x.id}" title="닫기" aria-label="${n} 닫기">×</button></div>`; }).join('')}</div>`
    + (t ? `<div class="sta"><span class="el">${esc(t.place)}</span><button class="b" data-act="site-do" data-k="back" title="뒤로" aria-label="뒤로"${t.back ? '' : ' disabled'}>←</button><button class="b" data-act="site-do" data-k="reload" title="새로고침" aria-label="새로고침">↻</button><button class="b${starred ? ' star' : ''}" data-act="mark-star"${/^https?:/.test(t.now || '') ? '' : ' hidden'} title="${starred ? '사이트 즐겨찾기에서 빼기' : '사이트 즐겨찾기에 넣기'}" aria-pressed="${!!starred}">${starred ? '★' : '☆'}</button><button class="b${PN.off ? '' : ' on'}" data-act="pn-toggle" aria-pressed="${!PN.off}" title="오른쪽의 정보와 즐겨찾기">옆 정보</button>${dark ? `<button class="b" data-act="deep" data-k="${S.set.deep ? 0 : 1}" title="사이트의 밝기">${S.set.deep ? '원래 색' : '어둡게'}</button>` : ''}<button class="b" data-act="site-do" data-k="window">단독 창</button><button class="b" data-act="site-do" data-k="browser">브라우저</button></div>` : '');
  const on = $('.st.on', el); if (on) on.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

/* ── 사이트 옆의 정보 칸 ── 사이트를 보는 동안에도 시계, 날씨, 일정, 메모, AI 남은 양을 본다 */
const PN = (() => { try { return JSON.parse(localStorage.hdPanel) || {}; } catch (e) { return {}; } })(), keepPN = () => { try { localStorage.hdPanel = JSON.stringify(PN); } catch (e) { /* 이 화면에서만 기억한다 */ } };
function panel() {
  const el = $('#side2'); el.hidden = !!PN.off; if (PN.off) return placeVideo();
  el.innerHTML = `<div class="seg flat" role="group" aria-label="옆 정보">${[['', '정보'], ['marks', '즐겨찾기']].map(([k, n]) => `<button data-act="pn-tab" data-k="${k}" class="${(PN.tab || '') === k ? 'on' : ''}" aria-pressed="${(PN.tab || '') === k}">${n}</button>`).join('')}</div>`
    + (PN.tab ? `<div class="mkh"><input id="mk-q" type="search" placeholder="이름이나 주소로 찾기" aria-label="즐겨찾기 찾기" autocomplete="off"><button class="b s" data-act="mark-import">가져오기</button></div><div class="pns" id="mk"></div>`
      : `<div class="pns"><div class="p2t"><strong id="p2-time"></strong><div><b id="p2-date"></b><span id="p2-wx"></span></div></div><h3>오늘</h3><div id="p2-day"></div><h3>메모</h3><form id="memo2"><input placeholder="빠른 메모 #태그 @내일" aria-label="빠른 메모" autocomplete="off"></form><div id="p2-memo"></div><h3>AI 남은 양</h3><div id="p2-ai"></div></div>`);
  info(); drawMarks(); placeVideo();
}
let later = 0; const soonInfo = () => { clearTimeout(later); later = setTimeout(info, 60); };
function p2clock() { const a = $('#p2-time'); if (!a || !S.at) return; const d = new Date(), left = T.end ? Math.max(0, Math.ceil((T.end - Date.now()) / 1000)) : 0; a.textContent = d.getHours() + ':' + pad(d.getMinutes()); $('#p2-date').textContent = `${d.getMonth() + 1}월 ${d.getDate()}일 ${DOW[d.getDay()]}요일${left ? ' · 타이머 ' + mmss(left) : ''}`; }
function info() {
  if (!$('#p2-time') || !S.at) return; p2clock(); const w = S.wx, c = S.set.cities[S.city], r = Math.round, t = today();
  $('#p2-wx').innerHTML = w ? `${wi(w.current.weather_code, w.current.is_day === 0)}${r(w.current.temperature_2m)}° ${sky(w.current.weather_code)} · ${r(w.daily.temperature_2m_max[0])}°/${r(w.daily.temperature_2m_min[0])}°` : esc(c.name);
  const row = (act, data, time, name, color, sub) => `<button class="p2r" data-act="${act}" ${data}><time>${esc(time)}</time><i style="background:${color}"></i><span class="el">${esc(name)}</span>${sub ? `<small>${esc(sub)}</small>` : ''}</button>`;
  const E = (S.days || []).filter((e) => on(e, t)), N = dueNotes(t), next = (S.days || []).filter((e) => e.start.slice(0, 10) > t).slice(0, 3);
  $('#p2-day').innerHTML = (E.map((e) => row('ev', `data-u="${esc(e.uid)}" data-s="${e.start}"`, e.allday ? '종일' : e.start.slice(11), e.title, tint(e))).concat(N.map((n) => row('note', `data-id="${n.id}"`, n.time || '마감', title(n), 'var(--mut)'))).join('') || '<p>오늘 일정이 없습니다.</p>') + next.map((e) => row('ev', `data-u="${esc(e.uid)}" data-s="${e.start}"`, md(e.start), e.title, tint(e))).join('');
  const M = live().filter((n) => !n.done).sort((a, b) => b.pin - a.pin || b.made - a.made).slice(0, 6); $('#p2-memo').innerHTML = M.map((n) => `<button class="p2r" data-act="note" data-id="${n.id}"><span class="el">${n.pin ? '• ' : ''}${esc(title(n))}</span></button>`).join('') || '<p>메모가 없습니다.</p>';
  $('#p2-ai').innerHTML = AIS.map(([k, n, color]) => ((S.usage[k] || {}).windows || []).map((w) => { const p = Math.round(100 - w.pct); return `<button class="p2a ${p < 20 ? 'low' : p < 50 ? 'mid' : ''}" data-act="ai" data-k="${k}"><span>${n} <small>${esc(w.label)}</small></span><strong>${p}%</strong><i><u style="width:${p}%;background:${color}"></u></i></button>`; }).join('')).join('') || '<p>아직 값이 없습니다.</p>';
}
/* ── 사이트 즐겨찾기 ── 누르면 지금 색인에서 열고, ＋는 색인을 하나 더 연다 */
const mine = () => { const L = [...S.bm.quick, ...S.bm.tabs.flatMap((t) => t.items)].filter((i) => i.kind === 'web'), seen = new Set(); return L.filter((i) => !seen.has(i.url) && seen.add(i.url)); };
const letter = (n) => `<i style="background:hsl(${[...n].reduce((a, c) => a * 31 + c.charCodeAt(0) >>> 0, 7) % 360} 38% 42%)">${esc([...n.trim()][0] || '·')}</i>`;
function drawMarks() {
  const el = $('#mk'); if (!el) return; const q = $('#mk-q').value.trim().toLowerCase(), open = new Set($$('details[open]', el).map((d) => d.dataset.f));
  const row = (m, own) => `<div class="mkr"><button data-act="mark-go" data-u="${esc(m.url)}" data-n="${esc(m.name)}" title="${esc(m.name + '\n' + m.url)}">${own && m.icon ? `<img src="/icon/${esc(m.icon)}" alt="">` : letter(m.name)}<span class="el">${esc(m.name)}</span></button><button class="x" data-act="mark-go" data-here="1" data-u="${esc(m.url)}" data-n="${esc(m.name)}" title="지금 색인에서 바꿔 열기" aria-label="${esc(m.name)} 지금 색인에서 열기">⇄</button>${own ? '' : `<button class="x" data-act="mark-drop" data-id="${m.id}" title="빼기" aria-label="${esc(m.name)} 빼기">×</button>`}</div>`;
  if (q) { const L = [...mine().map((m) => [m, 1]), ...S.marks.map((m) => [m, 0])].filter(([m]) => (m.name + ' ' + m.url).toLowerCase().includes(q)); el.innerHTML = L.slice(0, 150).map(([m, o]) => row(m, o)).join('') || '<p>찾는 것이 없습니다.</p>'; return; }
  const G = new Map(); for (const m of S.marks) { if (!G.has(m.folder)) G.set(m.folder, []); G.get(m.folder).push(m); }
  const box = (name, L, own, first) => `<details data-f="${esc(name)}"${open.has(name) || (first && !el.firstChild) ? ' open' : ''}><summary><span class="el">${esc(name)}</span><small>${L.length}</small>${own ? '' : `<button class="x" data-act="mark-folder" data-f="${esc(name)}" title="이 묶음 빼기" aria-label="${esc(name)} 묶음 빼기">×</button>`}</summary>${L.map((m) => row(m, own)).join('')}</details>`;
  el.innerHTML = box('Home Desk 즐겨찾기', mine(), 1, 1) + [...G].map(([n, L]) => box(n, L, 0, G.size === 1)).join('') + (S.marks.length ? '' : '<p>위의 <b>가져오기</b>를 누르면 크롬이나 엣지의 즐겨찾기를 폴더째 가져옵니다. 보던 사이트는 위쪽의 ☆로 넣습니다.</p>');
}
const marks = async (b) => { const r = await api('marks', b); S.marks = r.marks; drawMarks(); drawSites(); return r; };
async function marksDialog(id) {
  const L = await api('marks'); if (!L.length) return sheet('즐겨찾기 가져오기', `<p>이 ${PC}에서 크롬이나 엣지의 즐겨찾기를 찾지 못했습니다.</p>`);
  const now = L.find((x) => x.id === id) || L[0], F = await api('marks?id=' + encodeURIComponent(now.id));
  sheet('즐겨찾기 가져오기', `<div class="seg">${L.map((x) => `<button type="button" data-act="mark-import" data-id="${esc(x.id)}" class="${x === now ? 'on' : ''}" aria-pressed="${x === now}">${esc(x.name)}${L.filter((y) => y.name === x.name).length > 1 ? ' ' + esc(x.who) : ''}</button>`).join('')}</div>${F.length ? `<label class="ck"><input type="checkbox" name="mall" checked>모두 고르기</label><div class="mkf">${F.map((f) => `<label class="ck"><input type="checkbox" name="mf" value="${esc(f.folder)}"${f.new ? ' checked' : ''}><span class="el">${esc(f.folder)}</span><small>${f.new === f.all ? f.all + '개' : `새로 ${f.new}개 / ${f.all}개`}</small></label>`).join('')}</div>` : '<p>이 프로필에는 즐겨찾기가 없습니다.</p>'}<p>고른 폴더를 사이트 즐겨찾기로 복사합니다. 이미 있는 주소는 건너뛰고, 브라우저의 즐겨찾기는 그대로 둡니다. 비밀번호와 방문 기록은 읽지 않습니다.</p>`,
    SAVE.replace('>저장<', '>가져오기<'), async () => { const f = $$('[name=mf]:checked', dlg).map((x) => x.value); if (!f.length) throw Error('가져올 폴더를 골라 주세요'); const r = await marks({ op: 'import', from: now.id, folders: f }); dlg.close(); toast(`${r.added}개를 가져왔습니다`); });
}
function heard(d) {   // 창 프로그램이 알려 온 것
  if (d.app) S.app = d.app;
  if (d.web) { const w = d.web, t = site(w.id); if (t) { Object.assign(t, { place: w.place, title: w.title, back: w.back, now: w.url, home: t.home || (w.url !== 'about:blank' ? w.place : '') }); drawSites(); } if (w.id === 'card' && S.webBack !== w.back) { S.webBack = w.back; webCard(); } }
  if (d.webin) { S.sites.push(d.webin); last[d.webin.id] = 'x'; siteGo(d.webin.id); }
  if (d.webopen) lookAt(d.webopen);
  if (d.webend) siteEnd(d.webend);
  if (d.webbad) { toast('열 수 없는 주소이거나, 파일을 옮겼거나 지웠습니다'); siteEnd(d.webbad, true); }
}
/* ── 웹 카드 ── */
function webCard() {
  const g = S.set.pages, n = nowPage(), L = g.list; for (const q of ['#web-back', '#web-again', '#web-big']) $(q).hidden = !HOST || !n || (q === '#web-back' && !S.webBack);
  $('#web-tabs').innerHTML = HOST && L.length > 1 ? L.map((x) => `<button data-act="web-pick" data-id="${x.id}" class="${x.id === g.now ? 'on' : ''}" aria-pressed="${x.id === g.now}">${esc(x.name)}</button>`).join('') : '';
  const key = HOST && n ? n.id : ''; if (key && $('#web').dataset.key === key) return placeVideo(); $('#web').dataset.key = key; $('#web').classList.remove('up');
  $('#web').innerHTML = key ? '<p>여는 중입니다…</p>' : L.length ? `<div class="wpick">${L.map((x) => `<button data-act="web-pick" data-id="${x.id}">${esc(x.name)}</button>`).join('')}</div>` : '<div class="wpick"><button data-act="web-open">띄울 사이트나 파일 고르기</button></div>'; placeVideo();
}
const webs = async (b) => { S.set = await api('pages', b); S.webBack = false; webCard(); };
function webDialog() {
  const g = S.set.pages, EV = [[0, '안 함'], [60, '1분마다'], [300, '5분마다'], [600, '10분마다'], [1800, '30분마다'], [3600, '1시간마다']];
  sheet('웹 카드에 띄울 화면', `${g.list.length ? `<div class="clist">${g.list.map((x) => `<div><b class="el">${esc(x.name)}</b><small class="el">${esc(x.url.startsWith('file:') ? '파일' : new URL(x.url).host)}</small><button type="button" class="b s red" data-act="web-drop" data-id="${x.id}">빼기</button></div>`).join('')}</div>` : ''}<div class="fs">${field('이름', '<input name="name" maxlength="30" placeholder="비워 두면 자동으로 정합니다">')}</div><div class="fs">${field('사이트 주소 또는 HTML·PDF 파일 위치', '<input name="target" autofocus placeholder="https://… 또는 ' + (MAC ? '/Users/…' : 'D:\\…') + '">')}<button type="button" class="b" data-act="pick">파일 찾기</button><button class="b dark">넣기</button></div>${line2('새로 고침', '읽거나 적는 중이면 건너뜁니다', `<select name="webevery" aria-label="새로 고침">${EV.map(([k, n]) => `<option value="${k}"${k === g.every ? ' selected' : ''}>${n}</option>`).join('')}</select>`)}<p>로그인이 필요한 사이트는 카드에서 처음 한 번 로그인합니다. 크롬의 로그인과는 따로입니다.</p>`, '', async () => { if (!val('target')) throw Error('사이트 주소나 파일 위치를 적어 주세요'); await webs({ op: 'add', name: val('name'), target: val('target') }); dlg.close(); });
}
const line2 = (name, help, control) => `<div class="sl"><div><b>${name}</b>${help ? `<small>${help}</small>` : ''}</div>${control}</div>`;
let webAt = Date.now();
function webTick() { const e = S.set.pages.every; if (HOST && e && nowPage() && shown('web') && Date.now() - webAt > e * 1000) { webAt = Date.now(); tell({ op: 'web-do', id: 'card', act: 'again' }); } }

/* ── 최근 파일 ── */
const REC = { 문서: '#2b62c9', 표: '#1f7a5c', 그림: '#a63d78', '영상·소리': '#6a4bb5', '그 밖': '#45526a' };
async function recent() { if (!shown('rec') || document.hidden) return; try { const d = await api('recent'); S.rec = d.files; S.recDirs = d.folders; drawRec(); } catch (e) { if (!S.rec) $('#rec').innerHTML = `<p class="empty">${esc(e.message)}</p>`; } }
function drawRec() {
  const L = S.rec, k = S.recKind; if (!L) { $('#rec').innerHTML = '<p class="empty">찾는 중입니다…</p>'; return; }
  $('#rec-tabs').innerHTML = ['', ...Object.keys(REC).filter((x) => L.some((f) => f.kind === x))].map((x) => `<button data-act="rec-kind" data-k="${x}" class="${x === (k || '') ? 'on' : ''}" aria-pressed="${x === (k || '')}">${x || '전체'}</button>`).join('');
  $('#rec').innerHTML = L.filter((f) => !k || f.kind === k).map((f) => `<button class="rf" data-act="rec-go" data-id="${f.id}" title="${esc(f.name + '\n' + f.folder)}"><i style="background:${REC[f.kind]}">${esc(f.name.split('.').pop().toUpperCase())}</i><b class="el">${esc(f.name)}</b><small class="el">${esc(f.folder)}</small><small>${ago(f.at)}</small></button>`).join('') || `<p class="empty">${S.recDirs.length ? '최근에 고친 문서나 그림이 없습니다.' : '위의 폴더 단추로 살펴볼 폴더를 골라 주세요.'}</p>`;
}
const recDialog = () => sheet('최근 파일을 찾을 폴더', `<div class="clist">${S.recDirs.map((p) => `<div><b class="el" title="${esc(p)}">${esc(p)}</b><button type="button" class="b s red" data-act="rec-drop" data-p="${esc(p)}">빼기</button></div>`).join('') || '<p>아직 고른 폴더가 없습니다.</p>'}</div><div class="fs">${field('폴더 위치', '<input name="target" autofocus placeholder="' + (MAC ? '/Users/…' : 'D:\\작업') + '">')}<button type="button" class="b" data-act="pick-dir">폴더 찾기</button><button class="b dark">넣기</button></div><p>고른 폴더와 그 안에서 최근에 고친 문서, 표, 그림, 영상을 보여 줍니다. 프로그램 파일은 나오지 않고, 목록은 저장하지 않습니다.${MAC ? '' : ' Windows의 최근 항목 기록이 켜져 있으면 그것도 함께 보여 줍니다.'}</p>`, '', async () => { const d = await api('recent/folders', { op: 'add', path: val('target') }); S.rec = d.files; S.recDirs = d.folders; drawRec(); recDialog(); });

/* ── 타이머 ── 남은 시간은 끝나는 시각으로 적어 두어, 화면을 새로 열어도 이어진다 */
const T = (() => { try { return JSON.parse(localStorage.hdTimer) || {}; } catch (e) { return {}; } })(); let ring = null;
const keepT = () => { try { localStorage.hdTimer = JSON.stringify(T); } catch (e) { /* 저장하지 못해도 이 화면에서는 돈다 */ } };
const mmss = (s) => s >= 3600 ? `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}` : `${pad(Math.floor(s / 60))}:${pad(s % 60)}`;
function chime() { if (!ring) return; try { ring.resume(); [0, .22, .44, 1.1, 1.32, 1.54].forEach((at, n) => { const o = ring.createOscillator(), g = ring.createGain(), t = ring.currentTime + at; o.type = 'sine'; o.frequency.value = [880, 1108.7, 1318.5][n % 3]; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.22, t + .02); g.gain.exponentialRampToValueAtTime(.001, t + .9); o.connect(g).connect(ring.destination); o.start(t); o.stop(t + 1); }); } catch (e) { /* 소리를 못 내도 알림은 뜬다 */ } }
function timer(draw) {
  if (T.end && Date.now() >= T.end) { const late = Date.now() - T.end; T.end = 0; T.left = 0; T.done = true; keepT(); draw = true; if (late < 6e5) { chime(); notify('타이머가 끝났습니다', `${Math.round(T.total / 60)}분`, 'timer'); } }
  if (!shown('tm')) return; const left = T.end ? Math.max(0, Math.ceil((T.end - Date.now()) / 1000)) : T.left ?? 0, box = $('#tm');
  if (draw || !box.firstChild) { box.classList.toggle('done', !!T.done); box.innerHTML = `<strong></strong><div class="tmb"><u></u></div><div class="tmp">${T.end || T.left ? `<button class="b s on" data-act="tm-go">${T.end ? '잠깐 멈춤' : '이어서'}</button><button class="b s" data-act="tm-end">그만</button>` : [5, 10, 25, 50].map((m) => `<button class="b s" data-act="tm-set" data-m="${m}">${m}분</button>`).join('') + '<button class="b s" data-act="tm-own">직접</button>'}</div>`; }
  $('strong', box).textContent = mmss(left); $('u', box).style.width = T.total ? left / T.total * 100 + '%' : '0'; $('#tm-sub').textContent = T.end ? new Date(T.end).toTimeString().slice(0, 5) + '에 끝남' : T.done ? '끝났습니다' : '';
}
function startTimer(sec) { Object.assign(T, { total: sec, end: Date.now() + sec * 1000, left: 0, done: false }); ring = ring || new AudioContext(); askNotify(); keepT(); timer(true); }

/* ── 알림 ── 이 프로그램이 켜져 있을 때만 뜬다 */
function notify(title, body, tag) { toast(body ? `${title} · ${body}` : title); if (window.Notification && Notification.permission === 'granted') new Notification(title, { body, tag }); }
function remindEvents(done) {
  const lead = S.set.remind.event; if (lead < 0) return; const now = Date.now();
  for (const e of S.near || []) { const at = new Date(e.start).getTime(), k = 'ev' + e.uid + e.start; if (now < at - lead * 6e4 || now >= at + 6e4 || done[k]) continue; done[k] = 1; const m = Math.ceil((at - now) / 6e4); notify(e.title, (m > 0 ? m + '분 뒤, ' : '지금, ') + e.start.slice(11) + (e.place ? ' · ' + e.place.split('\n')[0] : ''), k); }
}
/* 절반 넘게 쓴 한도가 새로 채워졌을 때와, 20% 아래로 떨어졌을 때 한 번씩 */
function remindAI() {
  if (!S.set.remind.ai) return; let st = {}; try { st = JSON.parse(localStorage.hdAi || '{}'); } catch (e) { /* 처음이면 비어 있다 */ } const now = Date.now() / 1000;
  for (const [k, n] of AIS) for (const w of (S.usage[k] || {}).windows || []) {
    const id = k + w.label, was = st[id]; if (was && !was.told && now >= was.reset && was.pct >= 50) { was.told = true; if (now - was.reset < 7200) notify(`${n} ${w.label} 한도가 새로 채워졌습니다`, '', 'ai' + id); }
    if (!w.reset || w.renewed || w.reset <= now) continue; const same = was && Math.abs(was.reset - w.reset) < 900, low = 100 - w.pct < 20;
    if (low && was && !(same && was.low)) notify(`${n} ${w.label} 한도가 ${Math.round(100 - w.pct)}% 남았습니다`, until(w) + ' 뒤 초기화', 'low' + id);
    st[id] = { reset: w.reset, pct: w.pct, low: low || !!(same && was.low) };
  }
  try { localStorage.hdAi = JSON.stringify(st); } catch (e) { /* 위와 같음 */ }
}
function video() {
  const k = HOST ? S.set.video : ''; $('#vid-back').hidden = !k;
  $('#vid-tabs').innerHTML = VIDS.map(([a, n]) => `<button data-act="vid" data-k="${a}" class="${a === k ? 'on' : ''}" aria-pressed="${a === k}">${n}</button>`).join('') + (k ? '<button data-act="vid" data-k="">끄기</button>' : '');
  $('#vid').classList.remove('up'); $('#vid').innerHTML = k ? '<p>여는 중입니다…</p>' : `<div class="vpick">${VIDS.map(([a, n]) => `<button data-act="vid" data-k="${a}" class="${a}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z"/></svg>${n}</button>`).join('')}</div>`; placeVideo();
}
function showPane(k) { const t = pn(); if (!HOST) return popup(PANES.find((p) => p[0] === k)[2], k); pane('', '', { open: t.open.includes(k) ? t.open.filter((x) => x !== k) : [...t.open, k] }); }
const STACK = [['stack', '위아래'], ['grid', '2열'], ['row', '나란히']];
/* 창의 폭과 자리. 21:9처럼 넓은 모니터에서 필요한 만큼만 쓰고 그 자리에 잠근다 */
const WIDTHS = [[100 / 3, '1/3'], [50, '절반'], [200 / 3, '2/3'], [75, '3/4'], [100, '전체']], near = (a, b) => Math.abs(a - b) < 1.2;
const side3 = (f) => near(f.left, 0) ? 'l' : near(f.left + f.width, 100) ? 'r' : 'c';
function frame(f) {
  if (f) S.spot = f; f = S.spot; if (!f) return; const el = $('#frame'), full = f.width > 99, at = full ? '' : side3(f), off = f.locked ? ' disabled' : '';
  $('#framebox').hidden = !!S.full; $('#framebtn').textContent = f.locked ? '창 잠김 ▾' : '창 크기 ▾'; $('#framebtn').classList.toggle('on', f.locked);
  el.innerHTML = `<div class="frm" style="aspect-ratio:${f.w}/${f.h}"><i style="left:${f.left}%;width:${f.width}%;top:${f.top}%;height:${f.height}%"></i></div><p>모니터 ${f.w}×${f.h}에서 창이 쓰는 폭 <b id="fr-n">${Math.round(f.width)}%</b></p>
<div class="seg" role="group" aria-label="폭">${WIDTHS.map(([w, n]) => `<button data-act="frame-set" data-w="${w}" class="${near(w, f.width) ? 'on' : ''}"${off || (w < f.min ? ' disabled' : '')}>${n}</button>`).join('')}</div>
<input type="range" id="fr-w" min="${f.min}" max="100" step="1" value="${Math.round(f.width)}" aria-label="창의 폭"${off}>
<div class="seg" role="group" aria-label="자리">${[['l', '왼쪽'], ['c', '가운데'], ['r', '오른쪽']].map(([k, n]) => `<button data-act="frame-set" data-at="${k}" class="${at === k ? 'on' : ''}"${off || (full ? ' disabled' : '')}>${n}</button>`).join('')}</div>
<button class="b ${f.locked ? '' : 'dark'}" data-act="frame-lock">${f.locked ? '잠금 풀기' : '이 위치와 크기로 잠그기'}</button><p>${f.locked ? '창과 옆 칸의 경계선이 끌리지 않습니다. 모니터를 껐다 켜도 이 자리로 돌아옵니다.' : '창을 직접 끌어 맞춘 뒤 잠가도 됩니다.'}</p>`;
}
const setFrame = (w, at) => tell({ op: 'spot', width: w, left: at === 'l' ? 0 : at === 'r' ? 100 - w : (100 - w) / 2 });
$('#frame').addEventListener('input', (e) => { const w = +e.target.value, a = side3(S.spot), i = $('.frm i'); $('#fr-n').textContent = w + '%'; Object.assign(i.style, { width: w + '%', left: (a === 'l' ? 0 : a === 'r' ? 100 - w : (100 - w) / 2) + '%' }); });
$('#frame').addEventListener('change', (e) => setFrame(+e.target.value, S.spot.width > 99 ? 'c' : side3(S.spot)));
/* 배치 고르기: 위쪽 단추 옆과 설정에 같은 것이 나온다 */
const seat = (p, k) => p.away.includes(k) ? 'w' : p.lefts.includes(k) ? 'l' : 'r';
function arrange() {
  const p = pn(), line = (n, c) => `<div class="sl"><div><b>${n}</b></div>${c}</div>`;
  return line('옆 칸 배치', chips('th-lay', STACK, p.layout)) + line('새 창 배치', chips('th-lay2', STACK, p.layout2)) + PANES.map(([k, n]) => line(n, chips('th-to', [[k + ':l', '왼쪽'], [k + ':r', '오른쪽'], [k + ':w', '새 창']], k + ':' + seat(p, k)))).join('')
    + '<div class="sl"><div><b>한꺼번에</b></div><div class="chips"><button type="button" data-act="th-all" data-k="l">왼쪽</button><button type="button" data-act="th-all" data-k="r">오른쪽</button><button type="button" data-act="th-all" data-k="w">새 창</button></div></div><p class="mini">도구마다 정한 쪽에 열립니다. 창이 좁아 양쪽을 함께 둘 수 없으면 오른쪽에 모입니다. 2열은 셋이나 넷이면 밭 전(田) 자로, 나란히는 한 줄로 놓입니다. 새 창은 다른 모니터로 끌어다 두면 그 자리를 기억합니다.</p>';
}
function threads() {
  const p = pn(), side = HOST ? p.lefts.includes('threads') ? 'left' : 'right' : p.side, shown = HOST ? p.open : []; $('#panes').innerHTML = PANES.map(([k, n]) => { const on = shown.includes(k); return `<button data-act="pane" data-k="${k}" class="${on ? 'on' : ''}" aria-pressed="${on}" title="${n} ${on ? '닫기' : !HOST ? '옆에 열기' : { w: '새 창에 열기', l: '왼쪽에 열기', r: '오른쪽에 열기' }[seat(p, k)]}">${n}</button>`; }).join('') + (HOST ? `<button data-act="bots" id="botbtn" aria-expanded="${!$('#bots').hidden}" title="위아래, 2열, 나란히, 새 창 고르기">배치 ▾</button>` : '');
  if (HOST) { $('#bots').innerHTML = arrange(); $$('.thl', dlg).forEach((x) => { x.innerHTML = arrange(); }); } $('#th-side').innerHTML = [['left', '왼쪽'], ['right', '오른쪽']].map(([k, n]) => `<button data-act="th-side" data-k="${k}" class="${k === side ? 'on' : ''}" aria-pressed="${k === side}">${n}</button>`).join('');
  const t = S.set.threads, row = (L, k) => L.map((w, i) => `<span><button class="el" data-act="th-go" data-k="${k}" data-i="${i}">${k === 'accounts' ? '@' : ''}${esc(w)}</button><button data-act="th-drop" data-k="${k}" data-i="${i}" aria-label="${esc(w)} 빼기">×</button></span>`).join('') || '<small class="mini">없음</small>';
  if (HOST) $('#th-open').textContent = shown.includes('threads') ? '닫기' : '열기';
  $('#th').innerHTML = `<div class="thg"><div><h3>키워드로 찾기</h3><div class="kw">${row(t.keywords, 'keywords')}</div></div><div><h3>자주 보는 계정</h3><div class="kw">${row(t.accounts, 'accounts')}</div></div></div><form id="th-form" class="row"><input id="th-in" aria-label="키워드 또는 계정 추가" placeholder="키워드 또는 @계정 추가"><button class="b s">추가</button></form><p class="mini" style="margin-top:.5rem">${HOST ? '키워드나 계정을 누르면 옆 칸에서 열립니다. 경계선을 끌면 폭과 높이가 바뀝니다.' : 'Threads 창이 고른 쪽에 붙고 이 프로그램은 남은 폭에 맞춰집니다. Threads를 닫으면 다시 넓어집니다.'}</p>`;
}
async function popup(u, k = 'threads') { if (HOST) { const t = pn(); return pane(k, u, { open: t.open.includes(k) ? t.open : [...t.open, k] }); } const h = screen.availHeight, w = window.open(u, 'hd_threads', `popup,width=480,height=${h},left=${(screen.availLeft || 0) + (S.set.threads.side === 'left' ? 0 : screen.availWidth - 480)},top=0`); if (w) { S.th = k; run(() => api('dock', { side: pn().side, pane: k })); } if (!w) toast('팝업이 차단되었습니다. 주소창 오른쪽에서 허용해 주세요'); else w.focus(); }
const saveThreads = async (t) => { S.set = await api('settings', { threads: t }); threads(); };

/* ── 이름 ── */
const named = () => { $('#me').textContent = document.title = me(); tell({ op: 'name', text: me() }); };
const rename = () => sheet('이름 바꾸기', field('화면 왼쪽 위와 창 제목에 나올 이름', `<input name="name" value="${esc(me())}" maxlength="30" autofocus>`) + (MAC ? '' : '<p>바탕화면 바로가기의 이름은 그대로입니다. 바로가기는 F2로 바꿔도 잘 열립니다.</p>'), SAVE, async () => { S.set = await api('settings', { name: val('name') }); named(); drawPC(); dlg.close(); });

/* ── 설정 ── */
const NEED = '2.18.0';   // 이 화면이 필요로 하는 창 프로그램의 판. app/HomeDesk.cs를 고치면 함께 올린다
const DEPTH = [['flat', '없음'], ['soft', '은은하게'], ['float', '떠 있는 느낌'], ['slab', '두께가 있는 판'], ['puffy', '도톰한 양각']];
const depth = () => { document.documentElement.dataset.depth = S.set.depth; };
/* 이 컴퓨터에 깔린 글꼴만 보여 준다. 글꼴이 없으면 대신 쓰는 글꼴과 폭이 같게 나온다 */
const FONTS = [['Pretendard', '프리텐다드'], ['Noto Sans KR', '본고딕'], ['Malgun Gothic', '맑은 고딕'], ['Apple SD Gothic Neo', '애플 고딕'], ['NanumGothic', '나눔고딕'], ['NanumSquare Neo', '나눔스퀘어 네오'], ['KoPubWorldDotum', 'KoPub 돋움'], ['IBM Plex Sans KR', 'IBM 플렉스'], ['Wanted Sans', '원티드 산스'], ['SUIT', '수트'], ['Gowun Dodum', '고운돋움']];
function fontsHere() { const c = document.createElement('canvas').getContext('2d'), w = (f) => { c.font = `40px ${f}`; return c.measureText('가나다 Home Desk 0123').width; }; return FONTS.filter(([k], i) => !i || ['serif', 'monospace'].every((b) => Math.abs(w(`"${k}",${b}`) - w(b)) > .1)); }
const chips = (act, L, v) => `<div class="chips">${L.map(([k, n]) => `<button type="button" data-act="${act}" data-k="${k}" class="${k === v ? 'on' : ''}" aria-pressed="${k === v}">${n}</button>`).join('')}</div>`;
const pick = (act, v) => $$(`[data-act=${act}]`, dlg).forEach((b) => { const o = b.dataset.k === String(v); b.classList.toggle('on', o); b.setAttribute('aria-pressed', o); });
const PARTS = [['look', '화면'], ['cal', '일정'], ['bell', '알림'], ['side', '옆 화면'], ['ai', 'AI'], ['etc', '일반']], PART_OF = { cals: 'cal', kinds: 'cal' };
/* 설정: 왼쪽에서 항목을 고르면 오른쪽에 그 내용만 나온다 */
async function settings(to) {
  claudeInfo = await api('claude').catch(() => ({})); const s = S.set, [boot, bak] = await Promise.all([api('autostart').catch(() => ({})), api('backup').catch(() => ({ drives: [] }))]); S.part = PART_OF[to] || to || S.part || 'look';
  const line = (name, help, control) => `<div class="sl"><div><b>${name}</b>${help ? `<small>${help}</small>` : ''}</div>${control}</div>`;
  const B = {
    look: line('글자·아이콘 크기', '카드마다 다시 크기에 맞춰집니다', chips('scale', [[.9, '아주 작게'], [1, '작게'], [1.12, '보통'], [1.25, '크게']], s.scale))
      + `<div class="sl col"><div><b>글꼴</b><small>이 컴퓨터에 깔린 글꼴입니다. 고르면 바로 바뀝니다</small></div><div class="chips fonts">${fontsHere().map(([k, n]) => `<button type="button" data-act="font" data-k="${k}" style="font-family:'${k}'" class="${k === (s.font || 'Pretendard') ? 'on' : ''}" aria-pressed="${k === (s.font || 'Pretendard')}">${n}</button>`).join('')}</div></div>`
      + `<div class="sl col"><div><b>카드 입체감</b><small>고르면 바로 바뀝니다</small></div><div class="depths">${DEPTH.map(([k, n]) => `<button type="button" data-act="depth" data-k="${k}" class="${k === s.depth ? 'on' : ''}" aria-pressed="${k === s.depth}"><span data-depth="${k}"><i></i></span>${n}</button>`).join('')}</div></div>`
      + line('밝기', '', chips('theme', [['light', '라이트'], ['dark', '다크']], s.theme)) + (HOST && S.app ? line('다크일 때 사이트', '어두운 화면이 없는 사이트도 어둡게 보여 줍니다. 사진은 그대로입니다', chips('deep', [['1', '어둡게'], ['0', '원래 색']], s.deep ? '1' : '0')) : '') + line('배경 그림', '기본 그림이나 내 사진을 고르고 투명도를 맞춥니다', '<button type="button" class="b" data-act="bg-open">배경 고르기</button>'),
    cal: `<h3 id="kinds">일정 종류와 색</h3><p>제목에 낱말이 들어 있으면 그 색이 됩니다. 일정을 눌러 직접 고를 수도 있습니다.</p>${s.kinds.map((k, i) => `<div class="krow" data-id="${esc(k.id)}"><input type="color" name="kcolor" value="${esc(k.color)}" aria-label="색"><input name="kname" value="${esc(k.name)}" aria-label="종류 이름" maxlength="20"><input name="kwords" value="${esc(k.words.join(', '))}" aria-label="낱말" placeholder="낱말: 회의, 미팅"><button type="button" class="b red" data-act="kind-drop" data-i="${i}">삭제</button></div>`).join('')}<div><button type="button" class="b" data-act="kind-add">종류 추가</button></div>
<h3 id="cals">구글 캘린더</h3>${s.calendars.map((c) => `<div class="crow"><input type="color" name="color" data-cal="${c.id}" value="${esc(c.color)}" aria-label="색"><input name="name" data-cal="${c.id}" value="${esc(c.name)}" aria-label="이름"><label class="ck"><input type="checkbox" name="on" data-cal="${c.id}"${c.on ? ' checked' : ''}>표시</label><button type="button" class="b red" data-act="cal-drop" data-id="${c.id}">연결 끊기</button></div>${(S.calStatus.find((x) => x.id === c.id) || {}).error ? `<p class="err">${esc(S.calStatus.find((x) => x.id === c.id).error)}</p>` : ''}`).join('')}
<details${s.calendars.length ? '' : ' open'}><summary>캘린더 연결하기</summary><p>${PC} 브라우저에서 구글 캘린더 → 설정 → 왼쪽의 내 캘린더 이름 → <b>캘린더 통합</b> → <b>iCal 형식의 비공개 주소</b>를 복사해 붙여넣으세요. 비밀번호처럼 다루며, ${MAC ? '이 Mac에서 내 계정만 읽을 수 있는 폴더에 저장합니다' : '이 PC에만 암호화해 저장합니다'}.</p><div class="fs"><input type="color" name="ccolor" value="#1f4fc4" aria-label="색">${field('이름', '<input name="cname" placeholder="예: 업무">')}<label class="f" style="flex:2"><span>비공개 주소</span><input name="curl" type="password" autocomplete="off" placeholder="https://calendar.google.com/…/basic.ics"></label><button type="button" class="b dark" data-act="cal-save">연결</button></div></details>`,
    bell: line('일정 시작 전에', '종일 일정은 알리지 않습니다', chips('ev-lead', [[-1, '안 함'], [0, '정각'], [5, '5분'], [10, '10분'], [30, '30분'], [60, '1시간']].map(([k, n]) => [String(k), n]), String(s.remind.event))) + line('AI 한도', '절반 넘게 쓴 한도가 새로 채워졌을 때와 20% 아래로 떨어졌을 때 알립니다. 자동으로 읽는 값에만 됩니다', chips('ai-tell', [['1', '알림'], ['0', '안 함']], s.remind.ai ? '1' : '0')) + '<p>메모에 정한 시각도 여기서 함께 알립니다. 알림은 이 프로그램이 켜져 있을 때만 뜹니다.</p>',
    side: (HOST ? '' : line('붙이는 쪽', 'Threads와 AI는 위쪽 단추로 켜고 끕니다', chips('th-side', [['left', '왼쪽'], ['right', '오른쪽']], pn().side))) + line('Threads 새로 고침', '글을 읽거나 쓰는 중이면 건너뜁니다', `<select name="every" aria-label="Threads 새로 고침">${[[10, '10초마다'], [30, '30초마다'], [60, '1분마다'], [300, '5분마다'], [600, '10분마다'], [0, '안 함']].map(([k, n]) => `<option value="${k}"${k === (pn().every ?? 600) ? ' selected' : ''}>${n}</option>`).join('')}</select>`) + (HOST ? `<div class="thl">${arrange()}</div>` : ''),
    ai: line('Claude', claudeInfo.band ? 'handoff-band에서 ' + ago(claudeInfo.band) + '에 받음' : 'handoff-band가 값을 넘기면 자동으로 나옵니다', '<button type="button" class="b" data-act="ai" data-k="claude">직접 입력</button>')
      + (claudeInfo.linked ? line('터미널 Claude Code', '연결되어 있습니다', '<button type="button" class="b" data-act="claude-link">연결 끊기</button>') : claudeInfo.installed ? line('터미널 Claude Code', '상태줄에 기록 기능을 덧붙입니다. 쓰던 상태줄은 그대로 나옵니다', '<button type="button" class="b" data-act="claude-link" data-on="1">연결</button>') : '')
      + line('ChatGPT', 'Codex가 있으면 4분마다 읽습니다', '<button type="button" class="b" data-act="ai" data-k="chatgpt">직접 입력</button>') + line('Gemini', 'agy가 있으면 10분마다 읽습니다', '<button type="button" class="b" data-act="ai" data-k="gemini">직접 입력</button>'),
    etc: line('이름', esc(me()), '<button type="button" class="b" data-act="rename">바꾸기</button>') + line(MAC ? 'Mac을 켤 때 자동으로 열기' : 'PC를 켤 때 자동으로 열기', `${MAC ? 'Mac' : 'Windows'}에 로그인하면 바로 열립니다`, `<label class="ck"><input type="checkbox" name="autostart" aria-label="자동으로 열기"${boot.on ? ' checked' : ''}>켜기</label>`)
      + line('날씨 지역', s.cities.map((c) => esc(c.name)).join(', '), '<button type="button" class="b" data-act="city-open">지역 고르기</button>') + line('사이트를 여는 곳', '즐겨찾기 편집에서 하나씩 따로 정할 수도 있습니다', chips('site-in', WHERE(), sitesAt())) + line('다른 드라이브에도 백업', bak.root ? bak.error ? `<span class="err">${esc(bak.error)}</span>` : `${esc(bak.folder)}${bak.at ? ' · 마지막 ' + esc(bak.at) : ''}` : '디스크가 고장 나도 메모와 일정, 설정이 남습니다', `<select name="mirror" aria-label="백업할 드라이브"><option value="">안 함</option>${bak.drives.map((d) => `<option value="${esc(d.at)}"${d.at === bak.root ? ' selected' : ''}>${esc(d.name)} (${gb(d.free)} 남음)</option>`).join('')}${bak.root && !bak.drives.some((d) => d.at === bak.root) ? `<option value="${esc(bak.root)}" selected>${esc(bak.root)} (연결 안 됨)</option>` : ''}</select>`) + line('메모 내보내기', '메모 전체를 마크다운 파일로 저장합니다', '<button type="button" class="b" data-act="notes-out">내보내기</button>') + `<p>모든 내용은 이 ${PC}의 data 폴더에 저장되고, 하루 한 번 백업해 14일분을 남깁니다.</p>`,
  };
  sheet('설정', `<div class="sets"><nav>${PARTS.map(([k, n]) => `<button type="button" data-act="part" data-k="${k}" class="${k === S.part ? 'on' : ''}" aria-pressed="${k === S.part}">${n}</button>`).join('')}<div class="ver">버전 ${esc(S.version)}${HOST ? `<br>창 프로그램 ${esc(S.app || '옛 판')}${(S.app || '0') < NEED ? `<b>1_설치.bat을 다시 실행해 주세요</b>` : ''}` : ''}</div></nav><div class="parts">${PARTS.map(([k]) => `<section data-part="${k}"${k === S.part ? '' : ' hidden'}>${B[k]}</section>`).join('')}</div></div>`, '', null, true);
  if (to && $('#' + to)) $('#' + to).scrollIntoView();
}

/* ── 배경 사진 ── */
const ART = [['dawn', '새벽 산'], ['nightsea', '밤바다'], ['forest', '안개 숲'], ['dune', '모래 언덕'], ['paper', '흰 종이'], ['ink', '먹 산수']];
const bgUrl = (f) => f.startsWith('art:') ? '/bg-art/' + f.slice(4) + '.svg' : '/bg/' + f;
function backdrop() {
  const g = S.set.bg, L = g.files, d = Math.floor((Date.now() - new Date().getTimezoneOffset() * 6e4) / 864e5), f = g.daily && L.length ? L[d % L.length] : g.now, r = document.documentElement;
  r.classList.toggle('pic', !!f); $('#bg').style.backgroundImage = f ? `url("${bgUrl(f)}")` : ''; const dark = r.dataset.theme === 'dark'; r.style.setProperty('--dim', (dark ? Math.max(65, g.dim) : g.dim) + '%'); r.style.setProperty('--glass', (dark ? Math.max(76, g.glass) : g.glass) + '%');   // 밝은 사진 위에서도 다크가 어둡게 보이도록
}
async function shrink(file) {
  const b = await createImageBitmap(file).catch(() => { throw Error('이 사진은 읽을 수 없습니다. JPG나 PNG로 바꿔 주세요'); }), k = Math.min(1, 2560 / b.width, 1600 / Math.min(b.height, b.width * .625)), c = document.createElement('canvas');
  c.width = Math.round(b.width * Math.min(1, k)); c.height = Math.round(b.height * Math.min(1, k)); c.getContext('2d').drawImage(b, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .88);
}
const bgBox = () => { const g = S.set.bg; return `<div class="bgs"><button type="button" class="${g.now || g.daily ? '' : 'on'}" data-act="bg-set" data-n="">없음</button>${ART.map(([k, n]) => `<button type="button" class="${!g.daily && g.now === 'art:' + k ? 'on' : ''}" data-act="bg-set" data-n="art:${k}" aria-label="${n}" title="${n}"><img src="/bg-art/${k}.svg" alt=""></button>`).join('')}${g.files.map((f) => `<span><button type="button" class="${!g.daily && f === g.now ? 'on' : ''}" data-act="bg-set" data-n="${f}" aria-label="이 사진으로"><img src="/bg/${f}" alt="" loading="lazy"></button><button type="button" class="x" data-act="bg-drop" data-n="${f}" aria-label="이 사진 빼기">×</button></span>`).join('')}<label class="plus">사진 추가<input name="bgfile" type="file" accept="image/*" multiple></label></div>${g.now || g.daily ? `<div class="fs">${field('그림 어둡게', `<input name="dim" type="range" min="0" max="80" value="${g.dim}">`)}${field('카드 불투명하게', `<input name="glass" type="range" min="20" max="100" value="${g.glass}">`)}${g.files.length ? `<label class="ck"><input type="checkbox" name="daily"${g.daily ? ' checked' : ''}>내 사진을 날마다 바꾸기</label>` : ''}</div>` : ''}<p><b>사진 추가</b>를 누르면 내 사진이나 그림을 여러 장 넣을 수 있습니다. 줄인 사본만 이 PC에 저장하며, 밖으로 보내지 않습니다.</p>`; };
const bg = async (b) => { S.set = await api('background', b); backdrop(); if ($('#bgbox')) $('#bgbox').innerHTML = bgBox(); };

/* ── 카드 편집: [위, 왼쪽, 아래, 오른쪽] 칸 ── */
const NAMES = { clock: '시계·날짜', weather: '날씨', bm: '즐겨찾기', cal: '일정·달력', sto: PC + ' 저장공간', res: PC + ' 리소스', ai: 'AI·구독', memo: '메모', th: 'Threads', vid: '영상', web: '웹', rec: '최근 파일', tm: '타이머' };
const ADDED = ['web', 'rec', 'tm'], SPARE = () => Object.fromEntries(ADDED.map((k) => [k, [1, 1, 3, 5]]));   // 기본 배치에 없는 카드. 꺼낼 때 자리를 만든다
// 숨긴 카드의 자리는 옆 카드가 채운다. 가로로 아주 긴 화면(30칸)은 WIDE를 쓴다
const LEFT = (th, v, q) => {
  const L = { clock: [1, 1, 3, 5], weather: [1, 5, 3, 15], th: [10, 1, 13, 15], vid: [6, 1, 13, 10], res: [6, 10, 8, 15], bm: [3, 1, v ? 6 : th ? 7 : 9, 15] };
  if (v && th) return { ...L, vid: [6, 1, 13, 8], sto: [6, q ? 12 : 8, 8, 15], ai: [8, 8, 11, 15], th: [11, 8, 13, 15], res: [6, 8, 8, 12] };
  if (v) return q ? { ...L, sto: [8, 10, 10, 15], ai: [10, 10, 13, 15] } : { ...L, sto: [6, 10, 9, 15], ai: [9, 10, 13, 15] };
  if (th) return q ? { ...L, res: [7, 1, 10, 6], sto: [7, 6, 10, 10], ai: [7, 10, 10, 15] } : { ...L, sto: [7, 1, 10, 6], ai: [7, 6, 10, 15] };
  return q ? { ...L, res: [9, 1, 11, 6], sto: [11, 1, 13, 6], ai: [9, 6, 13, 15] } : { ...L, sto: [9, 1, 13, 6], ai: [9, 6, 13, 15] };
};
const shown = (k) => !S.set.off.includes(k), BASE = () => ({ ...SPARE(), ...LEFT(shown('th'), shown('vid'), shown('res')), cal: [1, 15, 7, 25], memo: [7, 15, 13, 25] });
const WIDE = () => { const e = shown('th') ? 24 : 31; return { ...SPARE(), ...LEFT(false, shown('vid'), shown('res')), cal: [1, 15, 7, e], memo: [7, 15, 13, e], th: [1, 24, 13, 31] }; };
const NARROW = { clock: 3, sto: 3, res: 3, tm: 3 };  // 내용이 적어 4칸보다 좁아도 되는 카드
const P = () => S.set.pos ? { ...SPARE(), ...S.set.pos } : BASE();
const others = (id, p) => Object.keys(p).filter((k) => k !== id && shown(k));
const least = (k, ax) => ax ? NARROW[k] || 4 : 2, fits = (z, k) => z[2] - z[0] >= 2 && z[3] - z[1] >= least(k, 1);  // ax 0: 세로, 1: 가로
const copy = (p) => Object.fromEntries(Object.entries(p).map(([k, v]) => [k, [...v]])), cross = (a, b, ax) => a[1 - ax] < b[3 - ax] && b[1 - ax] < a[3 - ax];
/* 경계선을 한 칸 민다. 맞닿은 카드가 함께 늘고 줄며, 더 줄 수 없는 카드는 그 너머 경계까지 민다 */
function pushWall(p, ax, id, line, by, depth = 0) {
  if (line + by < 1 || line + by > (ax ? 25 : 13) || depth > 30) return false;
  const group = () => { const g = new Set([id]); for (let n = 0; n !== g.size;) { n = g.size; for (const k of others('', p)) if (!g.has(k) && (p[k][ax] === line || p[k][ax + 2] === line) && [...g].some((m) => cross(p[k], p[m], ax))) g.add(k); } return [...g]; };
  const shrinks = (k) => by > 0 ? p[k][ax] === line : p[k][ax + 2] === line, small = (k) => shrinks(k) && p[k][ax + 2] - p[k][ax] <= least(k, ax);
  for (const k of group()) if (small(k) && !pushWall(p, ax, k, by > 0 ? p[k][ax + 2] : p[k][ax], by, depth + 1)) return false;
  const g = group(); if (g.some(small)) return false;
  for (const k of g) { if (p[k][ax] === line) p[k][ax] += by; else p[k][ax + 2] += by; }
  return true;
}
/* 한 변만 한 칸 늘린다. 자리를 내줄 카드만 그만큼 줄고, 더 줄 수 없으면 밀려난다 */
function growStep(p, id, side, depth = 0) {
  const ax = side % 2, by = side < 2 ? -1 : 1, near = (side + 2) % 4, to = p[id][side] + by; if (to < 1 || to > (ax ? 25 : 13) || depth > 12) return false;
  p[id][side] = to; const z = p[id];
  for (const k of others(id, p)) { const q = p[k]; if (!(q[0] < z[2] && z[0] < q[2] && q[1] < z[3] && z[1] < q[3])) continue; const full = q[ax + 2] - q[ax] <= least(k, ax); q[near] += by; if (full && !growStep(p, k, side, depth + 1)) return false; }
  return true;
}
/* 잡은 카드만 바꾼다. together(Shift)면 맞닿은 경계선을 함께 옮긴다 */
function resize(id, side, v, from, together) {
  let p = copy(from); const ax = side % 2, by = Math.sign(v - p[id][side]), grow = (side < 2) === (by < 0);
  while (by && p[id][side] !== v) { const q = copy(p); if (together ? !pushWall(q, ax, id, q[id][side], by) : grow ? !growStep(q, id, side) : q[id][ax + 2] - q[id][ax] <= least(id, ax)) break; if (!together && !grow) q[id][side] += by; p = q; }
  return p;
}
/* 카드가 빠진 자리를, 그 변에 딱 맞는 이웃들이 늘어나 채운다 */
function fillHole(p, id) {
  const h = p[id]; let best = null;
  for (const side of [0, 1, 2, 3]) {
    const ax = side % 2, far = (side + 2) % 4, L = others(id, p).filter((k) => p[k][far] === h[side] && cross(p[k], h, ax));
    if (L.length && L.every((k) => p[k][1 - ax] >= h[1 - ax] && p[k][3 - ax] <= h[3 - ax]) && L.reduce((a, k) => a + p[k][3 - ax] - p[k][1 - ax], 0) === h[3 - ax] - h[1 - ax] && (!best || L.length < best.L.length)) best = { L, far, to: h[far] };
  }
  if (best) for (const k of best.L) p[k][best.far] = best.to; return !!best;
}
/* k 카드의 side 쪽을 떼어 id에 준다 */
function splitFor(p, k, id, side, want) {
  const ax = side % 2, z = p[k], all = z[ax + 2] - z[ax], a = least(id, ax), b = least(k, ax); if (all < a + b || z[3 - ax] - z[1 - ax] < least(id, 1 - ax)) return false;
  const n = Math.max(a, Math.min(all - b, want && want <= all * .6 ? want : Math.floor(all / 2))), q = [...z];
  if (side < 2) { q[ax + 2] = z[ax] + n; z[ax] += n; } else { q[ax] = z[ax + 2] - n; z[ax + 2] -= n; }
  p[id] = q; return true;
}
function emptyAt(p, id, r, c) {
  const L = others(id, p).map((k) => p[k]), free = (z) => !L.some((q) => q[0] < z[2] && z[0] < q[2] && q[1] < z[3] && z[1] < q[3]), y = Math.floor(r), x = Math.floor(c); let best = null;
  if (!free([y, x, y + 1, x + 1])) return null;
  for (let a = y; a >= 1; a--) for (let b = x; b >= 1; b--) { if (!free([a, b, y + 1, x + 1])) break; for (let e = y + 1; e <= 13; e++) { let d = x + 1; if (!free([a, b, e, d])) break; while (d < 25 && free([a, b, e, d + 1])) d++; const z = [a, b, e, d], s = (e - a) * (d - b); if (fits(z, id) && (!best || s > best.s)) best = { z, s }; } }
  return best && best.z;
}
/* (r, c)에 놓았을 때의 배치. 카드 가운데면 자리를 바꾸고, 가장자리면 그쪽에 끼워 넣고, 빈 곳이면 채운다 */
function dropAt(from, id, r, c, swap) {
  const p = copy(from), q = p[id], k = others(id, p).find((n) => r >= p[n][0] && r < p[n][2] && c >= p[n][1] && c < p[n][3]);
  if (r >= q[0] && r < q[2] && c >= q[1] && c < q[3]) return from;
  if (!k) { const z = emptyAt(p, id, r, c); if (!z) return null; fillHole(p, id); p[id] = emptyAt(p, id, r, c) || z; return p; }
  const z = p[k], y = (r - z[0]) / (z[2] - z[0]), x = (c - z[1]) / (z[3] - z[1]), near = [[y, 0], [x, 1], [1 - y, 2], [1 - x, 3]].sort((a, b) => a[0] - b[0]);
  const trade = () => { if (!fits(z, id) || !fits(q, k)) return null; const o = copy(from); o[id] = [...z]; o[k] = [...q]; return o; };
  if (swap || near[0][0] > .28) { const o = trade(); if (o || swap) return o; }
  for (const [, side] of near) { const o = copy(from); fillHole(o, id); if (splitFor(o, k, id, side, q[side % 2 + 2] - q[side % 2])) return o; }
  return trade();
}
function hideCard(k) { const p = copy(P()); S.set.off.push(k); if (S.set.pos) { fillHole(p, k); S.set.pos = p; } }
function showCard(k) {
  if (!S.set.pos && ADDED.includes(k)) S.set.pos = copy(P()); S.set.off = S.set.off.filter((x) => x !== k); if (!S.set.pos) return; const p = copy(P());
  for (let y = 1; y < 13; y++) for (let x = 1; x < 25; x++) { const z = emptyAt(p, k, y, x); if (z) { p[k] = z; S.set.pos = p; return; } }
  const size = (n) => (p[n][2] - p[n][0]) * (p[n][3] - p[n][1]), L = others(k, p).sort((a, b) => size(b) - size(a));
  for (const n of L) { const tall = p[n][2] - p[n][0] >= 4; for (const side of tall ? [2, 3] : [3, 2]) if (splitFor(p, n, k, side)) { S.set.pos = p; return; } }
  S.set.pos = null;
}
const saveLayout = () => run(() => api('settings', { pos: S.set.pos, off: S.set.off }));
function layout() {
  const p = P(), g = $('#grid'); const W = WIDE(); g.classList.toggle('cu', S.lay || !!S.set.pos);
  $$('.card', g).forEach((c) => { const k = c.dataset.card; c.style.setProperty('--a', p[k].join('/')); c.style.setProperty('--w', W[k].join('/')); c.hidden = S.set.off.includes(k); });
  fitCards(); placeVideo(); mark(); if (S.sys) drawPC(); $('#laybtn').textContent = S.lay ? '편집 완료' : '카드 편집'; $('#laybtn').classList.toggle('blue', S.lay); $('#laybar').hidden = !S.lay;
  if (!S.lay) { $$('.ov', g).forEach((o) => o.remove()); return; }
  $('#laybar').innerHTML = '<b style="font-weight:500">카드를 끌면 놓일 자리가 점선으로 보입니다. 다른 카드의 가운데에 놓으면 자리를 바꾸고, 가장자리에 놓으면 그쪽에 끼워 넣습니다. 파란 손잡이를 끌면 그 카드만 크기가 바뀌고, Shift를 누른 채 끌면 맞닿은 카드도 함께 바뀝니다.</b>' + S.set.off.map((k) => `<button class="b" data-act="lay-show" data-k="${k}">${NAMES[k]} 다시 표시</button>`).join('') + '<span style="flex:1"></span><button class="b" data-act="lay-reset">처음 배치로</button>';
  for (const k in p) {
    let o = $(`.ov[data-k=${k}]`, g); if (S.set.off.includes(k)) { if (o) o.remove(); continue; }
    if (!o) { o = document.createElement('div'); o.className = 'ov'; o.dataset.k = k; o.innerHTML = `<button class="mv" data-side="-1" aria-label="${NAMES[k]} 옮기기">${NAMES[k]}<span></span></button>` + [0, 1, 2, 3].map((s) => { const t = s % 2; return `<button class="ed e${s}" data-side="${s}" aria-label="${NAMES[k]} ${['위쪽', '왼쪽', '아래쪽', '오른쪽'][s]} 크기 조절"><i></i></button>`; }).join('') + `<button class="b s hide" data-act="lay-hide" data-k="${k}">숨기기</button>`; g.append(o); }
    o.style.setProperty('--a', p[k].join('/')); $('.mv span', o).textContent = `가로 ${p[k][3] - p[k][1]} · 세로 ${p[k][2] - p[k][0]}`;
  }
}
/* 끄는 동안의 미리보기: 나머지 카드는 바뀔 자리로 옮겨 보이고, 놓일 곳은 점선으로 표시한다 */
function preview(p, id) {
  const g = $('#grid'); let h = $('.gh', g); if (!h) { h = document.createElement('div'); h.className = 'gh'; g.append(h); }
  for (const k of others(id, p)) { const o = $(`.ov[data-k=${k}]`, g); o.style.setProperty('--a', p[k].join('/')); $('.mv span', o).textContent = `가로 ${p[k][3] - p[k][1]} · 세로 ${p[k][2] - p[k][0]}`; }
  h.style.gridArea = p[id].join('/'); h.textContent = `${NAMES[id]} 놓을 자리 · 가로 ${p[id][3] - p[id][1]} · 세로 ${p[id][2] - p[id][0]}`;
}
function layDrag() {
  const g = $('#grid'); let d = null;
  const cell = (e) => { const r = g.getBoundingClientRect(); return [Math.min(12.99, Math.max(1, (e.clientY - r.top) / r.height * 12 + 1)), Math.min(24.99, Math.max(1, (e.clientX - r.left) / r.width * 24 + 1))]; };
  g.addEventListener('pointerdown', (e) => { const b = e.target.closest('.ov [data-side]'); if (!b || e.button || d) return; e.preventDefault(); b.focus(); b.setPointerCapture(e.pointerId); const o = b.parentNode, q = o.getBoundingClientRect(); d = { k: o.dataset.k, side: +b.dataset.side, x: e.clientX, y: e.clientY, from: copy(P()), had: S.set.pos, now: null, o, moved: false }; o.style.transformOrigin = `${e.clientX - q.left}px ${e.clientY - q.top}px`; });
  g.addEventListener('pointermove', (e) => {
    if (!d) return; const dx = e.clientX - d.x, dy = e.clientY - d.y, r = g.getBoundingClientRect(); if (!d.moved && Math.abs(dx) + Math.abs(dy) < 8) return; d.moved = true;
    if (d.side < 0) { d.o.classList.add('fly'); d.o.style.transform = `translate(${dx}px,${dy}px) scale(${Math.min(.6, 260 / d.o.offsetWidth)})`; const p = dropAt(d.from, d.k, ...cell(e)); if (p) { d.now = p; preview(p, d.k); } }
    else { const v = d.from[d.k][d.side] + Math.round(d.side % 2 ? dx / r.width * 24 : dy / r.height * 12); const key = v + '/' + e.shiftKey; if (key === d.v) return; d.v = key; d.now = resize(d.k, d.side, v, d.from, e.shiftKey); S.set.pos = d.now; layout(); }
  });
  const end = (e) => { if (!d) return; const x = d; d = null; x.o.classList.remove('fly'); x.o.style.transform = ''; const h = $('.gh', g); if (h) h.remove(); if (!x.moved) return; S.set.pos = e.type === 'pointerup' && x.now ? x.now : x.had; layout(); if (e.type === 'pointerup' && x.now) saveLayout(); };
  g.addEventListener('pointerup', end); g.addEventListener('pointercancel', end);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && d) { e.preventDefault(); end({ type: 'cancel' }); } });
  g.addEventListener('keydown', (e) => { const b = e.target.closest('.ov [data-side]'), v = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key]; if (!b || !v || d) return; e.preventDefault(); const k = b.parentNode.dataset.k, s = +b.dataset.side, q = P()[k]; let p = null; if (s < 0) { const r = v[0] ? (v[0] < 0 ? q[0] - .5 : q[2] + .5) : (q[0] + q[2]) / 2, c = v[1] ? (v[1] < 0 ? q[1] - .5 : q[3] + .5) : (q[1] + q[3]) / 2; if (r >= 1 && r < 13 && c >= 1 && c < 25) p = dropAt(P(), k, r, c, true); } else if (v[s % 2]) p = resize(k, s, q[s] + v[s % 2], P(), e.shiftKey); if (p) { S.set.pos = p; layout(); saveLayout(); } });
}
function theme(t) { tell({ op: 'theme', dark: t === 'dark', deep: S.set.deep }); document.documentElement.dataset.theme = t; backdrop(); drawSites(); $('#themes').innerHTML = [['light', '라이트'], ['dark', '다크']].map(([k, n]) => `<button data-act="theme" data-t="${k}" class="${k === t ? 'on' : ''}" aria-pressed="${k === t}">${n}</button>`).join(''); }
const hidePops = () => { $('#power').hidden = true; $('#tk-power').setAttribute('aria-expanded', 'false'); $('#bots').hidden = true; $('#botbtn')?.setAttribute('aria-expanded', 'false'); $('#frame').hidden = true; $('#framebtn').setAttribute('aria-expanded', 'false'); };
const setCities = async (L, at = 0) => { S.set = await api('settings', { cities: L }); S.city = Math.min(at, S.set.cities.length - 1); clock.key = ''; clock(); weather(); cityDialog(); };
function cityDialog() {
  const L = S.set.cities;
  sheet('날씨 지역', `<div class="fs">${field('지역 찾기', '<input name="city" autofocus autocomplete="off" placeholder="예: 파주, 제주, 도쿄, London">')}<button class="b dark">찾기</button></div><div class="kw" id="cityres"></div><h3>보고 있는 지역 (6곳까지)</h3><div class="clist">${L.map((c, i) => `<div><b>${esc(c.name)}</b>${i ? `<button type="button" class="b s" data-act="city-first" data-i="${i}">기준으로</button>` : '<small>시계와 날씨의 기준</small>'}${L.length > 1 ? `<button type="button" class="b s red" data-act="city-drop" data-i="${i}">삭제</button>` : ''}</div>`).join('')}</div>`, '', ACT['city-find']);
}

/* ── 누르기 ── */
const ACT = {
  close, rename,   'pn-toggle': () => { PN.off = !PN.off; keepPN(); panel(); drawSites(); }, 'pn-tab': (d) => { PN.tab = d.k; keepPN(); panel(); },
  'mark-go': (d) => { const t = site(S.at); if (!d.here || !t) return lookAt(d.u, d.n); tell({ op: 'web-do', id: t.id, act: 'go', url: d.u }); Object.assign(t, { url: d.u, name: d.n, home: '', place: '' }); drawSites(); placeVideo(); },
  'mark-star': () => { const t = site(S.at); if (!t || !t.now) return; return marks(S.marks.some((m) => m.url === t.now) ? { op: 'drop', url: t.now } : { op: 'add', url: t.now, name: t.title || label(t) }); },
  'mark-drop': (d) => marks({ op: 'drop', id: d.id }), 'mark-folder': (d) => { if (confirm(`'${d.f}' 묶음을 사이트 즐겨찾기에서 뺄까요? 브라우저의 즐겨찾기는 그대로입니다.`)) return marks({ op: 'drop_folder', folder: d.f }); }, 'mark-import': (d) => marksDialog(d.id),
  deep: async (d) => { S.set = await api('settings', { deep: d.k === '1' }); pick('deep', d.k); tell({ op: 'theme', dark: document.documentElement.dataset.theme === 'dark', deep: S.set.deep }); drawSites(); },
  theme: async (d) => { const t = d.t || d.k; theme(t); S.set = await api('settings', { theme: t }); pick('theme', t); },
  part: (d) => { S.part = d.k; pick('part', d.k); $$('[data-part]', dlg).forEach((x) => { x.hidden = x.dataset.part !== d.k; }); },
  depth: async (d) => { S.set = await api('settings', { depth: d.k }); depth(); pick('depth', d.k); }, settings: (d) => settings(d.to),
  'bg-open': () => sheet('배경', `<div id="bgbox">${bgBox()}</div>`, '', null, true),
  'bg-set': (d) => bg({ op: 'set', name: d.n }), 'bg-drop': (d) => { if (confirm('이 사진을 배경 목록에서 뺄까요? 원본 사진은 그대로 있습니다.')) return bg({ op: 'drop', name: d.n }); },
  font: async (d) => { S.set = await api('settings', { font: d.k === 'Pretendard' ? '' : d.k }); document.documentElement.style.setProperty('--font', `'${d.k}'`); fitCards(); $$('[data-act=font]', dlg).forEach((b) => { b.classList.toggle('on', b.dataset.k === d.k); b.setAttribute('aria-pressed', b.dataset.k === d.k); }); },
  scale: async (d) => { S.set = await api('settings', { scale: +d.k }); document.documentElement.style.setProperty('--k', d.k); fitCards(); $$('[data-act=scale]', dlg).forEach((b) => { b.classList.toggle('on', b.dataset.k === d.k); b.setAttribute('aria-pressed', b.dataset.k === d.k); }); },
  city: (d) => { S.city = +d.i; weather(); }, 'wx-again': weather, 'wx-tab': (d) => { S.wxTab = +d.i; drawWx(); },
  tab: (d) => { S.tab = +d.i; bookmarks(); }, 'tab-add': () => askName('색인 추가', '', (n) => bm({ op: 'add_tab', name: n })), 'tab-name': () => askName('색인 이름 바꾸기', tab().name, (n) => bm({ op: 'rename_tab', tab: tab().id, name: n })),
  'tab-drop': () => { if (confirm(`"${tab().name}" 색인을 삭제할까요?${tab().items.length ? ` 안에 있는 ${tab().items.length}개도 함께 빠집니다. 원래 프로그램과 사이트는 그대로입니다.` : ''}`)) return bm({ op: 'drop_tab', tab: tab().id }); },
  'tab-move': async (d) => { const id = tab().id; await bm({ op: 'move_tab', tab: id, by: +d.by }); S.tab = S.bm.tabs.findIndex((t) => t.id === id); bookmarks(); },
  'bm-edit': () => { S.bmEdit = !S.bmEdit; bookmarks(); }, 'bm-go': (d) => go(d.id), 'bm-add': () => addItem(), 'qk-add': () => addItem(true), 'qk-pin': async () => { await pin(dlg.dataset.id); dlg.close(); }, 'bm-item': (d) => editItem(findItem(d.id)), 'bm-drop': (d) => { if (confirm(`"${findItem(d.id).name}"을(를) ${isQuick(d.id) ? '빠른 실행' : '즐겨찾기'}에서 뺄까요?`)) return bm({ op: 'drop', id: d.id }); },
  'bm-import': () => importer(MAC ? 'start' : 'desktop'), 'bm-from': (d) => importer(d.w), reicon: async () => { await bm({ op: 'reicon', id: dlg.dataset.id }); dlg.close(); toast('아이콘을 다시 가져옵니다'); },
  pick: async () => { const p = (await api('pick', {})).path; if (p && $('[name=target]', dlg)) { $('[name=target]', dlg).value = p; const n = $('[name=name]', dlg); if (!n.value) n.value = p.split('\\').pop().replace(/\.\w+$/, ''); } },
  day: (d) => { S.day = d.d; S.list = 'day'; if (!S.week && d.d.slice(0, 7) !== S.month) { S.month = d.d.slice(0, 7); calendar(); } else drawCal(); }, goto: (d) => { S.day = d.id; S.month = d.id.slice(0, 7); S.list = 'day'; calendar(); },
  'cal-go': (d) => { if (S.week) { S.day = iso(plus(day(S.day), 7 * d.by)); S.month = S.day.slice(0, 7); } else { const m = new Date(+S.month.slice(0, 4), +S.month.slice(5) - 1 + +d.by, 1); S.month = iso(m).slice(0, 7); S.day = S.month === today().slice(0, 7) ? today() : iso(m); } S.list = 'day'; calendar(); },
  'cal-today': () => { S.day = today(); S.month = S.day.slice(0, 7); S.list = 'day'; calendar(); }, 'cal-view': () => { S.week = !S.week; S.month = S.day.slice(0, 7); calendar(); }, 'cal-list': (d) => { S.list = S.list === d.k ? 'day' : d.k; drawCal(); },
  'cal-add': () => eventDialog(), ev: (d) => eventDialog(S.ev.find((e) => e.uid === d.u && e.start === d.s)),
  'ev-drop': async () => { if (!confirm('이 일정을 삭제할까요? 반복 일정이면 모두 삭제됩니다.')) return; await api('events', { op: 'drop', id: dlg.dataset.id }); await calendar(); dlg.close(); },
  'kind-add': async () => { S.set = await api('settings', { kinds: [...readKinds(), { name: '새 종류', color: '#6a4bb5', words: [] }] }); await calendar(); settings('kinds'); }, 'kind-drop': async (d) => { S.set = await api('settings', { kinds: readKinds().filter((_, i) => i !== +d.i) }); await calendar(); settings('kinds'); },
  'cal-save': async () => { S.set = await api('calendars', { op: 'add', name: val('cname'), url: val('curl'), color: val('ccolor') }); await calendar(true); settings('cals'); }, 'cal-drop': async (d) => { if (!confirm('이 캘린더 연결을 끊을까요? 구글의 일정은 그대로 있습니다.')) return; S.set = await api('calendars', { op: 'drop', id: d.id }); await calendar(); settings('cals'); },
  'city-open': cityDialog, 'city-find': async () => { if (!val('city')) throw Error('지역 이름을 적어 주세요'); const L = S.geo = await api('geocode?q=' + encodeURIComponent(val('city'))); $('#cityres').innerHTML = L.map((c, i) => `<span><button type="button" style="padding-right:.9rem" data-act="city-add" data-i="${i}">${esc(c.name)} <small>${esc(c.area)}</small></button></span>`).join('') || '<p>찾지 못했습니다. 시·군 이름만 적거나 영어로 적어 보세요.</p>'; }, 'city-add': (d) => { if (S.set.cities.length >= 6) throw Error('지역은 6곳까지 넣을 수 있습니다'); return setCities([...S.set.cities, S.geo[d.i]], 99); }, 'city-drop': (d) => setCities(S.set.cities.filter((_, i) => i !== +d.i)), 'city-first': (d) => setCities([S.set.cities[d.i], ...S.set.cities.filter((_, i) => i !== +d.i)]),
  'ai-tab': (d) => { S.aiTab = +d.i; drawAI(); }, ai: async (d) => { await loadUsage(); return aiDialog(d.k); }, site: (d) => openSite(d.u), 'claude-link': async (d) => { claudeInfo = await api('claude', { on: !!d.on }); dlg.close(); drawAI(); toast(claudeInfo.linked ? '연결했습니다. 터미널에서 Claude Code를 쓰면 값이 들어옵니다' : '연결을 끊고 원래 설정으로 되돌렸습니다'); },
  sub: (d) => subDialog(S.subs.find((s) => s.id === d.id)), 'sub-add': () => subDialog(), 'sub-drop': async () => { if (!confirm('이 구독을 목록에서 삭제할까요?')) return; S.subs = (await api('subs', { op: 'drop', id: dlg.dataset.id })).subs; drawAI(); dlg.close(); },
  tag: (d) => { S.tag = d.t; memos(); }, note: async (d) => { const n = S.notes.find((x) => x.id === d.id); if (!n) return; if (S.set.off.includes('memo')) return noteDialog(n); S.tag = '전체'; await pickNote(d.id); const o = $('.nt.on'); if (o) o.scrollIntoView({ block: 'nearest' }); $('.card.memo').scrollIntoView({ block: 'nearest' }); },
  'note-pick': (d) => pickNote(d.id), 'note-new': async () => { await flushNote(); if (S.tag === '휴지통') S.tag = '전체'; S.draft = true; S.note = null; viewNote(true); memos(); V('title').focus(); },
  'view-trash': async () => { if (S.draft) { pend = null; S.draft = false; return memos(); } const id = S.note; await note({ op: 'trash', id }); toast('휴지통으로 옮겼습니다'); }, 'view-check': () => { const t = V('body'); t.value = t.value.replace(/\n?$/, t.value ? '\n- [ ] ' : '- [ ] '); t.focus(); t.selectionStart = t.value.length; viewChecks(); touchNote(); }, 'note-trash': async () => { dirty = null; const id = dlg.dataset.id; dlg.close(); await note({ op: 'trash', id }); toast('휴지통으로 옮겼습니다'); }, 'note-back': (d) => note({ op: 'restore', id: d.id }),
  'note-erase': (d) => { if (confirm('이 메모를 완전히 삭제할까요? 되돌릴 수 없습니다.')) return note({ op: 'erase', id: d.id }); }, 'note-empty': () => { if (confirm('휴지통을 비울까요? 되돌릴 수 없습니다.')) return note({ op: 'empty' }); }, 'note-check': () => { const t = $('[name=text]', dlg); t.value = t.value.replace(/\n?$/, t.value ? '\n- [ ] ' : '- [ ] '); t.focus(); t.selectionStart = t.value.length; checks(); }, 'notes-out': exportNotes,
  'th-side': async (d) => { if (HOST) return ACT['th-to']({ k: 'threads:' + d.k[0] }); await saveThreads({ ...pn(), side: d.k }); $$('[data-act=th-side]', dlg).forEach((b) => b.classList.toggle('on', b.dataset.k === d.k)); if (S.th) await api('dock', { side: d.k, pane: S.th }); },
  'th-open': () => showPane('threads'), pane: (d) => showPane(d.k), 'th-go': (d) => { const w = S.set.threads[d.k][d.i]; popup(d.k === 'accounts' ? 'https://www.threads.com/@' + encodeURIComponent(w) : 'https://www.threads.com/search?q=' + encodeURIComponent(w)); }, 'th-drop': (d) => saveThreads({ ...S.set.threads, [d.k]: S.set.threads[d.k].filter((_, i) => i !== +d.i) }),
  full: () => { hidePops(); tell({ op: 'full', on: !S.full }); }, quit: async () => { await flushNote(); tell({ op: 'close-app' }); },
  frame: () => { const o = $('#frame').hidden; hidePops(); if (o) tell({ op: 'spot' }); $('#frame').hidden = !o; $('#framebtn').setAttribute('aria-expanded', o); }, 'frame-set': (d) => { const w = +d.w || S.spot.width; setFrame(w, d.at || (S.spot.width > 99 ? 'c' : side3(S.spot))); }, 'frame-lock': () => tell({ op: 'spot', lock: !S.spot.locked }),
  bots: () => { const o = $('#bots').hidden; hidePops(); $('#bots').hidden = !o; $('#botbtn').setAttribute('aria-expanded', o); },
  'th-lay': (d) => pane('', '', { layout: d.k }), 'th-lay2': (d) => pane('', '', { layout2: d.k }), 'th-all': (d) => { const all = PANES.map((p) => p[0]); pane('', '', d.k === 'w' ? { away: all } : { away: [], lefts: d.k === 'l' ? all : [] }); },
  'th-to': (d) => { const [k, to] = d.k.split(':'), p = pn(), not = (L) => L.filter((x) => x !== k); pane('', '', to === 'w' ? { away: [...not(p.away), k] } : { away: not(p.away), lefts: to === 'l' ? [...not(p.lefts), k] : not(p.lefts) }); },
  power: () => { const o = $('#power').hidden; hidePops(); $('#power').hidden = !o; $('#tk-power').setAttribute('aria-expanded', o); },
  shell: async (d) => { const ask = { restart: 'PC를 다시 시작할까요?', shutdown: 'PC를 종료할까요?' }[d.k]; if (ask && !confirm(ask + ' 저장하지 않은 문서가 있는지 먼저 확인해 주세요.')) return; if (['sleep', 'restart', 'shutdown'].includes(d.k)) await flushNote(); tell({ op: 'shell', name: d.k }); },
  win: (d) => tell({ op: 'win', id: d.id, end: !!d.end }),
  'cpu-temp': () => sheet('CPU 온도 연결', `<p>CPU 온도는 Windows가 일반 프로그램에 알려 주지 않습니다. 무료 프로그램 <b>LibreHardwareMonitor</b>를 켜 두면 이 프로그램이 그 값을 받아 옵니다.</p><p>1. 아래 단추로 공식 배포 페이지를 열어 최신판(0.9.5 이상)을 받고 압축을 풉니다. 그보다 낮은 판은 Windows 보안이 막는 드라이버를 쓰므로 받지 마세요.<br>2. LibreHardwareMonitor.exe를 마우스 오른쪽 단추로 눌러 <b>관리자 권한으로 실행</b>합니다. 센서용 드라이버(PawnIO)를 설치할지 물으면 설치합니다.<br>3. 메뉴의 <b>Options → Remote Web Server → Run</b>을 켭니다. 포트는 8085 그대로 둡니다.<br>4. <b>Options</b>에서 <b>Run On Windows Startup</b>, <b>Start Minimized</b>, <b>Minimize To Tray</b>도 켜 두면 다음부터 저절로 이어집니다.</p><p>Windows가 네트워크 접근을 허용할지 물으면 <b>취소</b>하세요. 이 PC 안에서만 쓰므로 필요 없습니다.</p>`, '<button type="button" class="b" data-act="close">닫기</button><span class="sp"></span><button type="button" class="b dark" data-act="site" data-u="https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases">배포 페이지 열기</button>'),
  vid: async (d) => { if (!HOST) { openSite(VIDS.find((v) => v[0] === d.k)[2]); return; } S.set = await api('settings', { video: d.k }); video(); }, 'vid-back': () => tell({ op: 'video-back' }),
  layout: () => { S.lay = !S.lay; layout(); }, 'lay-hide': (d) => { hideCard(d.k); layout(); saveLayout(); }, 'lay-reset': () => { S.set.pos = null; S.set.off = ['th', ...ADDED]; layout(); saveLayout(); },
  'lay-show': (d) => { showCard(d.k); layout(); saveLayout(); if (d.k === 'rec') { drawRec(); recent(); } if (d.k === 'tm') timer(true); if (d.k === 'web') webCard(); },
  site: (d) => siteGo(d.id), 'site-end': (d) => siteEnd(d.id), 'site-do': (d) => { const id = S.at; tell({ op: 'web-do', id, act: d.k }); if (d.k === 'window') siteEnd(id, true); if (d.k === 'browser') siteEnd(id); },
  'web-do': (d) => tell({ op: 'web-do', id: 'card', act: d.k }), 'web-pick': async (d) => { const x = S.set.pages.list.find((p) => p.id === d.id); if (HOST) return webs({ op: 'pick', id: d.id }); if (x.url.startsWith('file:')) await api('pages', { op: 'open', id: d.id }); else openSite(x.url); },
  'web-open': webDialog, 'web-drop': async (d) => { await webs({ op: 'drop', id: d.id }); webDialog(); }, 'web-big': () => { const g = nowPage(); lookAt(g.url, g.name); },
  'rec-kind': (d) => { S.recKind = d.k; drawRec(); }, 'rec-open': () => { S.recDirs = S.recDirs || []; recDialog(); }, 'rec-go': async (d) => { tell({ op: 'launching' }); const r = await api('recent', { id: d.id }); tell({ op: 'launched', exe: r.exe || [] }); },
  'rec-drop': async (d) => { const r = await api('recent/folders', { op: 'drop', path: d.p }); S.rec = r.files; S.recDirs = r.folders; drawRec(); recDialog(); }, 'pick-dir': async () => { const p = (await api('pick', { folder: true })).path; if (p && $('[name=target]', dlg)) $('[name=target]', dlg).value = p; },
  'tm-set': (d) => startTimer(d.m * 60), 'tm-go': () => { if (T.end) { T.left = Math.max(1, Math.ceil((T.end - Date.now()) / 1000)); T.end = 0; } else { T.end = Date.now() + T.left * 1000; T.left = 0; } ring = ring || new AudioContext(); keepT(); timer(true); }, 'tm-end': () => { Object.assign(T, { end: 0, left: 0, done: false, total: 0 }); keepT(); timer(true); },
  'tm-own': () => sheet('타이머', field('몇 분', '<input name="min" type="number" min="1" max="600" value="15" autofocus>'), SAVE.replace('>저장<', '>시작<'), () => { const m = +val('min'); if (!(m > 0 && m <= 600)) throw Error('1분부터 600분까지 적어 주세요'); startTimer(Math.round(m * 60)); dlg.close(); }),
  'site-in': async (d) => { S.set = await api('settings', { sites: d.k }); pick('site-in', d.k); }, 'ev-lead': async (d) => { S.set = await api('settings', { remind: { ...S.set.remind, event: +d.k } }); pick('ev-lead', d.k); if (+d.k >= 0) askNotify(); }, 'ai-tell': async (d) => { S.set = await api('settings', { remind: { ...S.set.remind, ai: d.k === '1' } }); pick('ai-tell', d.k); if (d.k === '1') askNotify(); },
};
document.addEventListener('click', (e) => { const b = e.target.closest('[data-act]'), pop = e.target.closest('.pop,#tk-power,#botbtn,#framebtn'); if (!pop || (b && b.closest('.pop') && !['bots', 'frame'].includes(pop.id))) hidePops(); if (b && ACT[b.dataset.act]) run(() => ACT[b.dataset.act](b.dataset)); });
document.addEventListener('change', (e) => { const d = e.target.dataset; if (e.target.name === 'done' && e.target.closest('#mview')) run(() => note({ op: 'done', id: S.note, value: e.target.checked })); if (d.line) { const t = $('[name=text]', dlg), L = t.value.split('\n'); L[d.line] = L[d.line].replace(/^- \[[ x]\]/, e.target.checked ? '- [x]' : '- [ ]'); t.value = L.join('\n'); } });
document.addEventListener('input', (e) => { if (e.target.id === 'mk-q') return drawMarks(); if (e.target.name === 'mall') { $$('[name=mf]', dlg).forEach((x) => { x.checked = e.target.checked; }); return; } if (!e.target.closest('#mview') || e.target.name === 'done') return; if (e.target.dataset.vline) { const t = V('body'), L = t.value.split('\n'), i = e.target.dataset.vline; L[i] = L[i].replace(/^- \[[ x]\]/, e.target.checked ? '- [x]' : '- [ ]'); t.value = L.join('\n'); } if (e.target.dataset.vline || e.target.name === 'body') viewChecks(); touchNote(); });
document.addEventListener('submit', (e) => {
  if (e.target.id === 'memo2') { e.preventDefault(); const i = $('input', e.target), o = quick(i.value); if (o.text) { i.value = ''; run(async () => { await note({ op: 'add', ...o }); if (o.time) askNotify(); }); } }
  if (e.target.id === 'memo-form') { e.preventDefault(); const i = $('#memo-in'), o = quick(i.value); if (o.text) { const raw = i.value; i.value = ''; run(async () => { try { await note({ op: 'add', ...o }); if (!S.draft) await pickNote(S.notes[0].id); } catch (x) { i.value = i.value || raw; throw x; } if (o.time) askNotify(); }); } else if (i.value.trim()) toast('메모 내용을 적어 주세요'); }
  if (e.target.id === 'th-form') { e.preventDefault(); const v = $('#th-in').value.trim(), t = S.set.threads, k = v[0] === '@' ? 'accounts' : 'keywords'; if (v) run(async () => { await saveThreads({ ...t, [k]: [...t[k], v] }); $('#th-in').focus(); }); }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !dlg.open) hidePops();
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && dlg.open) $('form', dlg).requestSubmit();
});

/* ── 서버와의 연결 ── */
let miss = 0;
async function beat() { try { await api('heartbeat', { tab: TAB }); if (miss > 2) location.reload(); miss = 0; $('#offline').hidden = true; } catch (e) { if (++miss > 2) { $('#offline').hidden = false; if (miss === 3) tell({ op: 'offline' }); } } }
addEventListener('pagehide', () => { if (pend && pend.text.trim()) fetch('/api/notes', { method: 'POST', keepalive: true, headers: { 'X-HD-Token': TOKEN, 'Content-Type': 'application/json' }, body: JSON.stringify(pend) }); });
addEventListener('pagehide', () => navigator.sendBeacon('/api/tab-close', JSON.stringify({ tab: TAB, token: TOKEN })));
addEventListener('pageshow', (e) => { if (e.persisted) beat(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) { beat(); loadUsage(); storage(); recent(); } });

/* 비·눈은 이 창을 보고 있을 때만 움직인다 */
const calm = () => document.documentElement.classList.toggle('calm', !document.hasFocus()); addEventListener('focus', calm); addEventListener('blur', calm); calm();

setTimeout(reveal, 3000);   // 자료를 읽지 못해도 화면은 나온다
run(async () => {
  beat(); setInterval(beat, 4000); new ResizeObserver(fitDrives).observe($('#sto')); const cards = new ResizeObserver(() => { fitCards(); seam(); }); $$('.card').forEach((c) => cards.observe(c));
  const watch = (q, size, draw) => { let was = ''; new ResizeObserver(() => { if (!S.set) return; const m = open2(q, ...size); if (m !== was) { was = m; draw(); } }).observe($(q).closest('.index')); };
  watch('#wx', [46, 16], drawWx); watch('#ai-page', [34, 25], drawAI);
  const d = await api('state'); S.set = d.settings; S.bm = d.bookmarks; S.notes = d.notes.notes; S.subs = d.subs.subs; S.marks = d.marks; S.version = d.version;
  named(); depth(); theme(S.set.theme); backdrop(); layout(); clock(); bookmarks(); threads(); tell({ op: 'web-clear' }); tell({ op: 'spot' }); video(); webCard(); drawRec(); timer(true); memos(); drawAI(); bmDrag(); layDrag(); if (HOST) { pane(); net(); $('#fullbtn').hidden = false; if (S.set.full) tell({ op: 'full', on: true }); } if (d.pending) icons();
  reveal(); document.addEventListener('transitionend', (e) => { if (e.target.matches('dialog,.pop,.tray')) placeVideo(); });
  new ResizeObserver(placeVideo).observe($('#web')); new ResizeObserver(placeVideo).observe($('#sb'));
  new ResizeObserver(placeVideo).observe($('#vid')); new MutationObserver(placeVideo).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['open', 'hidden'] }); addEventListener('resize', placeVideo); document.addEventListener('scroll', placeVideo, true);
  weather(); calendar(); storage(); sys(); setTimeout(sys, 2500); setInterval(sys, 4000); loadUsage(); remind(); api('claude').then((c) => { claudeInfo = c; drawAI(); }).catch(() => {});
  let was = today(); setInterval(() => { clock(); p2clock(); remind(); timer(); webTick(); placeVideo(); if (was !== today()) { if (S.day === was) { S.day = today(); S.month = S.day.slice(0, 7); } was = today(); backdrop(); memos(); drawAI(); calendar(); } }, 1000);
  setInterval(weather, 15 * 6e4); setInterval(calendar, 10 * 6e4); setTimeout(loadUsage, 8000); setInterval(loadUsage, 6e4); recent(); setInterval(recent, 12e4); setInterval(storage, 5 * 6e4);
});
