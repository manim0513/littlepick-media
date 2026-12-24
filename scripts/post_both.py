#!/usr/bin/env python3
"""규칙: docs/RULEBOOK.md
같은 영상 하나를 인스타 릴스 + Threads (+ 유튜브 쇼츠) 에 함께 게시하고 기록까지 정리.

사용: post_both.py specs/both/<slug>.json [--account life|kitchen|home] [--only ig|threads|yt] [--dry-run]
계정: accounts/accounts.json (기본 life). kitchen·home 은 기록·모음 페이지가 kitchen/, home/ 폴더에 따로 쌓임.
  토큰이 없는 곳(클라우드 세션)에서 kitchen·home 을 실행하면 바로 게시하지 않고 <계정>/outbox/ 에 넣음 →
  main 에 push 하면 GitHub Actions(post-account.yml)가 계정별 GitHub 시크릿으로 게시·기록·push.
유튜브: 토큰(환경 변수 YT_*)이 있으면 바로, 없으면 yt/queue/ 에 넣고 main push 때 GitHub Actions
(.github/workflows/yt-upload.yml, 시크릿 YT_CREDENTIALS)가 업로드. spec 에 "skip_yt": true 면 빼기. "skip_threads": true 면 Threads 빼기(특정 영상만 Threads 에서 뺄 때).
spec 예:
{
 "slug": "sleep-vest",
 "video_url": "https://manim0513.github.io/littlepick-media/videos/reels/sleep-vest.mp4",
 "coupang_link": "https://link.coupang.com/a/...",
 "style": "A",
 "ig_caption": "링크 필요하시면 댓글 하나만 남겨주세요 💛\n👉 프로필 링크에서 {no}번\n...",
 "threads_text": "...반말 본문, 링크 없이...",
 "threads_reply": "이 포스팅은 쿠팡 파트너스 활동의 일환으로,\n이에 따른 일정액의 수수료를 제공받습니다.\n{link}",
 "yt_title": "(선택) 쇼츠 제목 100자 이내. 없으면 인스타 캡션 훅 줄 + #Shorts",
 "yt_description": "(선택) 없으면 훅 + ✔3줄 + '채널 프로필 링크 → 상품 모음 {no}번' + 해시태그"
}
- {no}: data/catalog.json 의 상품 번호(없으면 새 번호를 미리 붙임), {link}: coupang_link.
- 채널별 링크(scripts/coupang_links.py): products/<slug>.json 에 "links"(ig·threads·page)가 있으면
  catalog 에 복사하고 Threads 댓글엔 threads 링크, 인스타 DM 엔 ig 링크, 모음 페이지엔 page 링크를 씀.
  spec 의 coupang_link 는 계속 공용 link(catalog "link") 그대로 → 대기열 형식은 안 바뀜.
- 영상은 main 의 GitHub Pages 주소여야 함(브랜치 raw 주소는 브랜치가 지워지면 끊김).
- 이미 같은 날짜·slug 로 게시된 쪽은 건너뜀(중복 게시 방지).
- 게시 후: ig/posts·posts 기록, ig/dm_map.json(즉시 DM 서버용), index.html(모음 페이지) 갱신,
  옛 Threads 대기열(queue/)에 같은 상품이 있으면 지움(나중에 같은 상품 중복 게시 방지), git add.
  → 그다음 main 에 push 해야 즉시 DM 서버와 모음 페이지에 반영됨.
"""
import datetime, glob, json, os, re, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import accounts
import coupang_links as cl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 저장소 맨 위(영상·상품 공용)
A = accounts.get()  # main() 에서 --account 로 다시 정함
AD = "이 포스팅은 쿠팡 파트너스 활동의 일환으로,\n이에 따른 일정액의 수수료를 제공받습니다.\n{link}"


# 규칙 원문: docs/RULEBOOK.md (여기 검사와 룰북을 같이 고칠 것)
STYLE_LEN = {"A": (210, 270), "B": (150, 240), "C": (150, 240), "E": (150, 240)}
FAKE_USE = r"써봤|써보니|써 보니|써봤는데|내돈내산|우리 아기|우리 애|우리 딸|우리 아들|우리 집 애|직접 사서|저는 이거|제가 써|하나만 끼고|매일 쓰는"
DATE_MARK = r"기준\)|\(\s*\d{1,2}\s*/\s*\d{1,2}|오늘 기준"
AD_WORDS = r"파트너스|광고|협찬|수수료|제공받"
LINK_RE = r"https://link\.coupang\.com/a/[A-Za-z0-9]+"  # 쿠팡 파트너스 단축 링크(내 계정에서 만든 것)


