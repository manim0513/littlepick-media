# 채널별 쿠팡 링크 (채널 아이디 subId)

같은 상품이라도 **계정 × 채널**마다 채널 아이디(subId)가 다른 파트너스 링크를 씁니다.
파트너스 리포트에서 어디서 클릭·구매됐는지 나눠 보기 위해서이고, 수수료·수익은 똑같습니다.

| 채널 | 쓰는 곳 | subId (life / kitchen / home) |
|---|---|---|
| ig | 인스타 댓글 → 카드 DM | lifeinsta / kitcheninsta / homeinsta |
| threads | Threads 댓글 | lifethreads / kitchenthreads / homethreads |
| page | 프로필 모음 페이지(인스타·Threads·쇼츠 프로필 링크) | lifepage / kitchenpage / homepage |

쇼츠 댓글(yt)은 꺼져 있어 따로 만들지 않고 page 링크를 씁니다.

2027-01-02 통합: 새 링크는 life 아이디로만 만듭니다. 이미 만든 kitchen·home 링크는 그대로 쓰고, 리포트에서는 합산해서 봅니다.

## 저장 위치
- `products/<slug>.json` → `"links": {"ig": "...", "threads": "...", "page": "..."}` (원본)
- `post_both.py` 가 게시할 때 `<계정>/data/catalog.json` 에 복사. `build_site`(모음 페이지)·`build_dm_map`(DM)은 products 에 링크가 생기면 이미 게시된 상품도 다음 빌드부터 새 링크를 씀.
- 공용 `"link"` 는 그대로 둡니다. 채널 링크가 없으면 전처럼 공용 링크를 씁니다. 대기열 spec 의 `coupang_link` 도 공용 링크 그대로.
- Threads 댓글은 이미 달린 것은 바뀌지 않습니다(새 게시물부터).

## 만드는 순서 (주간 상품 준비 때 같이)
⚠ 파트너스 웹 API 는 **2.5초 이상 간격(분당 30회 이하)**. 2026-12-09 "분당 50회 초과" 경고 1/3 받음(3회면 이용 제한).

1. 컨테이너: `python3 scripts/channel_links.py todo > /tmp/todo.json` (상품 × 3채널 목록)
2. 노트북 내장 브라우저 partners.coupang.com 탭에서 아래 스크립트 실행(todo 내용을 `TODO` 에 붙여 넣음).
   - 채널 아이디는 파트너스 '채널 아이디 관리'(계정 메뉴 → /affiliate/sub-ids)에 **먼저 등록**돼 있어야 함(8~20자 영문·숫자, 개수 상한 있음).
   - 링크 생성 API(`/api/v1/url/any`)에는 subId 파라미터가 없고, 사이트가 **`x-sub-id` 헤더**(화면 위 채널 아이디 선택값, sessionStorage `currentSubId`)로 보냄. 로그인 토큰은 `x-token` 헤더(쿠키 AFATK).
   - 처음 한 번은 1개만 만들어 단축 링크 최종 주소에 `subid=<subId>` 가 붙는지 확인.
3. 결과 JSON 을 `/tmp/done.json` 에 저장 → `python3 scripts/channel_links.py apply /tmp/done.json` → main push.

```js
const TODO = [/* todo.json 내용 */];
const tok = (document.cookie.match(/AFATK=([^;]+)/) || [])[1] || "";
const done = [];
for (const t of TODO) {
  const r = await fetch(`/api/v1/url/any?coupangUrl=${encodeURIComponent(t.coupangUrl)}`,
                        { headers: { "x-token": tok, "x-sub-id": t.subId } });
  const j = await r.json();
  if (r.status === 429 || j.rCode === "429") { console.log("한도 경고, 멈춤", j); break; }
  done.push({ slug: t.slug, channel: t.channel, subId: t.subId, shortUrl: j.data && j.data.shortUrl });
  await new Promise(res => setTimeout(res, 2500));
}
JSON.stringify(done);
```
