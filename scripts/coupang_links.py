#!/usr/bin/env python3
"""채널별 쿠팡 파트너스 링크(채널 아이디 subId 꼬리표).

같은 상품이라도 채널마다 subId 가 다른 링크를 만들어 두면, 파트너스 리포트에서
어느 계정·어느 채널에서 클릭·구매됐는지 따로 보임. 수수료·수익은 똑같음.

채널(4개):
  ig      인스타 댓글 → 카드 DM (ig/dm_map.json)
  threads Threads 댓글 링크
  page    프로필 모음 페이지(인스타·Threads·쇼츠 프로필 링크에서 들어옴)
  yt      쇼츠 댓글(댓글이 막혀 있으면 안 쓰임) — 없으면 page 링크를 씀

subId 이름 = <계정><채널이름>, 예: lifeinsta, kitchenthreads, homepage
  (파트너스 규칙: 8~20자 영문·숫자. 파트너스 '채널 아이디 관리'에 먼저 등록해야 쓸 수 있음)

어디에 적나:
  products/<slug>.json   "links": {"ig": "...", "threads": "...", "page": "..."}  ← 링크를 만든 곳(원본)
  <계정>/data/catalog.json 의 상품에도 같은 "links" (post_both 가 게시할 때 products 에서 복사)
  "link"(옛 공용 링크)는 그대로 둠: links 에 없는 채널은 link 로 대신함 → links 가 없어도 전처럼 동작.
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANNELS = ("ig", "threads", "page", "yt")
NEEDED = ("ig", "threads", "page")  # 새로 만들 채널(yt 는 쇼츠 댓글이 꺼져 있어 page 로 대신)
FALLBACK = {"yt": "page"}
LINK_RE = r"https://link\.coupang\.com/a/[A-Za-z0-9]+"


SUB_NAME = {"ig": "insta", "threads": "threads", "page": "page", "yt": "shorts"}


def sub_id(account, channel):
    """파트너스 채널 아이디(8~20자). 예: sub_id('kitchen', 'ig') == 'kitcheninsta'"""
    return f"{account}{SUB_NAME[channel]}"


def product_links(slug):
    try:
        return json.load(open(f"{ROOT}/products/{slug}.json")).get("links") or {}
    except FileNotFoundError:
        return {}


def link_for(entry, channel):
    """catalog 상품 한 개(entry)에서 그 채널에 쓸 링크. 채널 링크가 없으면 공용 link."""
    links = entry.get("links") or {}
    return links.get(channel) or links.get(FALLBACK.get(channel, "")) or entry.get("link")


def sync_catalog(entry, slug):
    """products/<slug>.json 의 links 를 catalog 상품에 복사. 바뀌었으면 True."""
    links = product_links(slug)
    if links and entry.get("links") != {**entry.get("links", {}), **links}:
        entry["links"] = {**entry.get("links", {}), **links}
        return True
    return False


def check(entry, slug):
    """링크 형식 검사: 모두 파트너스 단축 링크, 채널끼리 서로 다름."""
    err = []
    links = entry.get("links") or {}
    for ch, url in links.items():
        if ch not in CHANNELS:
            err.append(f"{slug} links 에 모르는 채널 '{ch}' 가 있어요(가능: {', '.join(CHANNELS)})")
        if not re.fullmatch(LINK_RE, url or ""):
            err.append(f"{slug} {ch} 링크가 파트너스 단축 링크가 아니에요: {url}")
    vals = [v for v in links.values() if v]
    if len(set(vals)) != len(vals):
        err.append(f"{slug} 채널별 링크 중 똑같은 것이 있어요(subId 를 다르게 만들었는지 확인)")
    return err
