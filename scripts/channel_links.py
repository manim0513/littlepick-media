#!/usr/bin/env python3
"""채널별 쿠팡 링크 만들기 도우미 (만들기는 노트북 내장 브라우저의 파트너스 페이지에서).

1) 할 일 목록:  channel_links.py todo [--since 2026-12-09] > /tmp/todo.json
   products/*.json 중 post_date 가 since 이후이고 아직 채널 링크가 없는 상품 × 채널(ig·threads·page)
   → [{"slug", "account", "channel", "subId", "coupangUrl"}]
2) 파트너스 페이지(partners.coupang.com)에서 docs/CHANNEL_LINKS.md 의 스크립트로 하나씩 생성
   (⚠ 호출 간격 2.5초 이상, 분당 30회 이하. 2026-12-09 분당 50회 초과 경고 1/3 받음)
3) 결과 넣기:  channel_links.py apply /tmp/done.json
   done.json = [{"slug", "channel", "shortUrl"}] → products/<slug>.json "links" 에 저장
   그다음 post_both 가 게시할 때 catalog 로 복사, build_site·build_dm_map 은 바로 반영.
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import coupang_links as cl

ROOT = cl.ROOT


def todo(since):
    out = []
    for f in sorted(glob.glob(f"{ROOT}/products/*.json")):
        p = json.load(open(f))
        if (p.get("post_date") or "") < since or not p.get("productId"):
            continue
        acc = p.get("account") or "life"
        url = f"https://www.coupang.com/vp/products/{p['productId']}"
        q = [f"itemId={p['itemId']}"] if p.get("itemId") else []
        q += [f"vendorItemId={p['vendorItemId']}"] if p.get("vendorItemId") else []
        url += ("?" + "&".join(q)) if q else ""
        have = p.get("links") or {}
        for ch in cl.NEEDED:
            if not have.get(ch):
                out.append({"slug": p["slug"], "account": acc, "channel": ch,
                            "subId": cl.sub_id(acc, ch), "coupangUrl": url})
    return out


def apply(path):
    done = json.load(open(path))
    n = 0
    for d in done:
        url = d.get("shortUrl") or ""
        if d.get("channel") not in cl.CHANNELS or not re.fullmatch(cl.LINK_RE, url):
            print("건너뜀:", d); continue
        f = f"{ROOT}/products/{d['slug']}.json"
        p = json.load(open(f))
        p.setdefault("links", {})[d["channel"]] = url
        err = cl.check(p, d["slug"])
        if err:
            sys.exit("\n".join(err))
        json.dump(p, open(f, "w"), ensure_ascii=False, indent=1); n += 1
    print(json.dumps({"saved": n}, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["todo"]:
        since = a[a.index("--since") + 1] if "--since" in a else "2026-12-09"
        print(json.dumps(todo(since), ensure_ascii=False, indent=1))
    elif a[:1] == ["apply"] and len(a) > 1:
        apply(a[1])
    else:
        sys.exit(__doc__)
