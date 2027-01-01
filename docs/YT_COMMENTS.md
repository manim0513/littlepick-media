# 유튜브 쇼츠 댓글 자동 꺼짐 대응

## 무엇이 일어나나
- 육아 채널(@littlepicks_life)에서 **아이가 나오는 쇼츠**는 유튜브가 업로드 몇 시간~하루 뒤 댓글을 '꺼짐'으로 바꿉니다(미성년자 보호 자동 조치).
- 업로드 값(`selfDeclaredMadeForKids=false`, 시청자층 '아동용 아님')은 정상이고, 경고·정책 위반 표시도 없습니다. 키친·홈 채널은 해당 없음.
- 유튜브 고객센터: 채널 운영자가 다시 켤 수 있고, 아이가 나오는 영상은 새 댓글을 보류·검토하라고 권장합니다. 다시 켠 영상은 그 뒤로 켜진 채 유지됩니다(12/6~7 영상 확인).
- YouTube Data API 에는 댓글을 켜는 기능이 없어, **스튜디오(내장 브라우저, littlepicks.life 구글 계정 authuser=1)**에서만 켤 수 있습니다.

## 점검(하루 1번, 노트북 켜져 있을 때)
1. 최근 14일 영상 id 모으기: `yt/posts/*/result.json`, `kitchen/yt/posts/*/result.json`, `home/yt/posts/*/result.json` 의 `video_id`.
2. 내장 브라우저로 `https://www.youtube.com/feed/history` 를 연 뒤(/about/ 은 about.youtube 로 넘어가 전부 OFF 로 잘못 나옴) 아래 JS 실행(ids 배열만 바꿈). 결과가 `OFF` 인 영상만 고칩니다.
```js
const ids=[/* video_id 들 */];const o={};
for(const v of ids){const h=await fetch('/watch?v='+v).then(r=>r.text());
 o[v]=/"targetId":"comments-section"/.test(h)?"on":"OFF";}
o
```
   - 주의: 페이지 안의 '댓글이 사용 중지되었습니다' 문자열은 꺼짐 여부와 무관하게 항상 들어 있어 판별에 쓰면 안 됩니다. `comments-section` 유무로 판별.

## 다시 켜기(영상마다)
1. `https://studio.youtube.com/video/<video_id>/edit` 로 이동, 3초 대기.
2. 아래 JS 실행 → 결과가 `["…", "댓글 꺼짐", "댓글 켜짐", "검토 기본", "true"]` 이면 저장 완료.
```js
const w=ms=>new Promise(r=>setTimeout(r,ms));
for(let i=0;i<20&&!document.querySelector('#enablement-state-select');i++){const t=[...document.querySelectorAll('#toggle-button')].find(e=>e.offsetParent&&/자세히 보기/.test(e.innerText)); if(t)t.click(); await w(500);} await w(800);
const item=t=>[...document.querySelectorAll('tp-yt-paper-item')].find(e=>e.getClientRects().length&&e.innerText.trim().startsWith(t));
const pick=async(sel,txt)=>{const s=document.querySelector(sel);if(s.innerText.includes(txt))return;s.scrollIntoView({block:'center'});if(!item(txt))s.querySelector('ytcp-dropdown-trigger').click();for(let k=0;k<12&&!item(txt);k++)await w(250);if(!item(txt))throw new Error('항목 없음: '+txt);await w(300);item(txt).click();await w(800);};
const before=document.querySelector('#enablement-state-select').innerText.replace(/\s+/g,' ');
await pick('#enablement-state-select','켜짐'); await pick('#moderation-type-select','기본');
const b=[...document.querySelectorAll('#save')].find(e=>e.offsetParent); b.click(); await w(5000);
[location.pathname, before, document.querySelector('#enablement-state-select').innerText.replace(/\s+/g,' '), document.querySelector('#moderation-type-select').innerText.replace(/\s+/g,' '), b.getAttribute('aria-disabled')]
```
   - `항목 없음` 오류가 나면: 메뉴는 열렸지만 화면이 아직 안 그려진 것. **스크린샷을 한 번 찍고(화면이 그려짐) 같은 JS 를 그대로 다시 실행**하면 이어서 저장됩니다(12/26 확인). 그래도 안 되면 스크린샷 화면에서 직접 클릭.
3. 다 고친 뒤 점검 JS 를 다시 돌려 모두 `on` 인지 확인하고, 해당 `result.json` 의 `comments` 를 `"on"` 으로 맞춥니다.

## 기록
- 2026-12-08: 12/6~7 영상 4개 꺼짐 → 사용자가 켬.
- 2026-12-16: 12/8~12/14 육아 영상 14개 전부 꺼짐(키친·홈 18개는 정상) → Claude가 스튜디오에서 모두 켬(검토 '기본'), 공개 페이지에서 켜짐 확인.
- 2026-12-26: 최근 영상 65개(육아 23·키친 21·홈 21) 점검, 육아 2개(12/24 미끄럼방지 컵, 12/25 토끼 카레 틀) 꺼짐 → 다시 켬, 공개 페이지에서 켜짐 확인.
- 2026-12-28: 12/13~12/26 영상 48개(채널마다 16개) 점검, 육아 1개(12/26 꿀벌 쿠션) 꺼짐 → 다시 켬, 공개 페이지에서 켜짐 확인.
- 2026-12-29: 12/15~12/28 영상 40개 점검, 육아 1개(12/28 고양이 발 비누) 꺼짐 → 다시 켬, 공개 페이지에서 켜짐 확인. 아이가 나오지 않는 영상도 육아 채널에서는 꺼질 수 있음.
- 2026-12-30: 12/16~12/29 영상 41개 점검, 모두 켜짐.
- 2027-01-01: 12/18~12/31 영상 28개 점검, 육아 1개(12/31 저금통 강아지) 꺼짐 → 다시 켬, 공개 페이지에서 켜짐 확인.
- 2027-01-02: 12/19~1/1 영상 26개 점검, 모두 켜짐.
