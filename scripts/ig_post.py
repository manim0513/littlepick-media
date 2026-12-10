#!/usr/bin/env python3
"""인스타그램 릴스 게시 (Instagram API, 통합 로그인 토큰 EAA… → graph.facebook.com).
토큰: 육아(life)는 클라우드 환경의 네트워크 시크릿이 graph.facebook.com 요청에 자동으로 붙임(코드에 토큰 없음).
      키친·홈은 환경 변수 IG_TOKEN(GitHub Actions 가 계정별 시크릿에서 넣음). IGAA… 토큰이면 graph.instagram.com 사용.
사용: ig_post.py post.json
post.json: {"caption": "...", "video_url": "https://...mp4", "cover_url": "https://...jpg"(선택), "share_to_feed": true,
            "ai_generated": true(기본), "trial": true(기본)}
- ai_generated: 실사형 AI(Flow) 영상은 AI 표시 필수. 2026-12-02부터 표시 없으면 새 사람 추천에서 빠짐.
- trial: 시험용 릴스(Trial Reels). 팔로워 아닌 사람에게 먼저 보여 주고 반응 좋으면 자동 정식 게시(SS_PERFORMANCE).
  인스타 조건이 팔로워 200명 이상이라(2026-12-10 시험: 0명 계정은 "Application does not have permission"),
  팔로워가 TRIAL_MIN 이상일 때만 시도하고, 거절되면 일반 릴스로 게시.
"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import accounts

API = "https://graph.facebook.com/v23.0"
IG_ID = "17841415991773293"  # @littlepicks.life 인스타 계정 ID (앱 대시보드 > 액세스 토큰 생성)
TOKEN = os.environ.get("IG_TOKEN")
if TOKEN and TOKEN.startswith("IG"):  # 인스타 로그인 토큰(IGAA…)은 graph.instagram.com
    API = "https://graph.instagram.com/v23.0"


def call(method, path, **params):
    if TOKEN:
        params["access_token"] = TOKEN
    cmd = ["curl", "-s", "-G" if method == "GET" else "-XPOST", f"{API}/{path}"]
    for k, v in params.items():
        cmd += ["--data-urlencode", f"{k}={v}"]
    r = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    if "error" in r:
        raise RuntimeError(r["error"].get("message"))
    return r


def wait_ready(cid, timeout=600):
    end = time.time() + timeout
    while time.time() < end:
        s = call("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            return
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid}: {s}")
        time.sleep(10)
    raise TimeoutError(cid)


TRIAL_MIN = 200


def followers(uid):
    try:
        return int(call("GET", uid, fields="followers_count").get("followers_count") or 0)
    except Exception:
        return 0


def run(p):
    acc = accounts.get()
    uid = acc["ig_id"] or ("me" if TOKEN else IG_ID)
    params = {"media_type": "REELS", "video_url": p["video_url"], "caption": p["caption"],
              "share_to_feed": "true" if p.get("share_to_feed", True) else "false"}
    if p.get("cover_url"):
        params["cover_url"] = p["cover_url"]
    if p.get("ai_generated", True):
        params["is_ai_generated"] = "true"
    if p.get("trial", True) and followers(uid) >= TRIAL_MIN:
        try:
            cid = call("POST", f"{uid}/media", **params,
                       trial_params=json.dumps({"graduation_strategy": "SS_PERFORMANCE"}))["id"]
        except RuntimeError as e:
            print(f"시험용 릴스 거절 → 일반 릴스로 게시: {e}", file=sys.stderr)
            cid = call("POST", f"{uid}/media", **params)["id"]
    else:
        cid = call("POST", f"{uid}/media", **params)["id"]
    wait_ready(cid)
    mid = call("POST", f"{uid}/media_publish", creation_id=cid)["id"]
    link = call("GET", mid, fields="permalink").get("permalink")
    return {"media_id": mid, "permalink": link}


if __name__ == "__main__":
    print(json.dumps(run(json.load(open(sys.argv[1]))), ensure_ascii=False))
