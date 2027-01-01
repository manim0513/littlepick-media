#!/usr/bin/env python3
"""내 게시물 댓글에 맞춤 답글 (Threads·유튜브). 인스타는 즉시 DM 서버(worker)가 DM과 안내 답글을 담.

고정 문구 자동 답글은 댓글 내용과 엇나가 역효과 → 2단계로 바꿈(2026-12-14):
  1) collect: 아직 답 안 한 남의 댓글을 모아 <계정>/data/reply_pending.json 에 저장(글 본문·댓글 함께).
     계정별 수집 시각·개수·오류는 replies/collect_status.json 에 남김(답글 회차는 이 파일부터 읽음).
  2) Claude 가 댓글을 읽고 답글을 써서 replies/outbox/<시각>.json 에 넣고 push
     → send: 답글 게시 + <계정>/data/auto_reply.json 에 기록. text 가 빈 항목은 '답 안 함'으로 기록만.
- 오류가 있으면 기록은 저장하고 종료 코드 1(Actions 실패 메일이 가도록).

- 최근 DAYS 일 게시물, 다른 사람 댓글만, 같은 사람·같은 게시물 1번. 링크 든 댓글·내 댓글 제외.
- 다른 사람 게시물에는 절대 달지 않음.
토큰: Threads THREADS_TOKEN, 유튜브 YT_CREDENTIALS (GitHub 시크릿, 계정별).
사용: auto_reply.py --account kitchen collect [--only threads|yt]
      auto_reply.py --account kitchen send replies/outbox/x.json [--only threads|yt]
"""
import datetime, glob, json, os, re, subprocess, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import accounts

DAYS = 7
LINK = re.compile(r"https?://|www\.|\.com|\.kr", re.I)
TRIVIAL = re.compile(r"^[\W_ㅋㅎㅠㅜ]*$")  # 이모지·ㅋㅋ만 있는 댓글은 답 안 함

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


def pending_path(A):
    return os.path.join(A["root"], "data", "reply_pending.json")


def load_pending(A):
    try:
        return json.load(open(pending_path(A)))
    except Exception:
        return []


def save_status(A, pending, errors):
    path = os.path.join(accounts.REPO, "replies", "collect_status.json")
    try:
        status = json.load(open(path))
    except Exception:
        status = {}
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)
    status[A["id"]] = {"at_kst": now.strftime("%Y-%m-%d %H:%M"), "pending": pending, "errors": errors}
    json.dump(status, open(path, "w"), ensure_ascii=False, indent=1)


def add(out, done, seen, **c):
    """답할 후보 추가. 하트만·링크·같은 사람 반복은 기록만 하고 건너뜀."""
    if LINK.search(c["comment"]) or TRIVIAL.match(c["comment"].strip()) or c["user"] in seen:
        done.add(c["reply_to"]); return
    seen.add(c["user"]); out.append(c)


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


def th_collect(A, st):
    done, out = set(st["threads"]), []
    for name, post, res in records(A, "posts"):
        pid = res.get("post_id")
        if not pid:
            continue
        replies = th_call("GET", f"{pid}/replies", fields="id,text,username,is_reply_owned_by_me").get("data", [])
        mine = {r.get("username") for r in replies if r.get("is_reply_owned_by_me")}
        seen = set()
        for r in replies:
            rid, user, text = r.get("id"), r.get("username", ""), r.get("text") or ""
            if not rid or rid in done or r.get("is_reply_owned_by_me") or user == A["threads_user"] or user in mine:
                continue
            add(out, done, seen, platform="threads", account=A["id"], post=name,
                kind="talk" if post.get("style") == "T" else "sale", post_text=post.get("text", "")[:400],
                reply_to=rid, user=user, comment=text)
    st["threads"] = sorted(done)
    return out


def th_send(A, item):
    import threads_post as tp
    return tp.publish({"media_type": "TEXT", "text": item["text"], "reply_to_id": item["reply_to"]})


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


