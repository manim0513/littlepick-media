# littlepick-media

리틀픽(@littlepicks.life) 쿠팡파트너스 콘텐츠 자동화 저장소. 규칙은 [docs/RULEBOOK.md](docs/RULEBOOK.md) 하나가 기준입니다.

## 지금 쓰는 흐름 (2026-12-01~)
영상 하나 → 인스타 릴스 + Threads + 유튜브 쇼츠 동시 게시: `python3 scripts/post_both.py specs/both/<slug>.json [--dry-run]`

| 채널 | 링크가 나가는 곳 |
|---|---|
| Threads | 내 첫 댓글(대가성 문구 + 쿠팡 링크 1개) |
| 인스타 | 댓글 단 사람에게 즉시 카드 DM (`worker/`, Cloudflare Worker가 `ig/dm_map.json` 읽음) |
| 유튜브 쇼츠 | 링크가 안 눌려서 "채널 프로필 링크 → 상품 모음 N번" |
| 상품 모음 페이지 | `index.html` (GitHub Pages), 번호 = `data/catalog.json` 의 no |

- 쿠팡 링크는 모두 `data/catalog.json` 의 파트너스 단축 링크(`link.coupang.com/a/...`) 하나로 통일. post_both 가 게시 전에 검사합니다.
- 게시 뒤 반드시 main 에 push (DM 서버·모음 페이지·유튜브 업로드가 main 기준).

## 폴더
- `data/catalog.json` 상품 번호·이름·링크 / `specs/both/` 동시 게시 원고 / `videos/` 영상
- `posts/` Threads 기록, `ig/posts/` 인스타 기록, `yt/` 유튜브 대기열·기록
- `queue/` 옛 Threads 전용 대기열(예약 꺼져 있음, 새 게시에는 안 씀)

토큰은 저장소에 두지 않습니다.
