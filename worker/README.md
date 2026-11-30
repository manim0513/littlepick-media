# 인스타 댓글 즉시 DM (Cloudflare Worker)

댓글이 달리면 인스타 웹훅이 이 Worker를 부르고, Worker가 바로 카드형 DM(사진·상품명·대가성 문구·바로가기)을 보냅니다.
Claude 사용량이 들지 않고, Cloudflare 무료 플랜(하루 10만 요청)으로 충분합니다.

- 코드: `littlepick-dm.js` (Cloudflare 대시보드 편집기에 붙여넣어 배포)
- 상품 정보: `ig/dm_map.json` (GitHub Pages). `scripts/ig_publish_next.py` 가 게시 후 자동 갱신, 수동은 `python3 scripts/build_dm_map.py`.
  → 새 게시물은 main 에 push 되어 Pages 가 갱신되면(1~2분) 바로 DM 대상이 됩니다.
- 비밀값: `IG_TOKEN`, `VERIFY_TOKEN`, `APP_SECRET` / KV 바인딩: `DM_KV`
- 상태 확인: `https://<worker 주소>/status?key=<VERIFY_TOKEN>`
- Meta 웹훅 콜백 주소: `https://<worker 주소>/webhook`, 필드 `comments` 구독
- 개인정보처리방침(앱 라이브 모드용): https://manim0513.github.io/littlepick-media/privacy.html