def yt_collect(A, st):
    if not os.environ.get("YT_CREDENTIALS"):
        return []
    tok = yt_token()
    me = yt_req(tok, "channels", {"part": "id", "mine": "true"})["items"][0]["id"]
    done, out = set(st["yt"]), []
    for name, post, res in records(A, "yt/posts"):
        vid = res.get("video_id")
        if not vid:
            continue
        m = re.search(r"상품 모음 (\d+)번", post.get("description", ""))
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
            if any((r["snippet"].get("authorChannelId") or {}).get("value") == me
                   for r in (it.get("replies") or {}).get("comments", [])):
                done.add(top["id"]); continue
            add(out, done, seen, platform="yt", account=A["id"], post=name, title=post.get("title", ""),
                catalog_no=m.group(1) if m else "", reply_to=top["id"], user=author,
                comment=sn.get("textOriginal", ""))
    st["yt"] = sorted(done)
    return out


def yt_send(A, item):
    tok = yt_token()
    return yt_req(tok, "comments", {"part": "snippet"},
                  {"snippet": {"parentId": item["reply_to"], "textOriginal": item["text"]}})["id"]


# ---------- main ----------
def main():
    args = sys.argv[1:]
    A = accounts.from_args(args)
    accounts.exit_if_hidden(A)
    only = args[args.index("--only") + 1] if "--only" in args else None
    kinds = [k for k in ("threads", "yt") if not only or only == k]
    if "threads" in kinds and A["secret"] and not os.environ.get("THREADS_TOKEN"):
        kinds.remove("threads")
    if "yt" in kinds and not os.environ.get("YT_CREDENTIALS"):
        kinds.remove("yt")
    st = load_state(A)
    os.makedirs(os.path.dirname(state_path(A)), exist_ok=True)

    if "send" in args:
        files = [a for a in args[args.index("send") + 1:] if a.endswith(".json")]
        sent = []
        for f in files:
            for item in json.load(open(f)):
                if item.get("account") != A["id"] or item.get("platform") not in kinds:
                    continue
                key = item["platform"]
                if item["reply_to"] in st[key] and not item.get("force"):
                    continue
                text = (item.get("text") or "").strip()
                try:
                    rid = (th_send if key == "threads" else yt_send)(A, dict(item, text=text)) if text else None
                    st[key] = sorted(set(st[key]) | {item["reply_to"]})
                    sent.append({"reply_to": item["reply_to"], "id": rid, "text": text})
                except Exception as e:
                    sent.append({"reply_to": item["reply_to"], "error": str(e)[:200]})
        json.dump(st, open(state_path(A), "w"), ensure_ascii=False, indent=1)
        left = [p for p in load_pending(A) if p["reply_to"] not in st[p["platform"]]]
        json.dump(left, open(pending_path(A), "w"), ensure_ascii=False, indent=1)
        print(json.dumps({A["id"]: {"sent": sent}}, ensure_ascii=False))
        sys.exit(1 if any("error" in s for s in sent) else 0)

    out, errors = [], {}
    for kind, fn in (("threads", th_collect), ("yt", yt_collect)):
        if kind not in kinds:
            continue
        try:
            out += fn(A, st)
        except Exception as e:
            errors[kind] = str(e)[:200]
    # 건너뛴 댓글(하트만 등)만 기록하고, 답할 후보는 send 때 기록됨
    for c in out:
        st[c["platform"]] = sorted(set(st[c["platform"]]) - {c["reply_to"]})
    json.dump(st, open(state_path(A), "w"), ensure_ascii=False, indent=1)
    # 이번에 못 모은 플랫폼(대상 아님·오류)은 이전에 모은 것을 그대로 둠
    prev = [p for p in load_pending(A) if p["platform"] not in kinds or p["platform"] in errors]
    json.dump(prev + out, open(pending_path(A), "w"), ensure_ascii=False, indent=1)
    save_status(A, len(prev + out), errors)
    print(json.dumps({A["id"]: {"pending": len(prev + out), "errors": errors}}, ensure_ascii=False))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
