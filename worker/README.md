# 인스타 댓글 즉시 DM (Cloudflare Worker)

댓글이 달리면 인스타 웹훅이 이 Worker를 부르고, Worker가 바로 카드형 DM(사진·상품명·대가성 문구·바로가기)을 보냅니다.
Claude 사용량이 들지 않고, Cloudflare 무료 플랜(하루 10만 요청)으로 충분합니다.

- 코드: `littlepick-dm.js`. main 에 push 하면 GitHub Actions(`.github/workflows/deploy-worker.yml`)가 자동 배포(Actions 탭에서 수동 실행도 가능)
- 상품 정보: `ig/dm_map.json` (GitHub Pages). `scripts/ig_publish_next.py` 가 게시 후 자동 갱신, 수동은 `python3 scripts/build_dm_map.py`.
  → 새 게시물은 main 에 push 되어 Pages 가 갱신되면(1~2분) 바로 DM 대상이 됩니다.
- GitHub 저장소 시크릿: `CLOUDFLARE_API_TOKEN`(Cloudflare '편집 Workers' 템플릿 토큰), `IG_TOKEN`, `IG_APP_SECRET`, `DM_VERIFY_TOKEN` → 배포 때 Worker 비밀값 `IG_TOKEN`/`APP_SECRET`/`VERIFY_TOKEN` 으로 들어감. KV `DM_KV`(이름 littlepick-dm)는 자동 생성
- 상태 확인: `https://<worker 주소>/status?key=<VERIFY_TOKEN>`
- Meta 웹훅 콜백 주소: `https://<worker 주소>/webhook`, 필드 `comments` 구독
- 개인정보처리방침(앱 라이브 모드용): https://manim0513.github.io/littlepick-media/privacy.html
