#!/usr/bin/env python3
"""같은 영상 하나를 인스타 릴스 + Threads 에 함께 게시하고 기록까지 정리.

사용: post_both.py specs/both/<slug>.json [--only ig|threads] [--dry-run]
spec 예:
{
 "slug": "sleep-vest",
 "video_url": "https://manim0513.github.io/littlepick-media/videos/reels/sleep-vest.mp4",
 "coupang_link": "https://link.coupang.com/a/...",
 "ig_caption": "...존댓말... 👉 프로필 링크에서 {no}번 ...",
 "threads_text": "...반말 본문, 링크 없이...",
 "threads_reply": "이 포스팅은 쿠팡 파트너스 활동의 일환으로,\n이에 따른 일정액의 수수료를 제공받습니다.\n{link}"
}
- {no}: data/catalog.json 의 상품 번호(없으면 새 번호를 미리 붙임), {link}: coupang_link.
- 영상은 main 의 GitHub Pages 주소여야 함(브랜치 raw 주소는 브랜치가 지워지면 끊김).
- 이미 같은 날짜·slug 로 게시된 쪽은 건너뜀(중복 게시 방지).
- 게시 후: ig/posts·posts 기록, ig/dm_map.json(즉시 DM 서버용), index.html(모음 페이지) 갱신,
  옛 Threads 대기열(queue/)에 같은 상품이 있으면 지움(나중에 같은 상품 중복 게시 방지), git add.
  → 그다음 main 에 push 해야 즉시 DM 서버와 모음 페이지에 반영됨.
"""
import datetime, glob, json, os, re, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AD = "이 포스팅은 쿠팡 파트너스 활동의 일환으로,\n이에 따른 일정액의 수수료를 제공받습니다.\n{link}"


def check_rules(ig_caption, th_text, th_reply, link):
    """플랫폼별 규칙 검사. 어기면 게시하지 않고 멈춤."""
    err = []
    # Threads: 반말, 광고·파트너스 언급 금지, 기준 날짜 금지, 링크는 댓글에 1번, 써본 척 금지, 원래 길이
    if re.search(r"https?://|link\.coupang", th_text):
        err.append("Threads 본문에 링크가 있어요(댓글에만)")
    if re.search(r"파트너스|광고|협찬|수수료|제공받", th_text):
        err.append("Threads 본문에 광고·파트너스 언급이 있어요")
    if re.search(r"기준\)|\(\s*\d{1,2}\s*/\s*\d{1,2}|오늘 기준", th_text):
        err.append("Threads 본문에 기준 날짜 표기가 있어요")
    ends = [re.sub(r"[^가-힣]+$", "", ln) for ln in th_text.splitlines()]
    if any(e.endswith(("요", "니다")) for e in ends if e):
        err.append("Threads 본문에 존댓말 문장 끝이 있어요(반말로)")
    if re.search(r"써봤|써보니|써 보니|내돈내산|우리 아기|우리 애|직접 사서", th_text):
        err.append("Threads 본문이 써본 척/아기 키우는 척처럼 보여요")
    if not 150 <= len(th_text) <= 360:
        err.append(f"Threads 본문 길이 {len(th_text)}자(원래 길이 약 220~260자)")
    if th_reply.count(link) != 1 or len(re.findall(r"https?://", th_reply)) != 1:
        err.append("Threads 댓글에 쿠팡 링크가 정확히 1번 있어야 해요")
    if "파트너스" not in th_reply:
        err.append("Threads 댓글에 대가성 문구가 없어요")
    # 인스타: 대가성 첫 줄, 존댓말, 프로필 링크 번호, 댓글→DM 안내
    if not ig_caption.startswith("이 포스팅은 쿠팡 파트너스"):
        err.append("인스타 캡션 첫 줄이 대가성 문구가 아니에요")
    if "{no}" in ig_caption or not re.search(r"프로필 링크에서 \d+번", ig_caption):
        err.append("인스타 캡션에 '프로필 링크에서 N번'이 없어요")
    if not ("댓글" in ig_caption and "DM" in ig_caption):
        err.append("인스타 캡션에 '댓글 남겨주시면 링크 DM' 안내가 없어요")
    if not re.search(r"(요|니다)", ig_caption):
        err.append("인스타 캡션이 존댓말이 아닌 것 같아요")
    return err


