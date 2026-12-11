{
// ---------- 공통 ----------
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url = v => (typeof v === 'string' && v.startsWith('https://')) ? esc(v) : '';
const ORDER = ['life', 'kitchen', 'home'];
const ST = {posted: '게시됨', waiting: '대기', missed: '게시 없음', none: '오늘 없음', empty: '대기열 비어 있음', ready: '영상 완료·대기열', made: '영상 완료', planned: '제작 예정'};
const KIND = {reel: '영상 → 인스타·Threads·쇼츠', talk: 'Threads 대화형 글', job: '작업'};
const NOTE_KINDS = ['상품 선정', '영상', '운영 방향', '기타'];
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
let D = null, acct = store.get('lp-acct') || 'all';
let notes = [], seen = {}, me = null, owner = false, userApi = null, db = null, names = {}, dbState = 'loading';

function kstNow() {
  const p = new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false}).formatToParts(new Date());
  const g = t => p.find(x => x.type === t).value;
  return {date: `${g('year')}-${g('month')}-${g('day')}`, hm: `${g('hour') === '24' ? '00' : g('hour')}:${g('minute')}`};
}
const dayLabel = d => { const [y, m, dd] = d.split('-').map(Number); const w = '일월화수목금토'[new Date(y, m - 1, dd).getDay()]; return `${m}월 ${dd}일 (${w})`; };
const A = a => D.accounts[a] || {short: '전체'};
const dot = a => `<span class="dot d-${esc(a)}"></span>`;
const show = a => acct === 'all' || a === acct || a === 'all';
const thumb = slug => D.media.thumb.includes(slug) ? `<img class="thumb" alt="" loading="lazy" src="media/t/${esc(slug)}.jpg">` : `<div class="thumb"></div>`;
const badge = s => `<span class="badge b-${esc(s)}">${esc(ST[s] || s)}</span>`;
const chLinks = l => [['ig', '인스타'], ['threads', 'Threads'], ['yt', '쇼츠']].filter(([k]) => url(l?.[k])).map(([k, n]) => `<a href="${url(l[k])}" target="_blank" rel="noopener">${n} ↗</a>`).join('');
const noteBtn = (kind, ref, refName, a) => `<button class="btn" data-note="${esc(kind)}" data-ref="${esc(ref)}" data-refname="${esc(refName)}" data-acct="${esc(a)}">의견 남기기</button>`;
const fmt = n => (n === null || n === undefined) ? '–' : Number(n).toLocaleString('ko-KR');

// ---------- 머리 ----------
function head() {
  const now = kstNow();
  const slots = D.slots.filter(s => show(s.acct));
  const done = slots.filter(s => s.status === 'posted').length;
  const nxt = slots.find(s => s.status !== 'posted' && s.time >= now.hm);
  const q = ORDER.filter(show).reduce((n, a) => n + (D.queue[a] || []).length, 0);
  const wk = D.week.filter(w => show(w.acct) && w.date >= D.today);
  $('#title').textContent = `${dayLabel(D.today)} 편성`;
  $('#sub').textContent = `${nxt ? `다음: ${nxt.time} ${A(nxt.acct).short} ${nxt.name || (nxt.kind === 'talk' ? '대화형 글' : '')}` : '오늘 남은 게시 없음'} · 데이터 ${D.generated_kst} 기준`;
  const unread = notes.filter(n => !seen[n.id]).length;
  $('#kpis').innerHTML = [
    [`${done}/${slots.length}`, '오늘 게시 완료'], [q, '대기 중인 영상'], [wk.length, '앞으로 게시할 상품'], [notes.length ? unread : '–', '확인 안 한 의견']
  ].map(([b, s]) => `<div class="kpi"><b>${esc(b)}</b><span>${esc(s)}</span></div>`).join('');
  $('#filters').innerHTML = [['all', '전체'], ...ORDER.map(a => [a, A(a).short])].map(([k, n]) => `<button class="chip" data-acct-filter="${k}" aria-pressed="${acct === k}">${k === 'all' ? '' : dot(k)}${esc(n)}</button>`).join('');
  $('#ncount').textContent = unread && owner ? unread : '';
}

