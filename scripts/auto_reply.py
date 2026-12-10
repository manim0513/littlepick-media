#!/usr/bin/env python3
"""내 게시물에 달린 댓글에 자동 답글 (Threads·유튜브). 인스타는 즉시 DM 서버(worker)가 DM과 함께 답글을 담.

- 내 게시물(최근 DAYS 일)에 남이 단 첫 댓글에만, 같은 사람·같은 게시물 1번만 답함.
- 링크가 든 댓글(스팸 가능), 내 계정 댓글은 건너뜀. 다른 사람 게시물에는 절대 달지 않음.
- 문장은 여러 개를 돌려 씀(같은 문장 반복 X). Threads 는 반말, 유튜브는 존댓말.
- 기록: <계정>/data/auto_reply.json (답한 댓글 id). 처음 실행 때 이미 지난 댓글(DAYS 이전)은 건너뜀.

토큰: Threads THREADS_TOKEN(키친·홈, life 는 클라우드 세션 네트워크 시크릿), 유튜브 YT_CREDENTIALS.
사용: auto_reply.py --account kitchen [--only threads|yt] [--dry]
"""
import datetime, json, os, re, subprocess, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import accounts

DAYS = 7
LINK = re.compile(r"https?://|www\.|\.com|\.kr", re.I)

TH_SALE = [  # 판매글: 링크는 내가 단 첫 답글에 있음
    "링크는 위에 내가 단 댓글에 있어 👆",
    "고마워! 링크는 본문 바로 아래 댓글에 둬놨어",
    "위 댓글에 링크 있어 🙌 천천히 봐봐",
    "찾던 거면 다행이다! 링크는 위 댓글 👆",
]
TH_TALK = [  # 대화형 글
    "골라줘서 고마워 🙌 다들 은근 비슷하더라",
    "오 그거 공감이다 ㅋㅋ 답해줘서 고마워!",
    "역시 그거구나… 알려줘서 고마워 🙂",
    "의견 고마워! 다른 사람들 답도 궁금하다",
]
YT = [
    "댓글 감사해요! 상품은 채널 프로필 링크 → 상품 모음 {no}번에 있어요 🙂",
    "감사합니다 🙌 채널 프로필의 '상품 모음'에서 {no}번 보시면 돼요",
    "관심 가져주셔서 감사해요! 프로필 링크 상품 모음 {no}번이에요",
]


def pick(options, key):
    h = 0
    for ch in key:
        h = (h * 31 + ord(ch)) % 1000003
    return options[h % len(options)]


def state_path(A):
    return os.path.join(A["root"], "data", "auto_reply.json")


def load_state(A):
    try:
        return json.load(open(state_path(A)))
    except Exception:
        return {"threads": [], "yt": []}


def recent(published):
    try:
        t = datetime.datetime.strptime(published[:16], "%Y-%m-%d %H:%M")
    except Exception:
        return False
    return t >= datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9) - datetime.timedelta(days=DAYS)


def records(A, base):
    root = os.path.join(A["root"], base)
    if not os.path.isdir(root):
        return
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        try:
            post = json.load(open(os.path.join(d, "post.json")))
            res = json.load(open(os.path.join(d, "result.json")))
        except Exception:
            continue
        if recent(res.get("published_at_kst", "")):
            yield name, post, res


# ---------- Threads ----------
def th_call(method, path, **params):
    if os.environ.get("THREADS_TOKEN"):
        params["access_token"] = os.environ["THREADS_TOKEN"]
    cmd = ["curl", "-s", "-G" if method == "GET" else "-XPOST", f"https://graph.threads.net/v1.0/{path}"]
    for k, v in params.items():
        cmd += ["--data-urlencode", f"{k}={v}"]
    r = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    if "error" in r:
        raise RuntimeError(r["error"].get("message"))
    return r


