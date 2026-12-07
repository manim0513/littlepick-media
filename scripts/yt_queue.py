#!/usr/bin/env python3
"""유튜브 대기열 업로드 (GitHub Actions 에서 실행: .github/workflows/yt-upload.yml).

post_both.py 가 유튜브 토큰이 없는 곳(클라우드 세션)에서는 yt/queue/<날짜>-<slug>.json 만 만들고,
그게 main 에 push 되면 Actions 가 GitHub 시크릿 YT_CREDENTIALS으로 올림.
결과는 yt/posts/<날짜>-<slug>/{post,result}.json 에 기록하고 대기열 파일은 지움.
"""
import datetime, glob, json, os, sys, urllib.error, urllib.request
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
    check_comments()


def check_comments(days=7):
    """최근 영상의 댓글이 꺼졌는지 확인해 result.json 에 comments: on/off 기록.
    유튜브가 아이가 나오는 영상 등의 댓글을 자동으로 끄는 경우가 있음(켜기는 스튜디오에서만 가능, API 없음)."""
    tok = yt_post.token()
    cut = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9) - datetime.timedelta(days=days)).strftime("%Y-%m-%d")
    for f in sorted(glob.glob(f"{ROOT}/yt/posts/*/result.json")):
        if os.path.basename(os.path.dirname(f))[:10] < cut:
            continue
        res = json.load(open(f))
        if res.get("privacy") != "public" or not res.get("video_id"):
            continue
        r = urllib.request.Request(f"{yt_post.API}/commentThreads?part=id&maxResults=1&videoId={res['video_id']}",
                                   headers={"Authorization": f"Bearer {tok}"})
        try:
            urllib.request.urlopen(r, timeout=30); state = "on"
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")
            state = "off" if "commentsDisabled" in body else res.get("comments", "unknown")
        if res.get("comments") != state:
            res["comments"] = state
            json.dump(res, open(f, "w"), ensure_ascii=False, indent=1)
        if state == "off":
            print(f"댓글 꺼짐: {res['permalink']} (스튜디오 > 동영상 세부정보 > 댓글 및 평가에서 켜기)")


if __name__ == "__main__":
    main()
