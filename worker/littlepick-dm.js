// 리틀픽 인스타 댓글 → 즉시 카드 DM (Cloudflare Workers 무료 플랜)
//
// 인스타 웹훅(comments)이 댓글을 알려주면, 그 게시물의 상품 카드를 댓글 작성자에게 바로 DM(private reply)으로 보냄.
// 게시물 → 상품 정보는 GitHub Pages 의 ig/dm_map.json 에서 읽음(scripts/build_dm_map.py 가 만듦).
//
// 배포·비밀값은 GitHub Actions(.github/workflows/deploy-worker.yml)가 넣음:
//   IG_TOKEN      (비밀) 육아(@littlepicks.life) 인스타 토큰(EAA..., graph.facebook.com 용)
//   IG_TOKEN_KITCHEN, IG_TOKEN_HOME (비밀) 키친·홈 인스타 토큰(IGAA... 면 graph.instagram.com 사용)
//
// 계정 구분: 댓글이 달린 게시물(media id)이 어느 계정의 dm_map.json 에 있는지로 정함(게시물 id 는 계정마다 다름).
//   VERIFY_TOKEN  (선택) Meta 웹훅 '확인 토큰'. 없으면 DEFAULT_VERIFY
//   APP_SECRET    (비밀, 권장) Meta 앱 시크릿: 웹훅 서명 확인용
//   DM_KV         (KV 바인딩, 권장) 같은 사람·같은 게시물 1회만 보내기 + 최근 기록
//
// 주소: GET  /webhook  → Meta 확인(hub.challenge)
//       POST /webhook  → 댓글 알림 처리
//       GET  /status → 최근 처리 기록 20개(KV 있을 때, 사용자 이름은 숨김)

const API = "https://graph.facebook.com/v23.0";
const IG_ID = "17841415991773293"; // @littlepicks.life
// Meta 웹훅 확인 토큰: 비밀이 아님(구독 확인용). 시크릿 VERIFY_TOKEN 이 있으면 그걸 씀.
const DEFAULT_VERIFY = "littlepick-dm-verify";
const PAGES = "https://manim0513.github.io/littlepick-media";
// 계정별 상품 지도와 토큰(accounts/accounts.json 과 같은 이름). 토큰이 없는 계정은 건너뜀.
const ACCOUNTS = [
  { id: "life", map: `${PAGES}/ig/dm_map.json`, token: (env) => env.IG_TOKEN, sender: IG_ID, user: "littlepicks.life" },
  { id: "kitchen", map: `${PAGES}/kitchen/ig/dm_map.json`, token: (env) => env.IG_TOKEN_KITCHEN, user: "littlepicks.kitchen" },
  { id: "home", map: `${PAGES}/home/ig/dm_map.json`, token: (env) => env.IG_TOKEN_HOME, user: "littlepicks.home" },
];
const DISCLOSURE = "쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다";
// DM 보낸 뒤 댓글에 다는 공개 답글(같은 문장 반복을 피하려고 돌려 씀). 링크·광고 문구 없음.
// 대화가 이어지는 게시물로 보이게 하고, 팔로우 안 한 사람의 DM이 '메시지 요청'에 묻히는 걸 알려 줌.
const PUBLIC_REPLIES = [
  "DM으로 링크 보내드렸어요 💌 안 보이시면 메시지 요청함도 확인해 주세요!",
  "방금 보내드렸어요! 팔로우 전이면 DM이 '요청'에 들어가 있을 수 있어요 🙂",
  "링크 DM 드렸어요 ✨ 요청함에 있을 수도 있어요!",
  "보내드렸어요 💛 혹시 안 보이면 메시지 요청함 한 번 봐 주세요",
  "DM 확인해 주세요! 요청함으로 갈 때가 있어요 📩",
];
const TEXT_MSG = (link) =>
  `댓글 남겨주셔서 감사해요! 말씀하신 제품 링크예요 👇\n${link}\n\n(${DISCLOSURE})`;

// 게시 회차 정시 실행(2026-12-18~): Cloudflare 크론(wrangler.toml [triggers])이 매시 7·17·27·37·47분에 깨우면,
// 아래 표에 있는 시각(UTC "분 시")일 때 GitHub Actions post-account.yml 을 slot 입력으로 수동 실행.
// GitHub 자체 예약은 몇 시간씩 늦고, Claude 예약은 회차마다 사용량이 커서 이렇게 바꿈.
// 비밀값 GH_DISPATCH_TOKEN: GitHub 토큰(littlepick-media 저장소 Actions 쓰기 권한만).
const SLOTS = {
  "37 23": "키친 대화형 08:37 + 토큰 점검",
  "17 0": "홈 대화형 09:17",
  "17 3": "육아 대화형 12:17",
  "47 4": "홈 영상 13:47 + 키친 대화형",
  "27 11": "키친 영상 20:27 + 홈 대화형",
  "17 12": "육아 영상·대화형 21:17",
  "7 13": "홈 영상 22:07",
};
// 댓글 모으기(2026-12-23~): auto-reply.yml 을 mode=collect 로 실행. Claude 답글 회차(10:53·16:53·23:53 KST)보다 16분 먼저.
const COLLECT_SLOTS = {
  "37 1": "댓글 모으기 10:37",
  "37 7": "댓글 모으기 16:37",
  "37 14": "댓글 모으기 23:37",
};
const GH_WORKFLOWS = "https://api.github.com/repos/manim0513/littlepick-media/actions/workflows";