// ---------- 오늘 ----------
function vToday() {
  const now = kstNow(), isToday = now.date === D.today;
  const rows = D.slots.filter(s => show(s.acct));
  const jobs = D.schedule.filter(s => s.kind === 'job' && (s.days === '매일' || (s.days === '수요일' && new Date(D.today + 'T00:00:00').getDay() === 3)));
  const all = [...rows, ...jobs.map(j => ({...j, job: true}))].sort((a, b) => a.time.localeCompare(b.time));
  let nowMarked = false;
  const li = all.map(s => {
    const past = isToday && s.time < now.hm;
    let cls = past ? 'past' : '';
    if (isToday && !past && !nowMarked) { cls = 'now'; nowMarked = true; }
    if (s.job) return `<li class="slot ${cls}"><div class="t">${esc(s.time)}</div><div class="bar d-all"></div><div><div class="meta">${esc(s.days === '수요일' ? '수요일 작업' : '작업')}</div><div class="name">${esc(s.label)}</div></div></li>`;
    const a = A(s.acct);
    let body;
    if (s.kind === 'talk') {
      body = `<div class="meta">${dot(s.acct)}${esc(a.short)} · ${KIND.talk} ${badge(s.status)}${s.at ? ` ${esc(s.at)} 게시` : ''}</div>
        <div class="talk">${esc(s.text || '대기열에 글이 없어요')}</div>
        <div class="links">${url(s.url) ? `<a href="${url(s.url)}" target="_blank" rel="noopener">Threads ↗</a>` : ''}</div>`;
    } else {
      const vid = s.slug && D.media.video.includes(s.slug);
      body = `<div class="row">${s.slug ? thumb(s.slug) : ''}<div>
        <div class="meta">${dot(s.acct)}${esc(a.short)} · ${esc(s.label)} ${badge(s.status)}${s.at ? ` ${esc(s.at)} 게시` : ''}${s.note ? ` · ${esc(s.note)}` : ''}</div>
        <div class="name">${esc(s.name || '정해진 영상 없음')}</div>
        <div class="links">${chLinks(s.links)}${vid ? `<a href="#videos" data-jump="${esc(s.slug)}">영상 보기</a>` : ''}${s.slug ? noteBtn('영상', s.slug, s.name, s.acct) : ''}</div></div></div>`;
    }
    return `<li class="slot ${cls}"><div class="t">${esc(s.time)}</div><div class="bar d-${esc(s.acct)}"></div><div>${body}</div></li>`;
  }).join('');
  const stale = !isToday ? `<div class="note">데이터가 ${esc(D.generated_kst)} 기준이에요. 오늘 내용은 다음 갱신(매일 07:40·14:40·22:40) 때 바뀌어요.</div>` : '';
  return `${stale}<ul class="rundown">${li}</ul>
    <div class="note">상태는 데이터 갱신 시점 기준이에요(매일 07:40·14:40·22:40). '게시 없음'은 갱신 때 기록이 없던 것이에요. GitHub 예약은 수십 분 늦게 올라가기도 해서 다음 갱신 때 바뀔 수 있어요.</div>`;
}