def check_link(slug, link, no, ig_caption):
    """수익 집계 보호: 파트너스 단축 링크 형식, catalog 링크와 일치, 캡션 번호와 모음 페이지 번호 일치."""
    err = []
    if not re.fullmatch(LINK_RE, link or ""):
        err.append(f"coupang_link 가 파트너스 단축 링크(link.coupang.com/a/...)가 아니에요: {link}")
    cat = json.load(open(f"{A['root']}/data/catalog.json")).get(slug, {})
    if cat.get("link") and cat["link"] != link:
        err.append(f"coupang_link 가 data/catalog.json 의 {slug} 링크와 달라요(모음 페이지·DM 링크가 어긋나요)")
    nums = re.findall(r"프로필 링크에서 (\d+)번", ig_caption)
    if any(int(n) != no for n in nums):
        err.append(f"인스타 캡션 번호({', '.join(nums)}번)가 모음 페이지 번호({no}번)와 달라요")
    return err


def recent_threads(n):
    """최근 Threads 게시글(post.json) n개, 오래된 것 → 최근 순."""
    def when(f):
        # 같은 날짜 안에서는 폴더 이름(slug 알파벳) 순서가 게시 순서와 달라서, 실제 게시 시각으로 정렬
        r = os.path.join(os.path.dirname(f), "result.json")
        try:
            d = json.load(open(r))
            t = d.get("published_at_kst") or d.get("threads", {}).get("published_at_kst") or ""
        except Exception:
            t = ""
        return (t or os.path.basename(os.path.dirname(f))[:10], f)
    files = sorted(glob.glob(f"{A['root']}/posts/*/post.json"), key=when)[-n:]
    return [json.load(open(f)) for f in files]


# 공유·저장 유도 한 줄(룰북 6장): 모르는 사람에게 퍼질 때 '보내기(DM 공유)'가 가장 큰 신호라
# 캡션 마지막 댓글 유도 바로 위에 넣음. spec 캡션에 이미 보내기·공유·저장 문장이 있으면 그대로 둠.
SHARE_LINES = {
    "A": ["📩 같은 고민 있는 분께 보내 주세요", "💌 필요한 친구한테 슬쩍 보내 주세요", "👫 같이 고민하는 분께 공유해 주세요"],
    "B": ["📌 나중에 보려면 저장해 두세요", "🔖 저장해 두고 필요할 때 꺼내 보세요"],
    "F": ["📩 이런 거 좋아하는 친구에게 보내 주세요", "👀 보자마자 떠오른 친구에게 보내 주세요"],  # 호기심형
    "C": ["📩 고르는 중인 분께 공유해 주세요", "💬 고민 중인 친구한테 보내 주세요"],
}


def add_share_line(caption, fmt, slug):
    lines = caption.rstrip().split("\n")
    if any(re.search(r"보내 ?주|공유|저장", ln) for ln in lines):
        return caption
    idx = [i for i, ln in enumerate(lines) if ln.strip() and not ln.lstrip().startswith("#")]
    if not idx:
        return caption
    opts = SHARE_LINES.get(fmt or "A", SHARE_LINES["A"])
    pick = opts[sum(map(ord, slug)) % len(opts)]
    lines.insert(idx[-1], pick)
    return "\n".join(lines)


RESULT_CLAIM = r"닦여|닦이|닦으면|지워|때.{0,6}(빠지|빠져|벗겨|하얗)|얼룩.{0,8}(빠지|빠져|없어|사라)|하얗게|새것처럼"


def check_result(spec, caption, text):
    """'닦여요·지워져요' 같은 결과를 말하면 영상에 그 결과가 보였다는 확인 기록(result_check)이 있어야 함(룰북 3-1장)."""
    m = re.search(RESULT_CLAIM, f"{caption}\n{text}")
    if m and len(str(spec.get("result_check") or "").strip()) < 10:
        return [f"글에 결과 표현('{m.group(0)}')이 있는데 result_check 기록이 없어요. 완성 영상에서 전→중간→후가 실제로 보이는지 "
                "확인해 적고(예: '3.0초 낙서 있음 → 4.5초 절반 → 6.0초 깨끗'), 안 보이면 장면을 고치거나 그 표현을 빼세요"]
    return []