async function dispatch(env, workflow, inputs, name) {
  let status = 0, body = "";
  for (let i = 0; i < 3; i++) {
    const r = await fetch(`${GH_WORKFLOWS}/${workflow}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "littlepick-scheduler",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    });
    status = r.status;
    if (status === 204) break;
    body = (await r.text()).slice(0, 200);
    await new Promise((ok) => setTimeout(ok, 5000));
  }
  if (env.DM_KV) {
    const logs = (await env.DM_KV.get("cron", "json")) || [];
    logs.unshift({ t: new Date().toISOString(), name, status, body });
    await env.DM_KV.put("cron", JSON.stringify(logs.slice(0, 30)));
  }
  return status;
}

export default {
  async scheduled(event, env, ctx) {
    if (!env.GH_DISPATCH_TOKEN) return;
    const d = new Date(event.scheduledTime);
    const key = `${d.getUTCMinutes()} ${d.getUTCHours()}`;
    if (SLOTS[key]) ctx.waitUntil(dispatch(env, "post-account.yml", { slot: `${key} * * *` }, SLOTS[key]));
    if (COLLECT_SLOTS[key]) ctx.waitUntil(dispatch(env, "auto-reply.yml", { mode: "collect" }, COLLECT_SLOTS[key]));
  },

  async fetch(req, env, ctx) {
    const verify = env.VERIFY_TOKEN || DEFAULT_VERIFY;
    const url = new URL(req.url);
    if (url.pathname === "/webhook" && req.method === "GET") {
      const q = url.searchParams;
      if (q.get("hub.mode") === "subscribe" && q.get("hub.verify_token") === verify) {
        return new Response(q.get("hub.challenge") || "", { status: 200 });
      }
      return new Response("forbidden", { status: 403 });
    }
    if (url.pathname === "/webhook" && req.method === "POST") {
      const raw = await req.text();
      if (env.APP_SECRET && !(await validSig(raw, req.headers.get("x-hub-signature-256"), env.APP_SECRET))) {
        return new Response("bad signature", { status: 401 });
      }
      let body;
      try { body = JSON.parse(raw); } catch { return new Response("bad json", { status: 400 }); }
      ctx.waitUntil(handle(body, env).catch((e) => log(env, { error: String(e) })));
      return new Response("ok", { status: 200 }); // Meta 에는 바로 200
    }
    if (url.pathname === "/status") {
      const logs = env.DM_KV ? (await env.DM_KV.get("log", "json")) || [] : [];
      const full = !!env.APP_SECRET && url.searchParams.get("key") === env.APP_SECRET.slice(0, 8);
      if (!full) logs.forEach((l) => { delete l.user; delete l.cid; }); // 공개 상태에선 사용자 정보 숨김
      const tokens = Object.fromEntries(ACCOUNTS.map((a) => [a.id, !!a.token(env)]));
      const cron = env.DM_KV ? (await env.DM_KV.get("cron", "json")) || [] : [];
      return Response.json({ ok: true, token: !!env.IG_TOKEN, tokens, app_secret: !!env.APP_SECRET, kv: !!env.DM_KV,
        scheduler: !!env.GH_DISPATCH_TOKEN, cron, log: logs });
    }
    return new Response("littlepick dm ok");
  },
};

// 두 가지 모양 모두 처리: entry[].changes[] (Facebook 로그인) / entry[].field+value (인스타 로그인)
function commentEvents(body) {
  const out = [];
  for (const e of body.entry || []) {
    const changes = e.changes || (e.field ? [{ field: e.field, value: e.value }] : []);
    for (const ch of changes) {
      if (ch.field !== "comments" || !ch.value) continue;
      const v = ch.value;
      out.push({
        owner: String(e.id || ""),
        cid: String(v.id || v.comment_id || ""),
        from: String(v.from?.id || ""),
        user: v.from?.username || "",
        media: String(v.media?.id || ""),
        text: v.text || "",
        parent: v.parent_id || null,
      });
    }
  }
  return out;
}

async function handle(body, env) {
  const events = commentEvents(body);
  if (!events.length) return;
  const maps = await loadMaps(env);
  for (const ev of events) {
    const r = { at: new Date().toISOString(), cid: ev.cid, user: ev.user, media: ev.media };
    if (!ev.cid || !ev.media) { r.skip = "no id"; await log(env, r); continue; }
    if (ev.from === IG_ID || ev.from === ev.owner || ACCOUNTS.some((a) => a.user === ev.user)) { r.skip = "own"; await log(env, r); continue; }
    const hit = maps.find((m) => m.items[ev.media]);
    if (!hit) { r.skip = "unknown media"; await log(env, r); continue; }
    const acc = hit.acc, item = hit.items[ev.media];
    r.account = acc.id;
    if (item.keyword && !norm(ev.text).includes(norm(item.keyword))) { r.skip = "keyword"; await log(env, r); continue; }
    const key = `u:${ev.media}:${ev.from || ev.user}`;
    if (env.DM_KV && (await env.DM_KV.get(key))) { r.skip = "already sent"; await log(env, r); continue; }
    if (env.DM_KV && (await env.DM_KV.get(`c:${ev.cid}`))) { r.skip = "dup event"; await log(env, r); continue; }
    if (env.DM_KV) await env.DM_KV.put(`c:${ev.cid}`, "1", { expirationTtl: 86400 * 8 });
    try {
      let kind = "card";
      let res = await send(env, acc, ev, card(item));
      if (res.error) {
        const msg = res.error.message || "";
        if (/permission|token|session/i.test(msg)) throw new Error(msg);
        kind = "text";
        res = await send(env, acc, ev, { text: TEXT_MSG(item.link) });
        if (res.error) throw new Error(res.error.message || JSON.stringify(res.error));
      }
      if (env.DM_KV) await env.DM_KV.put(key, ev.cid, { expirationTtl: 86400 * 90 });
      r.sent = kind; r.slug = item.slug;
      if (!ev.parent) r.replied = await publicReply(env, acc, ev); // 첫 댓글에만, 같은 사람·게시물 1회(위 key)
    } catch (e) {
      r.error = String(e.message || e);
    }
    await log(env, r);
  }
}

function card(item) {
  const el = {
    title: (item.name || "추천 제품").slice(0, 80),
    subtitle: DISCLOSURE.slice(0, 80),
    buttons: [{ type: "web_url", url: item.link, title: "바로가기" }],
  };
  if (item.image) el.image_url = item.image;
  return { attachment: { type: "template", payload: { template_type: "generic", elements: [el] } } };
}

async function send(env, acc, ev, message) {
  const token = acc.token(env);
  // 인스타 로그인 토큰(IGAA...)은 graph.instagram.com, 페이스북 로그인 토큰(EAA...)은 graph.facebook.com
  const api = token.startsWith("IG") ? "https://graph.instagram.com/v23.0" : API;
  const sender = acc.sender || ev.owner || "me";
  const r = await fetch(`${api}/${sender}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ recipient: { comment_id: ev.cid }, message }),
  });
  return r.json().catch(() => ({ error: { message: `HTTP ${r.status}` } }));
}