def threads(A, st, dry):
    import threads_post as tp
    done, out = set(st["threads"]), []
    for name, post, res in records(A, "posts"):
        pid = res.get("post_id")
        if not pid:
            continue
        talk = post.get("style") == "T"
        replies = th_call("GET", f"{pid}/replies", fields="id,text,username,is_reply_owned_by_me").get("data", [])
        seen_users = set()
        for r in replies:
            rid, user, text = r.get("id"), r.get("username", ""), r.get("text") or ""
            if not rid or rid in done or r.get("is_reply_owned_by_me") or user == A["threads_user"]:
                continue
            if user in seen_users or LINK.search(text):
                done.add(rid); continue
            seen_users.add(user)
            msg = pick(TH_TALK if talk else TH_SALE, rid)
            if not dry:
                tp.publish({"media_type": "TEXT", "text": msg, "reply_to_id": rid})
            done.add(rid); out.append({"post": name, "reply_to": rid, "text": msg})
    st["threads"] = sorted(done)
    return out


# ---------- YouTube ----------
def yt_token():
    c = json.loads(os.environ["YT_CREDENTIALS"])
    data = urllib.parse.urlencode({"client_id": c["YT_CLIENT_ID"], "client_secret": c["YT_CLIENT_SECRET"],
                                   "refresh_token": c["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=30))["access_token"]


def yt_req(tok, path, params=None, body=None):
    url = "https://www.googleapis.com/youtube/v3/" + path + ("?" + urllib.parse.urlencode(params) if params else "")
    h = {"Authorization": "Bearer " + tok}
    data = None
    if body is not None:
        data = json.dumps(body).encode(); h["Content-Type"] = "application/json; charset=UTF-8"
    rq = urllib.request.Request(url, data=data, headers=h, method="POST" if body is not None else "GET")
    return json.load(urllib.request.urlopen(rq, timeout=30))


def yt(A, st, dry):
    if not os.environ.get("YT_CREDENTIALS"):
        return None
    tok = yt_token()
    me = yt_req(tok, "channels", {"part": "id", "mine": "true"})["items"][0]["id"]
    done, out = set(st["yt"]), []
    for name, post, res in records(A, "yt/posts"):
        vid = res.get("video_id")
        if not vid:
            continue
        m = re.search(r"상품 모음 (\d+)번", post.get("description", ""))
        no = m.group(1) if m else ""
        try:
            items = yt_req(tok, "commentThreads", {"part": "snippet,replies", "videoId": vid, "maxResults": 50}).get("items", [])
        except Exception:  # 댓글 꺼짐 등
            continue
        seen = set()
        for it in items:
            top = it["snippet"]["topLevelComment"]
            sn = top["snippet"]
            author = (sn.get("authorChannelId") or {}).get("value", "")
            if top["id"] in done or author == me:
                continue
            mine_replied = any((r["snippet"].get("authorChannelId") or {}).get("value") == me
                               for r in (it.get("replies") or {}).get("comments", []))
            if mine_replied or author in seen or LINK.search(sn.get("textOriginal", "")):
                done.add(top["id"]); continue
            seen.add(author)
            msg = pick(YT, top["id"]).format(no=no) if no else "댓글 감사해요! 상품은 채널 프로필 링크의 상품 모음에 있어요 🙂"
            if not dry:
                yt_req(tok, "comments", {"part": "snippet"}, {"snippet": {"parentId": top["id"], "textOriginal": msg}})
            done.add(top["id"]); out.append({"post": name, "reply_to": top["id"], "text": msg})
    st["yt"] = sorted(done)
    return out


def main():
    args = sys.argv[1:]
    A = accounts.from_args(args)
    dry = "--dry" in args
    only = args[args.index("--only") + 1] if "--only" in args else None
    st, result = load_state(A), {}
    for kind, fn in (("threads", threads), ("yt", yt)):
        if only and only != kind:
            continue
        if kind == "threads" and A["secret"] and not os.environ.get("THREADS_TOKEN"):
            continue
        try:
            result[kind] = fn(A, st, dry)
        except Exception as e:
            result[kind] = {"error": str(e)[:200]}
    if not dry:
        os.makedirs(os.path.dirname(state_path(A)), exist_ok=True)
        json.dump(st, open(state_path(A), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({A["id"]: result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
