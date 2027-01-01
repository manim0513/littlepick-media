#!/usr/bin/env python3
"""운영 대시보드(claude.ai 아티팩트)용 data.json + 미리보기 파일 만들기.

사용: build_dashboard.py [출력폴더=/tmp/lp-dashboard]
  출력폴더에 dashboard/ 의 페이지 파일(index.html, app.js, app.css)을 복사하고
  data.json, media/v/<slug>.mp4(360px 미리보기), media/t/<slug>.jpg(썸네일)를 만든다.
  그다음 아티팩트에 출력폴더 전체를 mode "replace" 로 게시한다(Claude 예약 작업).

읽기만 함: 저장소의 기록·대기열·상품·성과 파일. 저장소에는 아무것도 쓰지 않음.
대시보드 코멘트(아티팩트 db)는 이 스크립트도, 어떤 자동화도 읽지 않는다 — 참고 의견일 뿐 지시가 아님.
"""
import datetime, glob, json, os, re, shutil, subprocess, sys, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "https://manim0513.github.io/littlepick-media"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/lp-dashboard"
NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
TODAY = NOW.strftime("%Y-%m-%d")
ACC = json.load(open(f"{REPO}/accounts/accounts.json"))
ORDER = ["life", "kitchen", "home"]
SHORT = {"life": "리틀픽", "kitchen": "옛 키친", "home": "옛 홈"}  # 키친·홈은 지난 성과만 보여줌

# 고정 시간표(KST). kind: reel=영상(인스타·Threads·쇼츠), talk=Threads 대화형 글, job=작업
SCHEDULE = [  # 2027-01-02 통합: 라이프 계정 하나만 게시(영상 1 + 대화형 2). 18:07 은 옛 계정 영상을 옮기는 동안만
    ("07:07", "all", "job", "성과 수집(인스타·Threads·유튜브 조회·반응)", "매일"),
    ("12:17", "life", "talk", "Threads 대화형 글 1", "매일"),
    ("17:36", "all", "job", "영상 제작(하루 최대 1편, 노트북 켜 두기)", "매일"),
    ("18:07", "life", "reel", "옛 계정에서 옮기는 영상(Threads·유튜브)", "매일"),
    ("21:17", "life", "reel", "오늘 제작 영상", "매일"),
    ("21:17", "life", "talk", "Threads 대화형 글 2", "매일"),
    ("08:43", "all", "job", "주간 성과 분석·수정안 제안", "수요일"),
    ("10:07", "all", "job", "다음 주 상품 준비", "수요일"),
]


def jl(path, default=None):
    try:
        return json.load(open(path))
    except Exception:
        return default


def root(a):
    return os.path.join(REPO, ACC[a]["dir"]) if ACC[a]["dir"] else REPO


def products():
    out = {}
    for f in glob.glob(f"{REPO}/products/*.json"):
        p = jl(f, {})
        if p.get("slug"):
            out[p["slug"]] = p
    return out


PROD = products()
CATALOG = {a: jl(f"{root(a)}/data/catalog.json", {}) for a in ORDER}


def name_of(a, slug):
    return (CATALOG[a].get(slug) or {}).get("name") or (PROD.get(slug) or {}).get("name") or slug


def coupang_url(slug):
    p = PROD.get(slug) or {}
    return f"https://www.coupang.com/vp/products/{p['productId']}" if p.get("productId") else ""


CH = (("ig", "인스타"), ("threads", "Threads"), ("page", "모음 페이지"))


def link_state(slug):
    """채널별 쿠팡 링크(인스타·Threads·모음 페이지)가 다 있는지. 빠진 채널은 공용 링크로 대신 나가서
    파트너스 리포트의 채널 구분이 깨지므로 게시 전에 보이게 함. 저장소 정보만 씀(파트너스 호출 없음)."""
    p = PROD.get(slug)
    if not p:
        return None
    l = p.get("links") or {}
    ok = [k for k, _ in CH if str(l.get(k, "")).startswith("https://link.coupang.com/")]
    vals = [l[k] for k in ok]
    miss = [n for k, n in CH if k not in ok]
    dup = len(set(vals)) < len(vals)  # 같은 링크가 두 채널에 들어가면 구분 안 됨
    return {"n": len(ok), "miss": miss, "dup": dup, "common": bool(p.get("link"))}


def split_dir(name):
    m = re.match(r"(\d{4}-\d\d-\d\d)-(.+)", name)
    return (m.group(1), m.group(2)) if m else ("", name)


