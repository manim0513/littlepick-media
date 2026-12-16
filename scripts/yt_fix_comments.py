#!/usr/bin/env python3
"""이미 올린 쇼츠의 우리 링크 댓글 첫 줄을 '👉 프로필 링크 → 상품 모음 N번'으로 맞춤(한 번만 돌리는 정리용).

영상은 건드리지 않음(다시 올리면 조회수가 사라짐). 댓글 본문(대가성 문구 + 링크)은 그대로 두고 첫 줄만 붙임.
번호는 그 계정 모음 페이지(catalog)의 no 와 설명란의 '상품 모음 N번'이 같은지 확인하고, 다르면 고치지 않고 알림.
실행: GitHub Actions(.github/workflows/yt-fix-comments.yml) — 계정별 시크릿 YT_CREDENTIALS(_KITCHEN/_HOME).
사용: yt_fix_comments.py [--dry-run]
"""
import glob, json, os, re, sys, urllib.parse
sys.path.insert(0, os.path.dirname(__file__))
import accounts, yt_post
from post_both import YT_FIRST

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = {"life": "YT_CREDENTIALS_LIFE", "kitchen": "YT_CREDENTIALS_KITCHEN", "home": "YT_CREDENTIALS_HOME"}


def main():
    dry = "--dry-run" in sys.argv
    bad = 0
    for name, sec in SECRETS.items():
        A = accounts.get(name)
        if not os.environ.get(sec):
            print(f"[{name}] {sec} 없음, 건너뜀"); continue
        for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
            os.environ.pop(k, None)
        os.environ["YT_CREDENTIALS"] = os.environ[sec]
        tok = yt_post.token()
        cat = json.load(open(f"{A['root']}/data/catalog.json"))
        for f in sorted(glob.glob(f"{A['root']}/yt/posts/*/result.json")):
            res = json.load(open(f))
            cid = res.get("comment_id")
            if not cid:
                continue
            d = os.path.dirname(f)
            slug = os.path.basename(d)[11:]
            post = json.load(open(f"{d}/post.json"))
            m = re.search(r"상품 모음 (\d+)번", post.get("description", ""))
            no = cat.get(slug, {}).get("no")
            if not m or not no or int(m.group(1)) != no:
                print(f"[{name}] {slug}: 번호 불일치(설명 {m and m.group(1)}, 모음 {no}) → 건너뜀"); bad += 1; continue
            q = urllib.parse.urlencode({"part": "snippet", "id": cid, "textFormat": "plainText"})
            items = json.load(yt_post.req("GET", f"{yt_post.API}/comments?{q}", tok)).get("items", [])
            if not items:
                print(f"[{name}] {slug}: 댓글 없음(삭제됨?)"); continue
            text = items[0]["snippet"].get("textOriginal") or items[0]["snippet"].get("textDisplay", "")
            first = YT_FIRST.format(no=no)
            if text.startswith("👉"):
                print(f"[{name}] {slug}: 이미 첫 줄 있음"); continue
            new = f"{first}\n\n{text}"
            if not dry:
                yt_post.req("PUT", f"{yt_post.API}/comments?part=snippet", tok,
                            body={"id": cid, "snippet": {"textOriginal": new}})
                res["comment_first_line"] = first
                json.dump(res, open(f, "w"), ensure_ascii=False, indent=1)
            print(f"[{name}] {slug}: {'(dry) ' if dry else ''}고침 → {first}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
