#!/usr/bin/env python3
"""인스타 댓글 → 쿠팡 링크 DM 자동 발송 (Private Replies).

ig/posts/*/post.json 의 coupang_link 와 result.json 의 media_id 를 보고
최근 7일 안에 달린 댓글(하트·이모지 등 아무 댓글)의 작성자에게 DM 1회를 보냄.
같은 사람이 같은 게시물에 여러 번 댓글을 달아도 DM은 1번만 보냄.
post.json 에 dm_keyword 가 있으면 그 단어가 들어간 댓글에만 보냄(선택).
보낸 댓글은 ig/dm_state.json 에 기록해 중복 발송을 막음.
인스타 규칙: 댓글 1개당 DM 1회, 댓글 작성 후 7일 이내만 가능.
토큰은 네트워크 시크릿이 graph.facebook.com 요청에 자동으로 붙임(코드에 토큰 없음).
사용: ig_dm_replies.py [--dry-run]
"""
import datetime, glob, json, os, subprocess, sys

API = "https://graph.facebook.com/v23.0"
IG_ID = "17841415991773293"  # @littlepicks.life
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = f"{ROOT}/ig/dm_state.json"
WINDOW = datetime.timedelta(days=7)
DRY = "--dry-run" in sys.argv

DISCLOSURE = "쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다"
PAGES = "https://manim0513.github.io/littlepick-media"
# 카드가 안 될 때 보내는 글자 DM
MSG = ("댓글 남겨주셔서 감사해요! 말씀하신 제품 링크예요 👇\n{link}\n\n(" + DISCLOSURE + ")")
CATALOG = {}


def card(slug, link):
    """상품 사진 + 이름 + 대가성 문구 + '바로가기' 버튼 카드 (Instagram generic template)."""
    info = CATALOG.get(slug, {})
    el = {"title": (info.get("name") or "추천 제품")[:80], "subtitle": DISCLOSURE[:80],
          "buttons": [{"type": "web_url", "url": link, "title": "바로가기"}]}
    if os.path.exists(f"{ROOT}/thumbs/{slug}.jpg"):
        el["image_url"] = f"{PAGES}/thumbs/{slug}.jpg"
    return {"attachment": {"type": "template", "payload": {"template_type": "generic", "elements": [el]}}}


def curl(args):
    out = subprocess.run(["curl", "-s"] + args, capture_output=True, text=True, check=True).stdout
    r = json.loads(out)
    if "error" in r:
        raise RuntimeError(r["error"].get("message"))
    return r


def get(path, **params):
    a = ["-G", f"{API}/{path}"]
    for k, v in params.items():
        a += ["--data-urlencode", f"{k}={v}"]
    return curl(a)


def get_all(path, **params):
    r = get(path, **params)
    items = r.get("data", [])
    while r.get("paging", {}).get("next"):
        r = curl([r["paging"]["next"]])
        items += r.get("data", [])
    return items


def send(uid, cid, message):
    body = {"recipient": {"comment_id": cid}, "message": message}
    return curl(["-XPOST", f"{API}/{uid}/messages", "-H", "Content-Type: application/json",
                 "-d", json.dumps(body, ensure_ascii=False)])


def ts(s):  # 2026-11-27T08:00:00+0000
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


def norm(s):
    return "".join(s.split()).lower()


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"replied": {}}
    me = get(IG_ID, fields="id,username")
    uid, myname = IG_ID, me.get("username")

    global CATALOG
    try:
        CATALOG = json.load(open(f"{ROOT}/data/catalog.json"))
    except FileNotFoundError:
        CATALOG = {}
    sent, skipped, errors = [], 0, []
    done_users = {(v.get("media"), v.get("user")) for v in state["replied"].values()}
    for d in sorted(glob.glob(f"{ROOT}/ig/posts/*/")):
        try:
            post = json.load(open(f"{d}post.json"))
            res = json.load(open(f"{d}result.json"))
        except FileNotFoundError:
            continue
        kw, link, mid = post.get("dm_keyword"), post.get("coupang_link"), res.get("media_id")
        slug = os.path.basename(d.rstrip("/")).split("-", 3)[-1]  # 2026-11-27-<slug>
        if not (link and mid):
            continue
        try:
            comments = get_all(f"{mid}/comments", fields="id,text,timestamp,from,username", limit=50)
        except RuntimeError as e:
            if "does not exist" in str(e):  # 삭제·보관한 게시물은 건너뜀
                continue
            raise
        for c in comments:
            cid = c["id"]
            who = (c.get("from") or {}).get("username") or c.get("username")
            if cid in state["replied"] or who == myname:
                continue
            if (mid, who) in done_users:
                continue
            if now - ts(c["timestamp"]) > WINDOW:
                continue
            if kw and norm(kw) not in norm(c.get("text", "")):
                skipped += 1
                continue
            if DRY:
                sent.append({"comment": cid, "user": who, "dry_run": True, "card": card(slug, link)}); continue
            try:
                kind = "card"
                try:
                    r = send(uid, cid, card(slug, link))
                except RuntimeError as ce:
                    if "permission" in str(ce).lower():
                        raise
                    kind = f"text (card failed: {ce})"
                    r = send(uid, cid, {"text": MSG.format(link=link)})
                state["replied"][cid] = {"user": who, "media": mid, "at": now.isoformat(timespec="seconds"),
                                         "message_id": r.get("message_id"), "kind": kind[:4]}
                sent.append({"comment": cid, "user": who, "kind": kind})
                done_users.add((mid, who))
            except RuntimeError as e:
                errors.append({"comment": cid, "error": str(e)})
                if "permission" in str(e).lower():
                    break

    if not DRY:
        json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"sent": sent, "skipped": skipped, "errors": errors}, ensure_ascii=False))


if __name__ == "__main__":
    main()