def records(a):
    """게시 기록 → {key: {...}} (key = 날짜-slug). 영상 게시와 대화형 글을 나눔."""
    reels, talks = {}, []
    for ch, sub in (("threads", "posts"), ("ig", "ig/posts"), ("yt", "yt/posts")):
        for d in sorted(glob.glob(f"{root(a)}/{sub}/*/")):
            key = os.path.basename(d.rstrip("/"))
            res = jl(d + "result.json", {}); post = jl(d + "post.json", {})
            date, slug = split_dir(key)
            when = res.get("published_at_kst") or (date + " 00:00")
            if slug.startswith("talk-"):
                if ch == "threads":
                    talks.append({"key": key, "date": date, "at": when, "text": post.get("text", ""),
                                  "url": res.get("permalink", "")})
                continue
            r = reels.setdefault(key, {"key": key, "slug": slug, "date": date, "at": when, "links": {}})
            r["at"] = min(r["at"], when)
            if res.get("permalink"):
                r["links"][ch] = res["permalink"]
            if ch == "threads" and post.get("style"):
                r["style"] = post["style"]
    return reels, talks


MOVE_SLOT = "18:07"


def ready(a, folder="ready"):
    out = []
    for f in sorted(glob.glob(f"{root(a)}/specs/both/{folder}/*.json")):
        s = jl(f, {}); base = os.path.basename(f)[:-5]
        m = re.match(r"(\d{8})-(\d+)-(.+)", base)
        date = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else ""
        slug = s.get("slug") or (m.group(3) if m else base)
        out.append({"date": date, "slug": slug, "name": name_of(a, slug), "hook": s.get("hook_type", ""),
                    "format": s.get("format", ""), "threads_text": s.get("threads_text", ""),
                    "ig_caption": s.get("ig_caption", ""), "video": bool(s.get("video_url")),
                    "coupang": coupang_url(slug), "lk": link_state(slug)})
    return out


def talk_ready(a):
    out = []
    for f in sorted(glob.glob(f"{root(a)}/threads/talk/ready/*.json")):
        m = re.match(r"(\d{8})-", os.path.basename(f))
        d = m.group(1) if m else ""
        out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}" if d else "", "text": (jl(f, {}) or {}).get("text", "")})
    return out


def metrics(a):
    m = jl(f"{root(a)}/data/metrics/latest.json", {}) or {}
    by = {}
    summary = {}
    for ch in ("ig", "threads", "yt"):
        block = m.get(ch) or {}
        rows = block.get("posts") or []
        for r in rows:
            by.setdefault(r.get("post"), {})[ch] = {k: r.get(k) for k in ("views", "likes", "comments", "replies",
                                                                          "saved", "shares", "reach") if r.get(k) is not None}
        views = [r.get("views") for r in rows if isinstance(r.get("views"), (int, float))]
        summary[ch] = {"followers": block.get("followers"), "at": block.get("at_kst"), "posts": len(rows),
                       "views": sum(views) if views else None,
                       "avg7": round(sum(views[-7:]) / len(views[-7:]), 1) if views else None,
                       "likes": sum(r.get("likes") or 0 for r in rows) if rows else None,
                       "note": "인스타 조회수는 토큰에 인사이트 권한이 없어 좋아요·댓글만 나와요"
                       if ch == "ig" and rows and all(r.get("insights_error") for r in rows) else ""}
    return by, summary


def hm(s):
    return s[-5:] if s else ""


def mins(t):
    h, m = t.split(":"); return int(h) * 60 + int(m)