def catalog_no(slug, save=True):
    path = f"{ROOT}/data/catalog.json"
    cat = json.load(open(path))
    if slug not in cat:
        sys.exit(f"data/catalog.json 에 {slug} 가 없어요(name, desc, link 를 먼저 넣어 주세요)")
    if not cat[slug].get("no"):
        cat[slug]["no"] = max([c.get("no", 0) for c in cat.values()] + [0]) + 1
        if save:
            json.dump(cat, open(path, "w"), ensure_ascii=False, indent=1)
    return cat[slug]["no"]


def posted(kind, slug):
    base = f"{ROOT}/ig/posts" if kind == "ig" else f"{ROOT}/posts"
    return sorted(glob.glob(f"{base}/*-{slug}/result.json"))


def record(kind, slug, post, res, kst):
    base = f"{ROOT}/ig/posts" if kind == "ig" else f"{ROOT}/posts"
    d = f"{base}/{kst:%Y-%m-%d}-{slug}"
    os.makedirs(d, exist_ok=True)
    json.dump(post, open(f"{d}/post.json", "w"), ensure_ascii=False, indent=1)
    res["published_at_kst"] = f"{kst:%Y-%m-%d %H:%M}"
    json.dump(res, open(f"{d}/result.json", "w"), ensure_ascii=False, indent=1)


def main():
    args = sys.argv[1:]
    only = args[args.index("--only") + 1] if "--only" in args else None
    dry = "--dry-run" in args
    spec = json.load(open(args[0]))
    slug, url, link = spec["slug"], spec["video_url"], spec["coupang_link"]
    if "raw.githubusercontent.com" in url or "/claude/" in url:
        sys.exit("video_url 이 브랜치 주소예요. 영상을 main 에 올리고 Pages 주소를 쓰세요.")
    if not dry:
        code = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30).status
        if code != 200:
            sys.exit(f"영상 주소가 열리지 않아요({code}): {url}")
    no = catalog_no(slug, save=not dry)
    fill = lambda s: s.replace("{no}", str(no)).replace("{link}", link)
    ig_post = {"caption": fill(spec["ig_caption"]), "video_url": url, "share_to_feed": True,
               "coupang_link": link}
    th_post = {"text": fill(spec["threads_text"]), "video_url": url,
               "reply": fill(spec.get("threads_reply") or AD)}
    if spec.get("style"):
        th_post["style"] = spec["style"]  # docs/STYLE.md 형식 순환 기록
    err = check_rules(ig_post["caption"], th_post["text"], th_post["reply"], link)
    if err and not (only == "ig" and all(e.startswith("Threads") for e in err)):
        sys.exit("규칙 위반으로 멈춰요:\n- " + "\n- ".join(err))
    out = {"slug": slug, "no": no}
    kst = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    if dry:
        out.update(ig=ig_post, threads=th_post)
        print(json.dumps(out, ensure_ascii=False, indent=1)); return
    if only in (None, "ig"):
        if posted("ig", slug):
            out["ig"] = "이미 게시됨(건너뜀)"
        else:
            import ig_post as ig
            res = ig.run(ig_post); record("ig", slug, ig_post, res, kst); out["ig"] = res
    if only in (None, "threads"):
        today = [p for p in posted("threads", slug) if f"/{kst:%Y-%m-%d}-" in p]
        if today:
            out["threads"] = "오늘 이미 게시됨(건너뜀)"
        else:
            import threads_post as tp
            res = tp.run(th_post); record("threads", slug, th_post, res, kst); out["threads"] = res
    for q in glob.glob(f"{ROOT}/queue/*-{slug}.json"):  # 옛 Threads 대기열의 같은 상품 제거
        os.remove(q); out.setdefault("removed_from_queue", []).append(os.path.basename(q))
    import build_dm_map, build_site
    build_dm_map.build(); build_site.main()
    subprocess.run(["git", "-C", ROOT, "add", "-A", "ig", "posts", "queue", "data", "index.html"], check=False)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
