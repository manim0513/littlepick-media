#!/usr/bin/env python3
"""유튜브 업로드 권한(리프레시 토큰) 처음 한 번 발급.

준비: 구글 클라우드 프로젝트에서 YouTube Data API v3 사용 설정, OAuth 동의 화면 '프로덕션'
      (테스트 상태면 리프레시 토큰이 7일 뒤 만료), OAuth 클라이언트 유형 '데스크톱 앱'.
1) YT_CLIENT_ID=... python3 yt_auth.py url
   → 나온 주소를 브라우저에서 열고 유튜브 채널 계정으로 허용.
   → 마지막에 http://localhost:8765/?code=... 로 넘어가며 (웹 클라이언트면 YT_REDIRECT=Pages 주소, '연결할 수 없음'이 떠도 정상.
2) YT_CLIENT_ID=... YT_CLIENT_SECRET=... python3 yt_auth.py code '<그 주소 전체 또는 code 값>'
   → refresh_token 출력. 클라우드 환경 변수 YT_REFRESH_TOKEN 에 저장(저장소에 넣지 말 것).
"""
import json, os, sys, urllib.parse, urllib.request

REDIRECT = os.environ.get("YT_REDIRECT", "http://localhost:8765/")
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"

if sys.argv[1] == "url":
    print("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "redirect_uri": REDIRECT, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent"}))
else:
    code = sys.argv[2]
    if "code=" in code:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query)["code"][0]
    data = urllib.parse.urlencode({"code": code, "client_id": os.environ["YT_CLIENT_ID"],
                                   "client_secret": os.environ["YT_CLIENT_SECRET"],
                                   "redirect_uri": REDIRECT, "grant_type": "authorization_code"}).encode()
    r = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=30))
    print(json.dumps({"refresh_token": r.get("refresh_token"), "scope": r.get("scope")}, indent=1))
