#!/usr/bin/env python3
"""인스타 게시물 → DM 카드 정보 지도(ig/dm_map.json)를 만듦.

웹훅 서버(worker/littlepick-dm.js)가 GitHub Pages 주소에서 이 파일을 읽어
댓글이 달린 게시물(media_id)에 맞는 상품 카드를 바로 DM으로 보냄.
ig/posts/*/post.json(coupang_link) + result.json(media_id) + data/catalog.json(이름) + thumbs/<slug>.jpg
새 릴스를 게시한 뒤 이 스크립트를 돌리고 main 에 push 하면 1~2분 뒤 반영됨.
"""
import glob, io, json, os, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import accounts
import coupang_links as cl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "https://manim0513.github.io/littlepick-media"


def ensure_thumb(slug, acc_root=ROOT):
    """DM 카드 사진(thumbs/<slug>.jpg)이 없으면 만들어 둠. 성공하면 True.

    1순위: products/<slug>.json 의 쿠팡 상품 사진 첫 장(자막 없는 깨끗한 사진)
    2순위: videos/reels/<slug>.mp4 의 아래쪽(자막이 없는 부분) 한 장면
    """
    out = f"{acc_root}/thumbs/{slug}.jpg"
    if os.path.exists(out):
        return True
    os.makedirs(f"{acc_root}/thumbs", exist_ok=True)
    try:
        from PIL import Image
        g = json.load(open(f"{ROOT}/products/{slug}.json")).get("gallery") or []
        if g:
            url = f"https://thumbnail.coupangcdn.com/thumbnails/remote/720x720ex/{g[0]}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read())).convert("RGB")
            w, h = im.size; s = min(w, h)
            im = im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2)).resize((400, 400))
            im.save(out, quality=90)
            return True
    except Exception:
        pass
    video = f"{ROOT}/videos/reels/{slug}.mp4"
    if os.path.exists(video):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "4", "-i", video, "-frames:v", "1",
                        "-vf", "crop=1080:1080:0:840,scale=400:400", out], check=False)
    return os.path.exists(out)


def build(acc=None):
    acc = acc or accounts.get()
    R = acc["root"]  # 계정 폴더(육아는 저장소 맨 위). products/·videos/ 는 공용(ROOT)
    try:
        catalog = json.load(open(f"{R}/data/catalog.json"))
    except FileNotFoundError:
        catalog = {}
    out = {}
    for d in sorted(glob.glob(f"{R}/ig/posts/*/")):
        try:
            post = json.load(open(f"{d}post.json"))
            res = json.load(open(f"{d}result.json"))
        except FileNotFoundError:
            continue
        mid, link = res.get("media_id"), post.get("coupang_link")
        if not (mid and link):
            continue
        slug = os.path.basename(d.rstrip("/")).split("-", 3)[-1]  # 2026-11-27-<slug>
        info = catalog.get(slug, {})
        cl.sync_catalog(info, slug) if info else None
        link = (info.get("links") or {}).get("ig") or link  # 채널별 링크가 생기면 이미 게시된 릴스 DM 도 ig 링크로
        e = {"slug": slug, "name": info.get("name") or "추천 제품", "link": link}
        if ensure_thumb(slug, R):
            e["image"] = f"{acc['pages']}/thumbs/{slug}.jpg"
        if post.get("dm_keyword"):
            e["keyword"] = post["dm_keyword"]
        out[mid] = e
    os.makedirs(f"{R}/ig", exist_ok=True)
    json.dump(out, open(f"{R}/ig/dm_map.json", "w"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps({"media": len(build())}, ensure_ascii=False))