def check_rules(ig_caption, th_text, th_reply, link, style=None, only=None):
    """docs/RULEBOOK.md 의 자동 검사 규칙. 어기면 게시하지 않고 멈춤."""
    err = []
    if only != "ig":
        # Threads: 반말, 본문에 링크·광고 언급·기준 날짜 금지, 써본 척 금지, 형식·길이, 링크는 댓글 1번
        if re.search(r"https?://|link\.coupang", th_text):
            err.append("Threads 본문에 링크가 있어요(댓글에만)")
        if re.search(AD_WORDS, th_text):
            err.append("Threads 본문에 광고·파트너스 언급이 있어요")
        if re.search(DATE_MARK, th_text):
            err.append("Threads 본문에 기준 날짜 표기가 있어요")
        ends = [re.sub(r"[^가-힣]+$", "", ln) for ln in th_text.splitlines()]
        if any(e.endswith(("요", "니다")) for e in ends if e):
            err.append("Threads 본문에 존댓말 문장 끝이 있어요(반말로)")
        if re.search(FAKE_USE, th_text):
            err.append("Threads 본문이 써본 척/아기 키우는 척처럼 보여요")
        if style not in STYLE_LEN:
            err.append(f"Threads 형식(style)이 A/B/C/E 중 하나여야 해요(지금 {style})")
        else:
            lo, hi = STYLE_LEN[style]
            if not lo <= len(th_text) <= hi:
                err.append(f"Threads {style}형 길이 {len(th_text)}자(범위 {lo}~{hi}자)")
            if style in [p.get("style") for p in recent_threads(3) if p.get("text") != th_text][-2:]:  # 실패 후 재시도 때 자기 기록 제외
                err.append(f"Threads 직전 2개 글에 {style}형이 있어요(다른 형식으로)")
        if "1위" in th_text and any("1위" in p.get("text", "") for p in [q for q in recent_threads(4) if q.get("text") != th_text][-3:]):
            err.append("Threads '랭킹 1위'가 직전 3개 글에 이미 있어요(4개 중 1개 이하)")
        if th_reply.count(link) != 1 or len(re.findall(r"https?://", th_reply)) != 1:
            err.append("Threads 댓글에 쿠팡 링크가 정확히 1번 있어야 해요")
        if "파트너스" not in th_reply:
            err.append("Threads 댓글에 대가성 문구가 없어요")
    if only != "threads":
        # 인스타: 존댓말, 첫 2줄 댓글 유도+N번, ✔ 3줄, 끝 해시태그 3~6개, 대가성·링크는 캡션 밖(DM 카드)
        lines = [ln for ln in ig_caption.strip().splitlines() if ln.strip()]
        head = "\n".join(lines[:2])
        if "댓글" not in head:
            err.append("인스타 캡션 첫 줄이 댓글 유도가 아니에요")
        if "{no}" in ig_caption or not re.search(r"프로필 링크에서 \d+번", head):
            err.append("인스타 캡션 첫 2줄에 '프로필 링크에서 N번'이 없어요")
        if ig_caption.count("✔") != 3:
            err.append(f"인스타 캡션 ✔ 체크리스트가 3줄이 아니에요({ig_caption.count('✔')}줄)")
        body = [ln for ln in lines if not ln.lstrip().startswith("#")]
        if not body or "댓글" not in body[-1]:
            err.append("인스타 캡션 마지막(해시태그 앞) 줄이 댓글 유도가 아니에요")
        tags = re.findall(r"#\S+", ig_caption)
        if not (3 <= len(tags) <= 6) or not lines[-1].lstrip().startswith("#"):
            err.append(f"인스타 해시태그는 맨 끝에 3~6개예요(지금 {len(tags)}개)")
        if re.search(AD_WORDS, ig_caption):
            err.append("인스타 캡션에 대가성·광고 문구가 있어요(DM 카드에만)")
        if re.search(r"https?://|link\.coupang", ig_caption):
            err.append("인스타 캡션에 링크가 있어요(눌리지 않아요, DM으로)")
        if re.search(DATE_MARK, ig_caption):
            err.append("인스타 캡션에 기준 날짜 표기가 있어요")
        if re.search(FAKE_USE, ig_caption):
            err.append("인스타 캡션이 써본 척/아기 키우는 척처럼 보여요")
        if not re.search(r"(요|니다)", ig_caption):
            err.append("인스타 캡션이 존댓말이 아닌 것 같아요")
    return err


