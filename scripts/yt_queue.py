#!/usr/bin/env python3
"""유튜브 대기열 업로드 (GitHub Actions 에서 실행: .github/workflows/yt-upload.yml).

post_both.py 가 유튜브 토큰이 없는 곳(클라우드 세션)에서는 yt/queue/<날짜>-<slug>.json 만 만들고,
그게 main 에 push 되면 Actions 가 GitHub 시크릿 YT_CREDENTIALS으로 올림.
결과는 yt/posts/<날짜>-<slug>/{post,result}.json 에 기록하고 대기열 파일은 지움.
"""
import datetime, glob, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import yt_post

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    done = 0
    for q in sorted(glob.glob(f"{ROOT}/yt/queue/*.json")):
        name = os.path.basename(q)[:-5]
        out = f"{ROOT}/yt/posts/{name}"
        if os.path.exists(f"{out}/result.json"):
            os.remove(q); continue
        post = json.load(open(q))
        res = yt_post.run(post)
        kst = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
        res["published_at_kst"] = f"{kst:%Y-%m-%d %H:%M}"
        os.makedirs(out, exist_ok=True)
        json.dump(post, open(f"{out}/post.json", "w"), ensure_ascii=False, indent=1)
        json.dump(res, open(f"{out}/result.json", "w"), ensure_ascii=False, indent=1)
        os.remove(q)
        print(name, json.dumps(res, ensure_ascii=False))
        done += 1
    print(f"올린 개수: {done}")


if __name__ == "__main__":
    main()
