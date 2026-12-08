#!/usr/bin/env python3
"""Threads 대화형 글(T형, 링크 없음) 게시. 규칙: docs/RULEBOOK.md 1장·6장.

대기열: <계정>/threads/talk/ready/<YYYYMMDD>-<n>-<짧은이름>.json  (이름순, 오늘 날짜까지인 맨 앞 1개를 꺼냄)
  {"text": "반말 질문/공감 글 40~140자, 끝은 질문 권장"}
게시 후 <계정>/posts/<YYYY-MM-DD>-talk-<짧은이름>/ 에 기록(style "T"), 대기열 파일은 지움.
사용: post_talk.py [--account life|kitchen|home] [--dry-run] [파일]
토큰: 육아는 클라우드 세션 네트워크 시크릿, 키친·홈은 THREADS_TOKEN(GitHub Actions).
"""
import datetime, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import accounts
from post_both import AD_WORDS, DATE_MARK, FAKE_USE

TALK_LEN = (40, 140)


def check_talk(text, recent):
    err = []
    if re.search(r"https?://|link\.coupang|쿠팡", text):
        err.append("대화형 글에 링크·쿠팡 언급이 있어요(링크 없는 글)")
    if re.search(AD_WORDS, text):
        err.append("대화형 글에 광고·파트너스 언급이 있어요")
    if re.search(DATE_MARK, text):
        err.append("대화형 글에 기준 날짜 표기가 있어요")
    if re.search(FAKE_USE, text):
        err.append("대화형 글이 써본 척/아기 키우는 척처럼 보여요")
    ends = [re.sub(r"[^가-힣]+$", "", ln) for ln in text.splitlines()]
    if any(e.endswith(("요", "니다")) for e in ends if e):
        err.append("대화형 글에 존댓말 문장 끝이 있어요(반말로)")
    lo, hi = TALK_LEN
    if not lo <= len(text) <= hi:
        err.append(f"대화형 글 길이 {len(text)}자(범위 {lo}~{hi}자)")
    if text.strip() in [p.get("text", "").strip() for p in recent]:
        err.append("최근에 같은 글을 올렸어요")
    return err


def main():
    args = sys.argv[1:]
    A = accounts.from_args(args)
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    kst = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    if args:
        path = args[0]
    else:
        ready = sorted(glob.glob(f"{A['root']}/threads/talk/ready/*.json"))
        ready = [f for f in ready if os.path.basename(f)[:8] <= f"{kst:%Y%m%d}"]
        if not ready:
            print(f"[{A['id']}] 올릴 대화형 글이 없어요"); return
        path = ready[0]
    name = re.sub(r"^\d{8}-\d+-", "", os.path.basename(path))[:-5]
    text = json.load(open(path))["text"].strip()
    recent = [json.load(open(f)) for f in sorted(glob.glob(f"{A['root']}/posts/*/post.json"))[-20:]]
    err = check_talk(text, recent)
    if err:
        sys.exit("규칙 위반(게시 안 함):\n- " + "\n- ".join(err))
    post = {"text": text, "style": "T", "topic": A["topic_talk"]}
    if dry:
        print(json.dumps({"dry_run": post, "file": path}, ensure_ascii=False, indent=1)); return
    import threads_post as tp
    res = tp.run(post)
    d = f"{A['root']}/posts/{kst:%Y-%m-%d}-talk-{name}"
    os.makedirs(d, exist_ok=True)
    json.dump(post, open(f"{d}/post.json", "w"), ensure_ascii=False, indent=1)
    res["published_at_kst"] = f"{kst:%Y-%m-%d %H:%M}"
    json.dump(res, open(f"{d}/result.json", "w"), ensure_ascii=False, indent=1)
    if os.path.dirname(os.path.abspath(path)).endswith("talk/ready"):
        os.remove(path)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