def yt_from_ig(caption, no, spec):
    """유튜브 쇼츠 제목·설명. 쇼츠는 설명·댓글 링크가 안 눌려서 링크 대신 프로필 모음 페이지 번호로 안내."""
    lines = [ln.strip() for ln in caption.strip().splitlines() if ln.strip()]
    body = [ln for ln in lines[2:] if not ln.startswith("#")]
    hook = body[0] if body else lines[0]
    title = spec.get("yt_title") or f"{hook} #Shorts"
    checks = [ln for ln in lines if ln.startswith("✔")]
    tags = [t for t in re.findall(r"#(\S+)", lines[-1])] if lines[-1].startswith("#") else []
    desc = spec.get("yt_description") or "\n".join(
        [hook, ""] + checks + ["", f"👉 상품 정보는 채널 프로필 링크 → 상품 모음 {no}번", "",
                               " ".join(["#Shorts"] + [f"#{t}" for t in tags])])
    return title.replace("{no}", str(no)), desc.replace("{no}", str(no)), tags


def yt_video(url):
    """쇼츠 전용 파일(videos/reels/<slug>-yt.mp4, 끝 2초 '상품 모음 N번' 자막, scripts/make_yt_end.py)이
    저장소에 있으면 유튜브에는 그 파일을 씀. 없으면 공용 영상."""
    m = re.search(r"(videos/reels/[^/]+)\.mp4$", url)
    if m and os.path.exists(os.path.join(ROOT, m.group(1) + "-yt.mp4")):
        return url[:-4] + "-yt.mp4"
    return url


def yt_comment(text, no):
    """쇼츠 링크 댓글: 첫 줄은 '👉 프로필 링크 → 상품 모음 N번'(쇼츠 댓글 링크는 안 눌림), 아래는 대가성 문구 + 링크."""
    return f"{YT_FIRST.format(no=no)}\n\n{text}"


YT_FIRST = "👉 프로필 링크 → 상품 모음 {no}번"


def check_yt(title, desc):
    """docs/RULEBOOK.md 5장 유튜브 쇼츠 규칙."""
    err = []
    if len(title) > 100:
        err.append(f"유튜브 제목이 100자를 넘어요({len(title)}자)")
    for name, t in (("제목", title), ("설명", desc)):
        if re.search(r"https?://|link\.coupang", t):
            err.append(f"유튜브 {name}에 링크가 있어요(쇼츠는 안 눌림, 프로필 모음 페이지 번호로)")
        if re.search(DATE_MARK, t):
            err.append(f"유튜브 {name}에 기준 날짜 표기가 있어요")
        if re.search(FAKE_USE, t):
            err.append(f"유튜브 {name}이 써본 척처럼 보여요")
    if re.search(AD_WORDS, title):
        err.append("유튜브 제목에 광고·파트너스 언급이 있어요(유료 광고 표시는 자동으로 켜져요)")
    return err


def check_video(url):
    """영상 주소가 열리는지. 클라우드 세션 프록시가 github.io 를 막으면(403 등) main 에 파일이 있는지로 대신 확인."""
    try:
        code = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30).status
        if code == 200:
            return
    except Exception as e:
        code = getattr(e, "code", str(e))
    rel = url.split("/littlepick-media/", 1)[-1]
    subprocess.run(["git", "-C", ROOT, "fetch", "-q", "origin", "main"], check=False)
    if subprocess.run(["git", "-C", ROOT, "cat-file", "-e", f"origin/main:{rel}"]).returncode == 0:
        return  # main 에 있으면 Pages 에서 곧 열림
    sys.exit(f"영상 주소가 열리지 않고 main 에도 없어요({code}): {url}")