// ---------- 영상 ----------
function vVideos() {
  const items = [];
  ORDER.filter(show).forEach(a => (D.queue[a] || []).forEach(q => items.push({...q, acct: a, when: `${dayLabel(q.date)} 제작분 · 게시 대기`})));
  D.recent.filter(r => show(r.acct) && r.at.slice(0, 10) === D.today).forEach(r => items.push({slug: r.slug, name: r.name, acct: r.acct, when: `오늘 ${r.at.slice(11)} 게시됨`, links: r.links}));
  const cards = items.filter(i => D.media.video.includes(i.slug)).map(i => `<article class="vcard" id="v-${esc(i.slug)}">
      <video controls playsinline preload="none" poster="${D.media.thumb.includes(i.slug) ? `media/t/${esc(i.slug)}.jpg` : ''}" src="media/v/${esc(i.slug)}.mp4"></video>
      <div class="in"><div class="meta">${dot(i.acct)}${esc(A(i.acct).short)} · ${esc(i.when)}</div><div class="name">${esc(i.name)}</div>
      ${i.hook ? `<div class="meta">첫 화면 ${esc(i.hook)} · 형식 ${esc(i.format)}</div>` : ''}
      ${i.threads_text ? `<details><summary>Threads 글 보기</summary><pre>${esc(i.threads_text)}</pre></details>` : ''}
      ${i.ig_caption ? `<details><summary>인스타 캡션 보기</summary><pre>${esc(i.ig_caption)}</pre></details>` : ''}
      <div class="links">${chLinks(i.links)}${noteBtn('영상', i.slug, i.name, i.acct)}</div></div></article>`).join('');
  return `<h2>대기 중이거나 오늘 올라간 영상</h2>${cards ? `<div class="vids">${cards}</div>` : '<div class="note">지금 대기 중인 영상이 없어요. 매일 17:36 제작 뒤에 채워져요.</div>'}
    <div class="note">미리보기는 화면용으로 작게 줄인 영상이에요. 원본 화질은 게시된 링크에서 보세요.</div>`;
}

// ---------- 주간 ----------
function vWeek() {
  const ws = D.week.filter(w => show(w.acct));
  if (!ws.length) return '<div class="note">이번 주 상품 계획이 아직 없어요. 매주 수요일 10:07에 다음 7일 치를 준비해요.</div>';
  const days = [...new Set(ws.map(w => w.date))];
  const cnt = s => ws.filter(w => w.status === s).length;
  return `<div class="note">게시됨 ${cnt('posted')} · 영상 완료 ${cnt('ready') + cnt('made')} · 제작 예정 ${cnt('planned')}. 상품 링크는 일반 쿠팡 상품 페이지라 눌러도 파트너스 클릭으로 잡히지 않아요.</div>` +
    days.map(d => `<div class="day">${esc(dayLabel(d))}${d === D.today ? '<small>오늘</small>' : ''}</div><div class="wk">` +
      ws.filter(w => w.date === d).map(w => `<div class="wi ${esc(w.acct)}">${thumb(w.slug)}<div style="flex:1">
        <div class="name" style="font-size:15px">${esc(w.name)}</div>
        <div class="meta">${esc(A(w.acct).short)} · ${w.price ? fmt(w.price) + '원' : ''}${w.reviews ? ` · 후기 ${fmt(w.reviews)}` : ''} ${badge(w.status)}</div>
        <div class="links">${url(w.coupang) ? `<a href="${url(w.coupang)}" target="_blank" rel="noopener">상품 보기 ↗</a>` : ''}${noteBtn('상품 선정', w.slug, w.name, w.acct)}</div></div></div>`).join('') + '</div>').join('');
}

