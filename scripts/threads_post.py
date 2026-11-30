#!/usr/bin/env python3
"""Threads 게시: 본문(+영상/이미지) 게시 후 본인 답글로 링크 게시.
토큰은 클라우드 환경의 네트워크 시크릿이 graph.threads.net 요청에 자동으로 붙임(코드에 토큰 없음).
사용: threads_post.py post.json
post.json: {"text": "...", "video_url": "https://..." | "image_url": "https://..." | "carousel": ["https://...jpg", ...], "reply": "..."}
"""
import json, subprocess, sys, time

API = "https://graph.threads.net/v1.0"

def call(method, path, **params):
    cmd = ["curl", "-s", "-G" if method == "GET" else "-XPOST", f"{API}/{path}"]
    for k, v in params.items():
        cmd += ["--data-urlencode", f"{k}={v}"]
    r = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    if "error" in r:
        raise RuntimeError(r["error"].get("message"))
    return r

def wait_ready(cid, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        s = call("GET", cid, fields="status,error_message")
        if s.get("status") == "FINISHED":
            return
        if s.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid}: {s}")
        time.sleep(5)
    raise TimeoutError(cid)

def publish(params):
    cid = call("POST", "me/threads", **params)["id"]
    wait_ready(cid)
    return call("POST", "me/threads_publish", creation_id=cid)["id"]

def run(p):
    main_params = {"text": p["text"]}
    if p.get("carousel"):  # 이미지 2~20장
        kids = []
        for url in p["carousel"]:
            cid = call("POST", "me/threads", media_type="IMAGE", image_url=url, is_carousel_item="true")["id"]
            kids.append(cid)
        for cid in kids:
            wait_ready(cid)
        main_params.update(media_type="CAROUSEL", children=",".join(kids))
    elif p.get("video_url"):
        main_params.update(media_type="VIDEO", video_url=p["video_url"])
    elif p.get("image_url"):
        main_params.update(media_type="IMAGE", image_url=p["image_url"])
    else:
        main_params.update(media_type="TEXT")
    topic = p.get("topic") or ("육아" if p.get("style") == "T" else "육아템")
    try:  # 주제 태그(글당 1개)로 주제 피드 노출
        post_id = publish({**main_params, "topic_tag": topic})
    except RuntimeError as e:
        if "topic" not in str(e).lower():
            raise
        post_id = publish(main_params)
    reply_id = None
    if p.get("reply"):
        time.sleep(10)
        reply_id = publish({"media_type": "TEXT", "text": p["reply"], "reply_to_id": post_id})
    link = call("GET", post_id, fields="permalink").get("permalink")
    return {"post_id": post_id, "reply_id": reply_id, "permalink": link}

if __name__ == "__main__":
    print(json.dumps(run(json.load(open(sys.argv[1]))), ensure_ascii=False))
