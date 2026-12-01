#!/usr/bin/env python3
"""유튜브 쇼츠 업로드 (YouTube Data API v3, 재개 가능 업로드).

토큰: GitHub 시크릿 YT_CREDENTIALS({"YT_CLIENT_ID","YT_CLIENT_SECRET","YT_REFRESH_TOKEN"} JSON, Actions 에서 실행)
      또는 환경 변수 YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN. 공개 저장소에 절대 넣지 않음.
      처음 한 번 scripts/yt_auth.py 로 발급.
사용: yt_post.py post.json
post.json: {"title": "... #Shorts", "description": "...", "video_url": "https://...mp4",
            "tags": [...], "privacy": "public", "comment": "대가성 문구 + 링크"(선택)}

- 영상 파일: video_url 이 이 저장소 Pages 주소면 저장소 안 파일을 그대로 씀(컨테이너 프록시가
  github.io 를 막는 경우가 있어서). 아니면 내려받음.
- 쇼츠 판정: 세로 영상 + 3분 이하면 유튜브가 자동으로 쇼츠로 분류(별도 API 설정 없음).
- AI 표시(containsSyntheticMedia)와 '유료 광고 포함'(paidProductPlacement)을 켬. 아동용 아님.
- API 검토(audit) 전의 앱으로 올린 영상은 유튜브가 '비공개'로 잠금. 결과의 privacy 로 확인.
- 댓글은 공개 영상에만 달 수 있음. 고정(pin)은 API에 없어서 유튜브 앱에서 직접.
"""
import json, os, re, subprocess, sys, tempfile, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = "https://manim0513.github.io/littlepick-media/"
API = "https://www.googleapis.com/youtube/v3"
CATEGORY = "26"  # Howto & Style (육아·생활 추천)


def creds():
    """YT_CREDENTIALS(JSON 한 덩어리, GitHub 시크릿) 또는 YT_CLIENT_ID/SECRET/REFRESH_TOKEN 각각."""
    if os.environ.get("YT_CREDENTIALS"):
        for k, v in json.loads(os.environ["YT_CREDENTIALS"]).items():
            os.environ.setdefault(k, v)
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def token():
    creds()
    miss = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if miss:
        raise RuntimeError("유튜브 토큰이 없어요: " + ", ".join(miss))
    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    r = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=30))
    return r["access_token"]


def req(method, url, tok, body=None, headers=None, raw=None):
    h = {"Authorization": f"Bearer {tok}", **(headers or {})}
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    if body is not None:
        h["Content-Type"] = "application/json; charset=UTF-8"
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        resp = urllib.request.urlopen(r, timeout=600)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"YouTube API {e.code}: {e.read().decode()[:500]}")
    return resp


def local_video(url):
    if url.startswith(PAGES):
        p = os.path.join(ROOT, url[len(PAGES):])
        if os.path.exists(p):
            return p, False
    fd, p = tempfile.mkstemp(suffix=".mp4"); os.close(fd)
    if url.startswith(PAGES):  # 작업 브랜치에 없으면 main 의 파일
        r = subprocess.run(["git", "-C", ROOT, "show", f"origin/main:{url[len(PAGES):]}"],
                           stdout=open(p, "wb"), stderr=subprocess.DEVNULL)
        if r.returncode == 0 and os.path.getsize(p) > 0:
            return p, True
    subprocess.run(["curl", "-sfL", "-o", p, url], check=True)
    return p, True


def run(p):
    tok = token()
    meta = {
        "snippet": {"title": p["title"][:100], "description": p.get("description", "")[:5000],
                    "tags": p.get("tags", []), "categoryId": CATEGORY,
                    "defaultLanguage": "ko", "defaultAudioLanguage": "ko"},
        "status": {"privacyStatus": p.get("privacy", "public"), "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True, "embeddable": True},
        "paidProductPlacementDetails": {"hasPaidProductPlacement": True},
    }
    path, tmp = local_video(p["video_url"])
    size = os.path.getsize(path)
    parts = "snippet,status,paidProductPlacementDetails"
    start = req("POST", f"{API.replace('/youtube/v3', '/upload/youtube/v3')}/videos"
                f"?uploadType=resumable&part={parts}&notifySubscribers=true", tok, body=meta,
                headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    up_url = start.headers["Location"]
    with open(path, "rb") as f:
        video = json.load(req("PUT", up_url, tok, raw=f.read(), headers={"Content-Type": "video/mp4"}))
    if tmp:
        os.remove(path)
    vid = video["id"]
    privacy = video.get("status", {}).get("privacyStatus")
    out = {"video_id": vid, "permalink": f"https://www.youtube.com/shorts/{vid}", "privacy": privacy}
    if privacy != p.get("privacy", "public"):
        out["note"] = "유튜브가 비공개로 잠갔어요(API 검토 통과 전 앱). 검토 통과 후부터 공개로 올라가요."
    if p.get("comment") and privacy == "public":
        try:
            c = json.load(req("POST", f"{API}/commentThreads?part=snippet", tok, body={"snippet": {
                "videoId": vid, "topLevelComment": {"snippet": {"textOriginal": p["comment"]}}}}))
            out["comment_id"] = c["id"]
            out["comment_note"] = "고정은 유튜브 앱에서 직접(API에 고정 기능 없음)"
        except RuntimeError as e:
            out["comment_error"] = str(e)[:200]
    return out


if __name__ == "__main__":
    print(json.dumps(run(json.load(open(sys.argv[1]))), ensure_ascii=False))