def catalog_no(slug, save=True):
    path = f"{A['root']}/data/catalog.json"
    cat = json.load(open(path))
    if slug not in cat:
        sys.exit(f"{A['rel']}data/catalog.json 에 {slug} 가 없어요(name, desc, link 를 먼저 넣어 주세요)")
    if not cat[slug].get("no"):
        cat[slug]["no"] = max([c.get("no", 0) for c in cat.values()] + [0]) + 1
        if save:
            json.dump(cat, open(path, "w"), ensure_ascii=False, indent=1)
    return cat[slug]["no"]


def catalog_entry(slug, save=True):
    """catalog 상품 한 개. products/<slug>.json 에 채널별 링크가 생겼으면 catalog 에도 복사."""
    path = f"{A['root']}/data/catalog.json"
    cat = json.load(open(path))
    if cl.sync_catalog(cat[slug], slug) and save:
        json.dump(cat, open(path, "w"), ensure_ascii=False, indent=1)
    return cat[slug]


BASE = {"ig": "ig/posts", "threads": "posts", "yt": "yt/posts"}


def posted(kind, slug):
    base = f"{A['root']}/{BASE[kind]}"
    # 날짜 바로 뒤가 slug 인 폴더만(예: kids-padding-boots 가 padding-boots 로 잡히지 않게)
    pat = re.compile(r"^\d{4}-\d{2}-\d{2}-" + re.escape(slug) + "$")
    return sorted(p for p in glob.glob(f"{base}/*-{slug}/result.json")
                  if pat.match(os.path.basename(os.path.dirname(p))))


def record(kind, slug, post, res, kst):
    base = f"{A['root']}/{BASE[kind]}"
    d = f"{base}/{kst:%Y-%m-%d}-{slug}"
    os.makedirs(d, exist_ok=True)
    json.dump(post, open(f"{d}/post.json", "w"), ensure_ascii=False, indent=1)
    res["published_at_kst"] = f"{kst:%Y-%m-%d %H:%M}"
    json.dump(res, open(f"{d}/result.json", "w"), ensure_ascii=False, indent=1)