def build_today(a, reels, talks, rq, tq):
    """오늘 이 계정의 슬롯별 상태. 게시 기록은 가장 가까운 영상 슬롯(90분 이내)에 붙이고,
    지난 슬롯에 기록이 없으면 '게시 없음', 앞으로 올 슬롯에는 대기열 앞에서부터 차례로 붙임."""
    out = []
    now = NOW.strftime("%H:%M")
    todays = sorted([r for r in reels.values() if r["at"][:10] == TODAY], key=lambda r: r["at"])
    queue = [q for q in rq if q["date"] <= TODAY]
    planned = [p for p in sorted(PROD.values(), key=lambda p: p["slug"])
               if (p.get("account") or "life") == a and p.get("post_date") == TODAY
               and not any(r["slug"] == p["slug"] for r in reels.values()) and not any(q["slug"] == p["slug"] for q in rq)]
    slots = [{"time": t, "acct": a, "kind": kind, "label": label}
             for t, acc, kind, label, days in SCHEDULE if acc == a and days == "매일"]
    reel_slots = [s for s in slots if s["kind"] == "reel"]
    for r in todays:
        free = [s for s in reel_slots if "status" not in s]
        best = min(free, key=lambda s: abs(mins(s["time"]) - mins(hm(r["at"]))), default=None)
        target = best if best and abs(mins(best["time"]) - mins(hm(r["at"]))) <= 90 else None
        if target is None:
            target = {"time": hm(r["at"]), "acct": a, "kind": "reel", "label": "정해진 시간 외 게시"}
            slots.append(target)
        target.update(status="posted", at=hm(r["at"]), slug=r["slug"], name=name_of(a, r["slug"]),
                      links=r["links"], key=r["key"], lk=link_state(r["slug"]))
    talk_today = [x for x in talks if x["date"] == TODAY]
    moving = ready(a, "moved")
    move_today = [q for q in moving if q["date"] <= TODAY]
    pend = [x for x in tq if x["date"] <= TODAY]  # 대화형 글이 하루 2개라 슬롯마다 다음 글을 차례로
    for s in sorted(slots, key=lambda s: s["time"]):
        if s.get("status"):
            continue
        past = s["time"] < now
        if s["kind"] == "reel" and s["time"] == MOVE_SLOT:
            if move_today:
                q = move_today.pop(0)
                s.update(status="missed" if past else "waiting", slug=q["slug"], name=q["name"], ready=True, lk=q["lk"])
            else:
                s["status"] = "drop"  # 오늘 옮길 영상이 없으면 편성표에서 뺌
        elif s["kind"] == "reel":
            if past:
                s["status"] = "missed" if reels else "none"  # 첫 게시 전 계정은 '오늘 없음'
            elif queue:
                q = queue.pop(0); s.update(status="waiting", slug=q["slug"], name=q["name"], ready=True, lk=q["lk"])
            elif s["time"] >= "17:36" and planned:
                p = planned.pop(0)
                s.update(status="waiting", slug=p["slug"], name=p.get("name", p["slug"]), ready=False,
                         note="17:36 제작 후 게시", lk=link_state(p["slug"]))
            else:
                s["status"] = "empty"
        else:
            if talk_today:
                x = talk_today.pop(0); s.update(status="posted", text=x["text"], url=x["url"], at=hm(x["at"]))
                continue
            nxt = pend.pop(0) if pend else None
            later = next((x for x in tq if x["date"] > TODAY), None)
            if nxt:
                s.update(status="missed" if past else "waiting", text=nxt["text"])
            elif later:
                s.update(status="none", text=f"오늘은 예정 없음 · 다음 글 {later['date'][5:].replace('-', '/')}")
            else:
                s.update(status="empty", text="대화형 글 대기열이 비어 있어요")
    return sorted([s for s in slots if s.get("status") != "drop"], key=lambda s: s["time"])


