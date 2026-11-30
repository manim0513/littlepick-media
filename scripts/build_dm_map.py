#!/usr/bin/env python3
"""인스타 게시물 → DM 카드 정보 지도(ig/dm_map.json)를 만듦.

웹훅 서버(worker/littlepick-dm.js)가 GitHub Pages 주소에서 이 파일을 읽어
댓글이 달린 게시물(media_id)에 맞는 상품 카드를 바로 DM으로 보냄.
ig/posts/*/post.json(coupang_link) + result.json(media_id) + data/catalog.json(이름) + thumbs/<slug>.jpg
새 릴스를 게시한 뒤 이 스크립트를 돌리고 main 에 push 하면 1~2분 뒤 반영됨.
"""
import glob, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "https://manim0513.github.io/littlepick-media"


def build():
    try:
        catalog = json.load(open(f"{ROOT}/data/catalog.json"))
    except FileNotFoundError:
        catalog = {}
    out = {}
    for d in sorted(glob.glob(f"{ROOT}/ig/posts/*/")):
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
        e = {"slug": slug, "name": info.get("name") or "추천 제품", "link": link}
        if os.path.exists(f"{ROOT}/thumbs/{slug}.jpg"):
            e["image"] = f"{PAGES}/thumbs/{slug}.jpg"
        if post.get("dm_keyword"):
            e["keyword"] = post["dm_keyword"]
        out[mid] = e
    json.dump(out, open(f"{ROOT}/ig/dm_map.json", "w"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps({"media": len(build())}, ensure_ascii=False))