def main():
    global A
    args = sys.argv[1:]
    A = accounts.from_args(args)
    only = args[args.index("--only") + 1] if "--only" in args else None
    dry = "--dry-run" in args
    spec = json.load(open(args[0]))
    slug, url, link = spec["slug"], spec["video_url"], spec["coupang_link"]
    if "raw.githubusercontent.com" in url or "/claude/" in url:
        sys.exit("video_url 이 브랜치 주소예요. 영상을 main 에 올리고 Pages 주소를 쓰세요.")
    if not dry:
        check_video(url)
    no = catalog_no(slug, save=not dry)
    entry = catalog_entry(slug, save=not dry)  # products/<slug>.json 의 채널별 링크(links)도 여기로 복사
    ig_link, th_link, yt_link = (cl.link_for(entry, ch) or link for ch in ("ig", "threads", "yt"))
    fill = lambda s, ln=link: s.replace("{no}", str(no)).replace("{link}", ln)
    ig_post = {"caption": add_share_line(fill(spec["ig_caption"]), spec.get("format"), slug), "video_url": url, "share_to_feed": True,
               "coupang_link": ig_link}
    reply = (spec.get("threads_reply") or AD).replace(link, "{link}")  # 공용 링크를 적어 둔 spec 도 채널 링크로
    th_post = {"text": fill(spec.get("threads_text", "")), "video_url": url,
               "reply": fill(reply, th_link), "topic": A["topic"]}
    if spec.get("style"):
        th_post["style"] = spec["style"]  # docs/RULEBOOK.md 형식 순환 기록
    err = check_rules(ig_post["caption"], th_post["text"], th_post["reply"], th_link,
                      spec.get("style"), "ig" if (spec.get("skip_threads") and not only) else only)
    err += check_result(spec, ig_post["caption"], th_post["text"])
    err += check_link(slug, link, no, ig_post["caption"]) + cl.check(entry, slug)
    use_yt = only in (None, "yt") and not spec.get("skip_yt")  # 유튜브는 기본 포함
    if use_yt:
        title, desc, tags = yt_from_ig(ig_post["caption"], no, spec)
        yt_post = {"title": title, "description": desc, "tags": list(dict.fromkeys(tags + A["tags"])),
                   "video_url": yt_video(url), "privacy": spec.get("yt_privacy", "public"),
                   "comment": yt_comment(fill(reply, yt_link), no), "coupang_link": yt_link}
        err = (err if only != "yt" else []) + check_yt(title, desc)
    if err:
        sys.exit("규칙 위반으로 멈춰요:\n- " + "\n- ".join(err))
    out = {"slug": slug, "no": no}
    kst = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    out["account"] = A["id"]
    if dry:
        out.update(ig=ig_post, threads=th_post, **({"yt": yt_post} if use_yt else {}))
        if use_yt and not yt_post["video_url"].endswith("-yt.mp4"):
            out["yt_warning"] = "쇼츠 전용 파일(-yt.mp4)이 없어 대가성 표시가 빠져요: scripts/make_yt_end.py 를 먼저 실행하세요"
        print(json.dumps(out, ensure_ascii=False, indent=1)); return
    if A["secret"] and not (os.environ.get("THREADS_TOKEN") or os.environ.get("IG_TOKEN")):
        # 토큰이 없는 곳: 게시 요청만 남기고, main push 때 Actions 가 계정 시크릿으로 게시
        box = f"{A['root']}/outbox/{kst:%Y-%m-%d-%H%M}-{slug}.json"
        os.makedirs(os.path.dirname(box), exist_ok=True)
        spec_rel = os.path.relpath(os.path.abspath(args[0]), ROOT)
        json.dump({"spec": spec_rel, "only": only}, open(box, "w"), ensure_ascii=False, indent=1)
        subprocess.run(["git", "-C", ROOT, "add", box, spec_rel, f"{A['rel']}data"], check=False)
        out["outbox"] = f"{os.path.relpath(box, ROOT)}: main 에 push 하면 Actions 가 {A['id']} 계정으로 게시"
        print(json.dumps(out, ensure_ascii=False)); return
    if only in (None, "ig"):
        if posted("ig", slug):
            out["ig"] = "이미 게시됨(건너뜀)"
        else:
            import ig_post as ig
            res = ig.run(ig_post); record("ig", slug, ig_post, res, kst); out["ig"] = res
    if only in (None, "threads") and spec.get("skip_threads") and not only:
        out["threads"] = "spec skip_threads(건너뜀)"
    elif only in (None, "threads"):
        today = [p for p in posted("threads", slug) if f"/{kst:%Y-%m-%d}-" in p]
        if today:
            out["threads"] = "오늘 이미 게시됨(건너뜀)"
        else:
            import threads_post as tp
            res = tp.run(th_post); record("threads", slug, th_post, res, kst); out["threads"] = res
    if use_yt:
        import yt_post as yt
        qfile = f"{A['root']}/yt/queue/{kst:%Y-%m-%d}-{slug}.json"
        if posted("yt", slug) or os.path.exists(qfile):
            out["yt"] = "이미 게시됨/대기 중(건너뜀)"
        elif yt.creds():  # 토큰이 있는 곳이면 바로 업로드
            try:
                res = yt.run(yt_post); record("yt", slug, yt_post, res, kst); out["yt"] = res
            except Exception as e:  # 유튜브 실패가 인스타·Threads 기록을 막지 않게
                out["yt_error"] = str(e)[:300]
        elif A["secret"]:  # kitchen·home 은 Actions 안에서 계정 시크릿으로 바로 올림
            out["yt"] = "유튜브 토큰 없음(YT_CREDENTIALS_" + A["secret"] + " 시크릿 확인)"
        else:  # 클라우드 세션: 대기열에 넣으면 main push 때 GitHub Actions 가 업로드
            os.makedirs(os.path.dirname(qfile), exist_ok=True)
            json.dump(yt_post, open(qfile, "w"), ensure_ascii=False, indent=1)
            out["yt"] = f"대기열에 넣음({os.path.basename(qfile)}): main 에 push 하면 Actions 가 업로드"
    for q in (glob.glob(f"{ROOT}/queue/*-{slug}.json") if not A["secret"] else []):  # 옛 Threads 대기열(육아)의 같은 상품 제거
        os.remove(q); out.setdefault("removed_from_queue", []).append(os.path.basename(q))
    import build_dm_map, build_site
    build_dm_map.build(A); build_site.main(A)
    paths = [A["rel"] + p for p in ("ig", "posts", "yt", "data", "thumbs", "index.html")] + (["queue"] if not A["secret"] else [])
    subprocess.run(["git", "-C", ROOT, "add", "-A"] + [p for p in paths if os.path.exists(os.path.join(ROOT, p))], check=False)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