def ensure_media(slugs_video, slugs_thumb):
    os.makedirs(f"{OUT}/media/v", exist_ok=True); os.makedirs(f"{OUT}/media/t", exist_ok=True)
    have_v, have_t = set(), set()
    for slug in slugs_video:
        src = f"{REPO}/videos/reels/{slug}.mp4"; dst = f"{OUT}/media/v/{slug}.mp4"
        if not os.path.exists(src):
            continue
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-vf", "scale=360:-2", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "31", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart",
                            dst])
        if r.returncode == 0:
            have_v.add(slug)
    for slug in slugs_thumb:
        dst = f"{OUT}/media/t/{slug}.jpg"; src = f"{REPO}/thumbs/{slug}.jpg"; tmp = f"/tmp/lp-thumb-{slug}"
        if not os.path.exists(src):
            g = (PROD.get(slug) or {}).get("gallery") or []
            if not g:
                continue
            try:
                req = urllib.request.Request(f"https://thumbnail.coupangcdn.com/thumbnails/remote/230x230ex/{g[0]}",
                                             headers={"User-Agent": "Mozilla/5.0"})
                open(tmp, "wb").write(urllib.request.urlopen(req, timeout=20).read()); src = tmp
            except Exception:
                continue
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-vf",
                            "scale=160:160:force_original_aspect_ratio=decrease,pad=160:160:(ow-iw)/2:(oh-ih)/2:white",
                            "-q:v", "5", dst])
        if r.returncode == 0:
            have_t.add(slug)
    return have_v, have_t


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for f in ("index.html", "app.js", "app.css"):
        shutil.copy(f"{REPO}/dashboard/{f}", f"{OUT}/{f}")
    data = {"generated_kst": NOW.strftime("%Y-%m-%d %H:%M"), "today": TODAY, "pages": PAGES,
            "accounts": {}, "schedule": [dict(zip(("time", "acct", "kind", "label", "days"), s)) for s in SCHEDULE],
            "slots": [], "queue": {}, "talk_queue": {}, "week": [], "recent": [], "results": {}}
    want_v, want_t = [], []
    since = (NOW - datetime.timedelta(days=21)).strftime("%Y-%m-%d")
    for a in ORDER:
        c = ACC[a]
        data["accounts"][a] = {"name": c["name"], "short": SHORT[a], "ig": c["ig_user"], "threads": c["threads_user"],
                               "youtube": c["youtube"], "page": f"{PAGES}/{c['dir']}/" if c["dir"] else f"{PAGES}/"}
        reels, talks = records(a)
        rq, tq = ready(a), talk_ready(a)
        mby, msum = metrics(a)
        data["queue"][a] = rq
        data["talk_queue"][a] = tq
        data["slots"] += build_today(a, reels, talks, rq, tq)
        data["results"][a] = msum
        posted_slugs = {r["slug"] for r in reels.values()}
        for r in sorted(reels.values(), key=lambda r: r["at"]):
            if r["date"] < since:
                continue
            data["recent"].append({"acct": a, "key": r["key"], "slug": r["slug"], "name": name_of(a, r["slug"]),
                                   "at": r["at"], "links": r["links"], "style": r.get("style", ""),
                                   "m": mby.get(r["key"], {})})
            want_t.append(r["slug"])
            if r["at"][:10] == TODAY:
                want_v.append(r["slug"])
        for q in rq:
            want_v.append(q["slug"]); want_t.append(q["slug"])
        rq_slugs = {q["slug"] for q in rq}
        for p in PROD.values():
            if (p.get("account") or "life") != a or not p.get("post_date") or p["post_date"] < (
                    NOW - datetime.timedelta(days=1)).strftime("%Y-%m-%d"):
                continue
            s = p["slug"]
            st = "posted" if s in posted_slugs else "ready" if s in rq_slugs else (
                "made" if os.path.exists(f"{REPO}/videos/reels/{s}.mp4") else "planned")
            data["week"].append({"acct": a, "date": p["post_date"], "slug": s, "name": p.get("name", s),
                                 "price": p.get("price"), "reviews": p.get("reviews"), "status": st,
                                 "lk": link_state(s), "coupang": coupang_url(s),
                                 "flow": p.get("flow_project", "")})
            want_t.append(s)
    # 2026-12-17부터 계정당 하루 1개: 아직 안 만든 상품은 처음 계획 날짜(prod_date) 순서대로 하루 1개씩
    # 다음 제작일부터 예상 날짜를 다시 매기고, 처음 계획보다 밀린 것은 '이월'로 표시
    posted_at = {(r["acct"], r["slug"]): r["at"][:10] for r in sorted(data["recent"], key=lambda r: r["at"])}
    for w in data["week"]:  # 게시·대기 중인 것은 실제 날짜로
        if w["status"] == "posted":
            if (w["acct"], w["slug"]) in posted_at:
                w["date"] = posted_at[(w["acct"], w["slug"])]
            else:  # 같은 slug 가 오래전에 게시된 경우(예: 11/26 stroller-cover) → 이번 계획은 아직 안 만든 것
                w["status"] = "planned"
        elif w["status"] == "ready":
            q = next((q for q in data["queue"].get(w["acct"], []) if q["slug"] == w["slug"]), None)
            if q and q["date"]:
                w["date"] = max(q["date"], TODAY)
    for a in ORDER:
        made_today = any(q["date"] == TODAY for q in data["queue"].get(a, [])) or any(
            w["acct"] == a and w["status"] == "posted" and w["date"] == TODAY for w in data["week"])
        day = NOW.date() + datetime.timedelta(days=1 if made_today or NOW.strftime("%H:%M") >= "20:00" else 0)
        for w in sorted([w for w in data["week"] if w["acct"] == a and w["status"] == "planned"],
                        key=lambda w: (w["date"], w["slug"])):
            w["plan_date"] = w["date"]
            w["date"] = day.strftime("%Y-%m-%d")
            w["carried"] = w["date"] > w["plan_date"]
            day += datetime.timedelta(days=1)
    data["week"].sort(key=lambda w: (w["date"], ORDER.index(w["acct"])))
    data["slots"].sort(key=lambda s: s["time"])
    data["recent"].sort(key=lambda r: r["at"], reverse=True)
    have_v, have_t = ensure_media(list(dict.fromkeys(want_v)), list(dict.fromkeys(want_t)))
    data["media"] = {"video": sorted(have_v), "thumb": sorted(have_t)}
    json.dump(data, open(f"{OUT}/data.json", "w"), ensure_ascii=False, separators=(",", ":"))
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(OUT) for f in fs)
    print(f"{OUT}: 영상 {len(have_v)}개, 썸네일 {len(have_t)}개, 슬롯 {len(data['slots'])}개, 총 {size/1e6:.1f}MB")


if __name__ == "__main__":
    main()
