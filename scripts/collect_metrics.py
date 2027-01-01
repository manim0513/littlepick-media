#!/usr/bin/env python3
"""게시물 성과 수집(인스타·Threads·유튜브) → <계정>/data/metrics/latest.json + <날짜>.json + latest.csv

사용: collect_metrics.py [--account life|kitchen|home] [--only ig|threads|yt]
토큰이 없는 채널은 건너뜀(오류로 멈추지 않음):
  - 육아 인스타·Threads: 클라우드 세션 네트워크 시크릿(자동) → 클라우드 세션에서 실행
  - 키친·홈 인스타·Threads: IG_TOKEN, THREADS_TOKEN (GitHub Actions 시크릿)
  - 유튜브: YT_CREDENTIALS (GitHub Actions 시크릿)
인스타 인사이트(도달·평균 시청 시간·저장·공유)는 토큰에 instagram_manage_insights 권한이 있어야 나옴.
없으면 좋아요·댓글 수만 기록하고 insights_error 에 이유를 남김.
지표 정의는 docs/RULEBOOK.md 6장.
"""
import csv, datetime, glob, json, os, subprocess, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import accounts

IG_METRICS = "views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time"
TH_METRICS = "views,likes,replies,reposts,quotes,shares"


def get(url, params, token=None):
    if token:
        params = dict(params, access_token=token)
    cmd = ["curl", "-s", "-G", url] + sum([["--data-urlencode", f"{k}={v}"] for k, v in params.items()], [])
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    try:
        return json.loads(out)
    except Exception:
        return {"error": {"message": out[:200]}}


def flat(r):
    return {x["name"]: (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value"))
            for x in r.get("data", [])}


def posts(A, kind):
    base = {"ig": "ig/posts", "threads": "posts", "yt": "yt/posts"}[kind]
    for d in sorted(glob.glob(f"{A['root']}/{base}/*/")):
        try:
            res = json.load(open(d + "result.json")); post = json.load(open(d + "post.json"))
        except Exception:
            continue
        yield os.path.basename(d.rstrip("/")), post, res


def ig(A):
    tok = os.environ.get("IG_TOKEN")
    if A["secret"] and not tok:
        return None
    api = "https://graph.instagram.com/v23.0" if tok and tok.startswith("IG") else "https://graph.facebook.com/v23.0"
    acct = get(f"{api}/{A['ig_id']}", {"fields": "followers_count,media_count"}, tok)
    if "error" in acct:
        return {"error": acct["error"].get("message")}
    rows = []
    for name, post, res in posts(A, "ig"):
        mid = res.get("media_id")
        if not mid:
            continue
        row = {"post": name, "media_id": mid}
        base = get(f"{api}/{mid}", {"fields": "like_count,comments_count"}, tok)
        row.update(likes=base.get("like_count"), comments=base.get("comments_count"))
        ins = get(f"{api}/{mid}/insights", {"metric": IG_METRICS}, tok)
        if "error" in ins:
            row["insights_error"] = ins["error"].get("message", "")[:80]
        else:
            row.update(flat(ins))
        rows.append(row)
    return {"followers": acct.get("followers_count"), "posts": rows}


def threads(A):
    tok = os.environ.get("THREADS_TOKEN")
    if A["secret"] and not tok:
        return None
    api = "https://graph.threads.net/v1.0"
    fol = get(f"{api}/me/threads_insights", {"metric": "followers_count"}, tok)
    if "error" in fol:
        return {"error": fol["error"].get("message")}
    rows = []
    for name, post, res in posts(A, "threads"):
        if not res.get("post_id"):
            continue
        r = get(f"{api}/{res['post_id']}/insights", {"metric": TH_METRICS}, tok)
        row = {"post": name, "style": post.get("style"), **flat(r)}
        if res.get("reply_id") and row.get("replies"):  # 내 링크 답글 1개는 반응에서 뺌
            row["replies"] -= 1
        rows.append(row)
    return {"followers": flat(fol).get("followers_count"), "posts": rows}


def yt(A):
    raw = os.environ.get("YT_CREDENTIALS")
    if not raw:
        return None
    c = json.loads(raw)
    data = urllib.parse.urlencode({"client_id": c["YT_CLIENT_ID"], "client_secret": c["YT_CLIENT_SECRET"],
                                   "refresh_token": c["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    at = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=30))["access_token"]
    vids = {res["video_id"]: name for name, post, res in posts(A, "yt") if res.get("video_id")}
    rows = []
    ids = list(vids)
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"part": "statistics,status", "id": ",".join(ids[i:i + 50])})
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?" + q,
                                     headers={"Authorization": "Bearer " + at})
        for it in json.load(urllib.request.urlopen(req, timeout=30)).get("items", []):
            s = it.get("statistics", {})
            rows.append({"post": vids[it["id"]], "video_id": it["id"], "views": int(s.get("viewCount", 0)),
                         "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0)),
                         "privacy": it.get("status", {}).get("privacyStatus")})
    rows.sort(key=lambda r: r["post"])
    return {"posts": rows}


INSIGHT_KEYS = ("views", "reach", "saved", "shares", "total_interactions", "ig_reels_avg_watch_time")


def keep_insights(new, old):
    """통계 권한 없는 토큰(예: 클라우드 세션의 옛 토큰)으로 다시 돌았을 때, 앞서 모은 상세 수치를 지우지 않음."""
    prev = {p.get("media_id"): p for p in old.get("posts", [])}
    for row in new.get("posts", []):
        p = prev.get(row.get("media_id"))
        if row.get("insights_error") and p and not p.get("insights_error"):
            row.update({k: p[k] for k in INSIGHT_KEYS if k in p})
            row["insights_at"] = p.get("insights_at") or old.get("at_kst")
            row.pop("insights_error")


def main():
    args = sys.argv[1:]
    A = accounts.from_args(args)
    accounts.exit_if_hidden(A)
    only = args[args.index("--only") + 1] if "--only" in args else None
    kst = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    out_dir = f"{A['root']}/data/metrics"
    os.makedirs(out_dir, exist_ok=True)
    latest = f"{out_dir}/latest.json"
    snap = json.load(open(latest)) if os.path.exists(latest) else {}
    for kind, fn in (("ig", ig), ("threads", threads), ("yt", yt)):
        if only and kind != only:
            continue
        r = fn(A)
        if r is None:
            print(f"[{A['id']}] {kind}: 토큰 없음, 건너뜀"); continue
        if "error" in r:
            print(f"[{A['id']}] {kind}: 실패 {r['error']}"); continue
        if kind == "ig":
            keep_insights(r, snap.get("ig") or {})
        r["at_kst"] = f"{kst:%Y-%m-%d %H:%M}"
        snap[kind] = r
        print(f"[{A['id']}] {kind}: {len(r['posts'])}개 수집")
    json.dump(snap, open(latest, "w"), ensure_ascii=False, indent=1)
    json.dump(snap, open(f"{out_dir}/{kst:%Y-%m-%d}.json", "w"), ensure_ascii=False, indent=1)
    keys = ["channel", "post", "views", "reach", "likes", "comments", "replies", "saved", "shares",
            "ig_reels_avg_watch_time", "style"]
    with open(f"{out_dir}/latest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        for kind in ("ig", "threads", "yt"):
            for row in snap.get(kind, {}).get("posts", []):
                w.writerow({"channel": kind, **row})


if __name__ == "__main__":
    main()