// ---------- 성과 ----------
function vResults() {
  const card = a => {
    const r = D.results[a] || {}, ac = A(a);
    const row = (k, n) => { const x = r[k] || {}; return `<tr><td>${n}</td><td class="num">${fmt(x.followers)}</td><td class="num">${fmt(x.posts || null)}</td><td class="num">${k === 'ig' ? fmt(x.likes) + ' ♥' : fmt(x.views)}</td><td class="num">${k === 'ig' ? '–' : fmt(x.avg7)}</td></tr>`; };
    const at = ['ig', 'threads', 'yt'].map(k => r[k]?.at).filter(Boolean).sort().pop();
    const notes = ['ig', 'threads', 'yt'].map(k => r[k]?.note).filter(Boolean);
    return `<div class="acard ${esc(a)}"><h3>${esc(ac.name)}</h3><div class="meta">@${esc(ac.ig)} · ${esc(ac.youtube)}${at ? ` · ${esc(at)} 수집` : ' · 아직 수집 전(매일 07:07)'}</div>
      <table><thead><tr><th>채널</th><th class="num">팔로워</th><th class="num">게시물</th><th class="num">조회 합계</th><th class="num">최근 7개 평균</th></tr></thead>
      <tbody>${row('ig', '인스타')}${row('threads', 'Threads')}${row('yt', '쇼츠')}</tbody></table>
      ${notes.map(n => `<div class="meta">${esc(n)}</div>`).join('')}</div>`;
  };
  const rec = D.recent.filter(r => show(r.acct)).slice(0, 30);
  const v = r => Math.max(r.m?.threads?.views || 0, r.m?.yt?.views || 0);
  const max = Math.max(1, ...rec.map(v));
  return `<div class="acards">${ORDER.filter(show).map(card).join('')}</div>
    <h2>최근 게시물별 반응</h2>
    <table class="stack"><thead><tr><th>게시</th><th>상품</th><th class="num">인스타 ♥·댓글</th><th class="num">Threads 조회</th><th class="num">쇼츠 조회</th><th>규모</th></tr></thead><tbody>
    ${rec.map(r => `<tr><td>${dot(r.acct)}${esc(r.at.slice(5, 16))}</td><td>${esc(r.name)}</td><td class="num">${fmt(r.m?.ig?.likes)} · ${fmt(r.m?.ig?.comments)}</td><td class="num">${fmt(r.m?.threads?.views)}</td><td class="num">${fmt(r.m?.yt?.views)}</td><td><div class="hbar" style="width:${(v(r) / max * 100).toFixed(1)}%"></div></td></tr>`).join('') || '<tr><td>최근 게시물이 없어요</td></tr>'}
    </tbody></table>
    <h2>쿠팡 파트너스 실적</h2>
    <div class="note">채널별 링크(채널 아이디 lifeig·lifethreads·lifepage, kitchen…, home…)는 12월 10일 이후 새 게시물부터 들어가요. 파트너스는 API 키가 아직 없어 클릭·구매·수익은 여기 자동으로 들어오지 않아요. 파트너스 사이트 리포트에서 채널 아이디별로 확인할 수 있어요.</div>
    <div class="links"><a href="https://partners.coupang.com/#affiliate/ws/report" target="_blank" rel="noopener">파트너스 리포트 열기 ↗</a></div>`;
}

// ---------- 고정 일정 ----------
function vSchedule() {
  const rows = D.schedule.filter(s => show(s.acct)).slice().sort((a, b) => (a.days === b.days ? 0 : a.days === '매일' ? -1 : 1) || a.time.localeCompare(b.time));
  return `<ul class="sch">${rows.map(s => `<li><div class="t">${esc(s.time)}</div><div><div class="name" style="font-size:16px">${dot(s.acct)}${esc(s.acct === 'all' ? '전체' : A(s.acct).short)} · ${esc(s.label)}</div><div class="meta">${esc(s.days)} · ${esc(KIND[s.kind])}</div></div></li>`).join('')}</ul>
    <div class="note">영상 하나가 인스타 릴스·Threads·유튜브 쇼츠에 같이 올라가요. 시간은 모두 한국 시간이고, 정해진 시간보다 몇 분에서 수십 분 늦게 올라갈 수 있어요.</div>
    <h2>계정</h2><div class="acards">${ORDER.map(a => { const x = A(a); return `<div class="acard ${a}"><h3>${esc(x.name)}</h3><div class="links">
      <a href="https://www.instagram.com/${encodeURIComponent(x.ig)}/" target="_blank" rel="noopener">인스타 ↗</a><a href="https://www.threads.com/@${encodeURIComponent(x.threads)}" target="_blank" rel="noopener">Threads ↗</a><a href="https://www.youtube.com/${encodeURIComponent(x.youtube)}/shorts" target="_blank" rel="noopener">쇼츠 ↗</a><a href="${url(x.page)}" target="_blank" rel="noopener">상품 모음 ↗</a></div></div>`; }).join('')}</div>`;
}

