#!/usr/bin/env python3
"""프로필 링크용 상품 모음 페이지(index.html) 생성.
data/catalog.json(slug → name, desc, link) 중 이미 게시된(posts/) 상품만, 최신순으로.
썸네일: thumbs/<slug>.jpg
"""
import html, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    cat = json.load(open(f"{ROOT}/data/catalog.json"))
    posted = []
    for d in sorted(os.listdir(f"{ROOT}/posts"), reverse=True):
        slug = d[11:]
        if slug in cat and slug not in posted:
            posted.append(slug)
    cards = []
    for s in posted:
        c = cat[s]; thumb = f"thumbs/{s}.jpg" if os.path.exists(f"{ROOT}/thumbs/{s}.jpg") else ""
        cards.append(f'''<a class="card" href="{html.escape(c["link"])}" target="_blank" rel="sponsored noopener">
  <img src="{thumb}" alt="" loading="lazy" width="96" height="96">
  <div class="txt"><b>{html.escape(c["name"])}</b><span>{html.escape(c["desc"])}</span></div>
  <i>보기 →</i></a>''')
    page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>리틀픽 추천템 모음</title>
<meta name="description" content="리틀픽이 소개한 육아·생활 추천템 모음">
<style>
:root{{--bg:#fff;--ink:#191919;--sub:#8a847e;--line:#eee;--mark:#ffe24d}}
@media (prefers-color-scheme:dark){{:root{{--bg:#121212;--ink:#f2f2f2;--sub:#9a958f;--line:#2a2a2a;--mark:#8a6f00}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
main{{max-width:560px;margin:0 auto;padding:24px 16px 48px}}
h1{{font-size:24px;margin:8px 0 4px}}h1 em{{font-style:normal;background:linear-gradient(transparent 55%,var(--mark) 55%)}}
.sub{{color:var(--sub);font-size:14px;margin:0 0 6px}}.ad{{color:var(--sub);font-size:12px;line-height:1.5;margin:0 0 18px}}
.card{{display:flex;align-items:center;gap:14px;padding:12px 0;border-bottom:1px solid var(--line);color:inherit;text-decoration:none}}
.card img{{width:96px;height:96px;border-radius:14px;object-fit:cover;flex:none;background:var(--line)}}
.txt{{flex:1;min-width:0;display:flex;flex-direction:column;gap:4px}}.txt b{{font-size:16px}}.txt span{{color:var(--sub);font-size:14px}}
.card i{{font-style:normal;font-size:13px;font-weight:700;white-space:nowrap}}
footer{{margin-top:24px;font-size:13px;color:var(--sub)}}footer a{{color:inherit}}
</style></head><body><main>
<h1>리틀픽 <em>추천템 모음</em></h1>
<p class="sub">스레드에서 소개한 육아·생활템, 최신순으로 모아뒀어</p>
<p class="ad">이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>
{chr(10).join(cards)}
<footer><a href="https://www.threads.com/@littlepicks.life">@littlepicks.life</a></footer>
</main></body></html>'''
    open(f"{ROOT}/index.html", "w").write(page)
    print(f"index.html: {len(cards)}개")


if __name__ == "__main__":
    main()
