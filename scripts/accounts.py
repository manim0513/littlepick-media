#!/usr/bin/env python3
"""계정(카테고리)별 설정: accounts/accounts.json.

life(육아)는 예전 그대로 저장소 맨 위 폴더(data/, ig/, posts/, yt/, thumbs/, index.html)를 쓰고,
kitchen·home 은 같은 구조를 kitchen/, home/ 폴더 안에 둠. 모음 페이지는 Pages 의 /kitchen/, /home/.
영상(videos/reels/)과 상품 정보(products/)는 계정 구분 없이 맨 위 폴더 공용(slug 는 겹치지 않게).

토큰: life 는 클라우드 세션의 네트워크 시크릿이 자동으로 붙임(예전 그대로).
kitchen·home 은 GitHub 시크릿(THREADS_TOKEN_<SECRET>, IG_TOKEN_<SECRET>, YT_CREDENTIALS_<SECRET>)을
GitHub Actions(.github/workflows/post-account.yml)가 환경 변수 THREADS_TOKEN, IG_TOKEN, YT_CREDENTIALS 로 넘김.
"""
import json, os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "https://manim0513.github.io/littlepick-media"


def get(name=None):
    name = name or os.environ.get("LP_ACCOUNT") or "life"
    conf = json.load(open(f"{REPO}/accounts/accounts.json"))
    if name not in conf:
        raise SystemExit(f"계정 이름이 달라요: {name} (가능: {', '.join(conf)})")
    a = dict(conf[name], id=name)
    a["root"] = os.path.join(REPO, a["dir"]) if a["dir"] else REPO
    a["pages"] = f"{PAGES}/{a['dir']}" if a["dir"] else PAGES
    a["rel"] = (a["dir"] + "/") if a["dir"] else ""  # git add 경로 앞부분
    return a


def exit_if_hidden(a):
    """숨긴 계정(accounts.json hidden)은 수집·답글을 하지 않음. 지난 기록은 그대로 둠."""
    if a.get("hidden"):
        print(f"[{a['id']}] 숨긴 계정이라 건너뜀")
        raise SystemExit(0)


def from_args(args):
    """--account <이름> 을 읽고 args 에서 뺌."""
    if "--account" in args:
        i = args.index("--account"); name = args[i + 1]; del args[i:i + 2]
        os.environ["LP_ACCOUNT"] = name
    return get()