// ---------- 의견 ----------
const GUARD = `<div class="guard"><b>참고 의견 게시판이에요.</b> 여기 남긴 의견은 저장되어 함께 보기만 하고, 자동 게시·영상 제작·상품 선정·운영 규칙에는 자동으로 반영되지 않아요. 반영할지는 운영자가 읽고 따로 결정해요.</div>`;
function vNotes() {
  let form;
  if (dbState === 'loading') form = '<div class="note">의견 게시판을 불러오는 중이에요…</div>';
  else if (dbState !== 'ok') form = '<div class="note">이 화면에서는 의견 게시판을 쓸 수 없어요. claude.ai에 로그인한 상태에서 공유받은 링크로 열어 주세요.</div>';
  else form = `<form class="cm" id="cmform"><div><label>어떤 의견인가요?</label><div class="seg" id="kindseg">${NOTE_KINDS.map((k, i) => `<button type="button" class="chip" aria-pressed="${i === 0}" data-kind="${k}">${k}</button>`).join('')}</div></div>
      <div><label for="cmref">대상(선택)</label><select id="cmref"><option value="">특정 대상 없음</option>${refOptions()}</select></div>
      <div><label for="cmtext">내용</label><textarea id="cmtext" maxlength="2000" placeholder="예) 이번 주 홈 상품은 가격대가 비슷해서 하나는 더 싼 걸로 바꾸면 좋겠어요"></textarea></div>
      <div><button class="btn primary" type="submit">의견 저장</button> <span id="cmmsg" class="meta"></span></div></form>`;
  const list = notes.map(n => `<div class="cmt ${seen[n.id] ? 'seen' : ''}"><div class="meta">${esc(names[n.by] || '공유 사용자')} · ${esc(fmtAt(n.at))} · <b>${esc(n.kind)}</b>${n.refName ? ` · ${esc(n.refName)}` : ''}${seen[n.id] ? ' · 운영자 확인함' : ''}</div>
      <div class="txt">${esc(n.text)}</div><div class="links">${owner && !seen[n.id] ? `<button class="btn" data-seen="${esc(n.id)}">확인함 표시</button>` : ''}${n.by === me ? `<button class="btn" data-del="${esc(n.id)}">지우기</button>` : ''}</div></div>`).join('');
  return GUARD + form + `<h2>남긴 의견</h2>${list || '<div class="note">아직 남긴 의견이 없어요.</div>'}`;
}
function refOptions() {
  const seenRef = new Set(), out = [];
  const add = (slug, name, a) => { if (!slug || seenRef.has(slug)) return; seenRef.add(slug); out.push(`<option value="${esc(slug)}" data-acct="${esc(a)}">${esc(A(a).short)} · ${esc(name)}</option>`); };
  ORDER.forEach(a => (D.queue[a] || []).forEach(q => add(q.slug, q.name, a)));
  D.week.forEach(w => add(w.slug, w.name, w.acct));
  D.recent.slice(0, 20).forEach(r => add(r.slug, r.name, r.acct));
  return out.join('');
}
const fmtAt = iso => { try { return new Date(iso).toLocaleString('ko-KR', {timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'}); } catch (e) { return ''; } };

function openSheet(kind, ref, refName) {
  const sh = $('#sheet');
  if (dbState !== 'ok') { location.hash = 'notes'; return; }
  sh.innerHTML = `<div class="in">${GUARD}<form class="cm" id="sheetform"><div class="meta">${esc(kind)}${refName ? ` · ${esc(refName)}` : ''}</div>
    <textarea id="shtext" maxlength="2000" placeholder="의견을 적어 주세요"></textarea>
    <div><button class="btn primary" type="submit">의견 저장</button> <button class="btn" type="button" id="shclose">닫기</button> <span id="shmsg" class="meta"></span></div></form></div>`;
  sh.hidden = false; sh.dataset.kind = kind; sh.dataset.ref = ref; sh.dataset.refname = refName;
  $('#shtext').focus();
}
async function saveNote(kind, ref, refName, text, msgEl) {
  text = text.trim();
  if (!text) { msgEl.textContent = '내용을 적어 주세요.'; return false; }
  msgEl.textContent = '저장 중…';
  try {
    await db.collection('notes').add({kind, ref: ref || '', refName: refName || '', text, by: me || '', at: new Date().toISOString()});
    msgEl.textContent = '저장했어요.'; return true;
  } catch (e) {
    msgEl.textContent = e?.code === 'invalid_argument' ? '저장 권한이 없어요. 공유 설정에서 편집 권한이 필요해요.' : e?.code === 'quota_exceeded' ? '저장 공간이 가득 찼어요.' : '저장하지 못했어요. 잠시 뒤 다시 해 주세요.';
    return false;
  }
}

// ---------- 화면 전환 ----------
const VIEWS = {today: vToday, videos: vVideos, week: vWeek, results: vResults, schedule: vSchedule, notes: vNotes};
function render() {
  if (!D) return;
  const tab = VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : 'today';
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + tab));
  head();
  const keep = tab === 'notes' && $('#cmtext') ? {t: $('#cmtext').value, r: $('#cmref').value, k: document.querySelector('#kindseg [aria-pressed=true]')?.dataset.kind} : null;
  $('#view').innerHTML = VIEWS[tab]();
  if (keep && $('#cmtext')) { $('#cmtext').value = keep.t; $('#cmref').value = keep.r; document.querySelectorAll('#kindseg .chip').forEach(c => c.setAttribute('aria-pressed', c.dataset.kind === keep.k)); }
}

document.addEventListener('click', async e => {
  const t = e.target.closest('button,a'); if (!t) return;
  if (t.dataset.acctFilter) { acct = t.dataset.acctFilter; store.set('lp-acct', acct); render(); }
  else if (t.dataset.note) openSheet(t.dataset.note, t.dataset.ref, t.dataset.refname);
  else if (t.dataset.jump) { e.preventDefault(); location.hash = 'videos'; setTimeout(() => document.getElementById('v-' + t.dataset.jump)?.scrollIntoView({behavior: 'smooth'}), 60); }
  else if (t.dataset.kind) document.querySelectorAll('#kindseg .chip').forEach(c => c.setAttribute('aria-pressed', c === t));
  else if (t.id === 'shclose') $('#sheet').hidden = true;
  else if (t.dataset.seen && owner) { t.disabled = true; try { await db.doc('reviews/' + t.dataset.seen).set({at: new Date().toISOString()}); } catch (err) { t.disabled = false; } }
  else if (t.dataset.del) { t.disabled = true; try { await db.doc('notes/' + t.dataset.del).delete(); } catch (err) { t.disabled = false; } }
});
document.addEventListener('submit', async e => {
  e.preventDefault();
  if (e.target.id === 'cmform') {
    const sel = $('#cmref'), opt = sel.selectedOptions[0];
    const ok = await saveNote(document.querySelector('#kindseg [aria-pressed=true]')?.dataset.kind || '기타', sel.value, sel.value ? opt.textContent : '', $('#cmtext').value, $('#cmmsg'));
    if (ok) $('#cmtext').value = '';
  } else if (e.target.id === 'sheetform') {
    const sh = $('#sheet');
    if (await saveNote(sh.dataset.kind, sh.dataset.ref, sh.dataset.refname, $('#shtext').value, $('#shmsg'))) setTimeout(() => { sh.hidden = true; }, 700);
  }
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#sheet').hidden = true; });
window.addEventListener('hashchange', () => { render(); window.scrollTo({top: $('#tabs').offsetTop}); });

// ---------- 새로고침(주인만) ----------
const TRIGGER = 'trig_013EDnnR3rdVLU59TSwmViVL', COOL = 5 * 60 * 1000;
let polling = null;
function refMsg(t) { $('#refmsg').textContent = t; }
function pollData(before, started) {
  clearInterval(polling);
  polling = setInterval(async () => {
    try {
      const j = await (await fetch('data.json?t=' + Date.now(), {cache: 'no-store'})).json();
      if (j.generated_kst !== before) { D = j; clearInterval(polling); $('#refbtn').disabled = false; refMsg('새 데이터로 바꿨어요.'); render(); return; }
    } catch (e) {}
    if (Date.now() - started > 8 * 60 * 1000) { clearInterval(polling); $('#refbtn').disabled = false; refMsg('아직 반영 전이에요. 잠시 뒤 대시보드를 닫았다 다시 열어 주세요.'); }
  }, 30000);
}
async function doRefresh() {
  const last = Number(store.get('lp-refresh') || 0), btn = $('#refbtn');
  if (Date.now() - last < COOL) { refMsg('방금 새로고침을 시작했어요. 1~3분 뒤 저절로 바뀌어요.'); if (!polling) pollData(D.generated_kst, last); return; }
  btn.disabled = true; refMsg('새로고침을 시작하는 중…');
  try {
    const mcp = await claude.use('mcp');
    if (!mcp) throw {code: 'not_granted'};
    await mcp.callTool('Claude Code Remote', 'fire_trigger', {trigger_id: TRIGGER});
    store.set('lp-refresh', String(Date.now()));
    refMsg('갱신을 시작했어요. 1~3분 뒤 화면이 저절로 바뀌어요.');
    pollData(D.generated_kst, Date.now());
  } catch (e) {
    btn.disabled = false;
    const c = e?.code || '';
    refMsg(c === 'server_not_connected' || c === 'needs_reauth' ? 'Claude Code 연결을 확인해 주세요(claude.ai 설정 > 커넥터).'
      : c === 'not_in_manifest' || c === 'approval_required' ? '실행 허락이 필요해요. 버튼을 한 번 더 눌러 허락해 주세요.'
      : c === 'not_granted' || c === 'capability_disabled' ? '이 화면에서는 새로고침을 쓸 수 없어요. claude.ai에서 열어 주세요.'
      : c === 'server_unavailable' || c === 'upstream_error' ? '이미 시작됐을 수 있어요. 3분쯤 기다려 보세요.'
      : '새로고침을 시작하지 못했어요. 잠시 뒤 다시 눌러 주세요.');
    $('#refmsg').textContent += ` (오류: ${c || 'unknown'}${e?.message ? ' · ' + String(e.message).slice(0, 120) : ''})`;
    try { const m = await claude.use('mcp'); const l = m && await m.listTools(); $('#refmsg').textContent += ' / 연결: ' + ((l?.servers || []).map(x => x.server + ':' + x.authStatus + ':' + (x.tools || []).map(t => t.name).join('+')).join(', ') || '없음'); } catch (er) { $('#refmsg').textContent += ' / 연결 확인 실패: ' + (er?.code || ''); }
  }
}
$('#refbtn').addEventListener('click', () => { if (D) doRefresh(); });

// ---------- 데이터 ----------
fetch('data.json', {cache: 'no-store'}).then(r => r.json()).then(j => { D = j; render(); setInterval(render, 60000); })
  .catch(() => { $('#title').textContent = '데이터를 불러오지 못했어요'; $('#sub').textContent = '잠시 뒤 새로고침해 주세요.'; });

(async () => {
  const timer = setTimeout(() => { if (dbState === 'loading') { dbState = 'off'; render(); } }, 15000);
  try {
    userApi = await claude.use('user');
    me = userApi ? await userApi.id() : null;
    owner = userApi ? !!(await userApi.isOwner()) : false;
    $('#refresh').hidden = !owner;
    db = await claude.use('db');
    if (!db) { dbState = 'off'; clearTimeout(timer); render(); return; }
    db.collection('notes').orderBy('at', 'desc').limit(300).onSnapshot(async s => {
      clearTimeout(timer); dbState = 'ok';
      notes = s.docs.map(d => ({id: d.id, ...d.data()}));
      const ids = [...new Set(notes.map(n => n.by).filter(Boolean))];
      if (userApi && ids.length) { try { const ps = await userApi.profiles(ids); ids.forEach(id => { names[id] = ps?.[id]?.name || ''; }); } catch (e) {} }
      render();
    }, () => { clearTimeout(timer); dbState = 'off'; render(); });
    db.collection('reviews').onSnapshot(s => { seen = {}; s.docs.forEach(d => { seen[d.id] = true; }); render(); }, () => {});
  } catch (e) { clearTimeout(timer); dbState = 'off'; render(); }
})();
}