async function publicReply(env, acc, ev) {
  try {
    const token = acc.token(env);
    const api = token.startsWith("IG") ? "https://graph.instagram.com/v23.0" : API;
    let h = 0;
    for (const ch of ev.cid) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    const message = PUBLIC_REPLIES[h % PUBLIC_REPLIES.length];
    const r = await fetch(`${api}/${ev.cid}/replies`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ message }),
    });
    const j = await r.json().catch(() => ({}));
    return j.id ? "ok" : `fail: ${j.error?.message || r.status}`;
  } catch (e) {
    return `fail: ${e.message || e}`;
  }
}

async function loadMaps(env) {
  const live = ACCOUNTS.filter((a) => a.token(env));
  return Promise.all(live.map(async (acc) => {
    try {
      const r = await fetch(acc.map, { cf: { cacheTtl: 60, cacheEverything: true } });
      return { acc, items: r.ok ? await r.json() : {} };
    } catch { return { acc, items: {} }; }
  }));
}

async function validSig(raw, header, secret) {
  if (!header || !header.startsWith("sha256=")) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(raw));
  const hex = [...new Uint8Array(mac)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const got = header.slice(7);
  if (got.length !== hex.length) return false;
  let diff = 0;
  for (let i = 0; i < hex.length; i++) diff |= hex.charCodeAt(i) ^ got.charCodeAt(i);
  return diff === 0;
}

function norm(s) { return String(s || "").replace(/\s+/g, "").toLowerCase(); }

async function log(env, r) {
  if (!env.DM_KV) return;
  const logs = (await env.DM_KV.get("log", "json")) || [];
  logs.unshift(r);
  await env.DM_KV.put("log", JSON.stringify(logs.slice(0, 20)));
}
