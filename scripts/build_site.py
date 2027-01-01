#!/usr/bin/env python3
"""프로필 링크용 상품 모음 페이지(index.html) 생성.
data/catalog.json(slug → name, desc, link, no) 중 이미 게시된(posts/, ig/posts/) 상품만, 번호 큰 순(새 상품이 위)으로.
no = 상품 고유 번호(처음 게시된 순서로 한 번 붙으면 바뀌지 않음). 인스타 캡션의 "프로필 링크에서 N번"에 씀.
썸네일: thumbs/<slug>.jpg
링크: 채널별 링크(links.page, scripts/coupang_links.py)가 있으면 그것, 없으면 공용 link.
"""
import html, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import accounts
import coupang_links as cl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(acc=None):
    acc = acc or accounts.get()
    ROOT = acc["root"]  # 계정 폴더(육아는 저장소 맨 위)
    cat = json.load(open(f"{ROOT}/data/catalog.json"))
    dirs = []
    for sub in ("posts", "ig/posts", "yt/posts"):
        if os.path.isdir(f"{ROOT}/{sub}"):
            dirs += os.listdir(f"{ROOT}/{sub}")
    dirs = sorted(d for d in dirs if d[:4].isdigit())
    first = []  # 처음 게시된 순서
    for d in dirs:
        slug = d[11:]
        if slug in cat and slug not in first:
            first.append(slug)
    for slug, c in cat.items():  # products/<slug>.json 에서 만든 채널별 링크를 catalog 에 반영
        cl.sync_catalog(c, slug)
    nxt = max([c.get("no", 0) for c in cat.values()] + [0]) + 1
    for slug in first:
        if not cat[slug].get("no"):
            cat[slug]["no"] = nxt; nxt += 1
    json.dump(cat, open(f"{ROOT}/data/catalog.json", "w"), ensure_ascii=False, indent=1)
    # 번호 큰 순(= 새로 소개한 순). 같은 상품을 다시 올려도 자리가 바뀌지 않아 번호 순서가 항상 일정함
    # "from": 2027-01-02 통합 때 옛 계정(키친·홈)에서 옮겨 온 상품(게시 기록은 옛 계정 폴더에 있음)
    posted = sorted({d[11:] for d in dirs if d[11:] in cat} | {s for s, c in cat.items() if c.get("from")}, key=lambda s: -cat[s]["no"])
    cards = []
    for s in posted:
        c = cat[s]; thumb = f"thumbs/{s}.jpg" if os.path.exists(f"{ROOT}/thumbs/{s}.jpg") else ""
        cards.append(f'''<a class="card" href="{html.escape(cl.link_for(c, "page"))}" target="_blank" rel="sponsored noopener">
  <em class="no">{c["no"]}번</em><img src="{thumb}" alt="" loading="lazy" width="96" height="96">
  <div class="txt"><b>{html.escape(c["name"])}</b><span>{html.escape(c["desc"])}</span></div>
  <i>보기 →</i></a>''')
    moved = ('<p class="sub"><a href="../" style="color:inherit;font-weight:700">새 영상과 전체 상품은 리틀픽 모음에서 볼 수 있어요 →</a></p>'
             if acc.get("moved_to") else "")
    soc = accounts.get(acc["moved_to"]) if acc.get("moved_to") else acc  # 숨긴 계정 대신 새 계정으로 연결
    page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{acc["page_title"]}</title>
<meta name="description" content="{acc["page_title"]}">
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
.no{{font-style:normal;font-size:13px;font-weight:800;min-width:34px;text-align:center;background:var(--mark);border-radius:8px;padding:4px 2px}}
.card i{{font-style:normal;font-size:13px;font-weight:700;white-space:nowrap}}
footer{{margin-top:24px;font-size:13px;color:var(--sub)}}footer a{{color:inherit}}
</style></head><body><main>
<h1>{acc["name"]} <em>추천템 모음</em></h1>
<p class="sub">{acc["page_desc"]} 새로 소개한 순서(번호 큰 순)로 모았어요. 게시물에 적힌 번호로 찾아보세요.</p>
<p class="ad">이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>
{moved}
{chr(10).join(cards)}
<footer><a href="https://www.instagram.com/{soc["ig_user"]}/">Instagram</a> · <a href="https://www.threads.com/@{soc["threads_user"]}">Threads</a> · <a href="https://www.youtube.com/{soc["youtube"]}">YouTube</a> @{soc["ig_user"]}</footer>
</main></body></html>'''
    open(f"{ROOT}/index.html", "w").write(page)
    print(f"{acc['rel']}index.html: {len(cards)}개")


if __name__ == "__main__":
    main()
