#!/usr/bin/env python3
"""게시 요청(<계정>/outbox/*.json)을 계정별 토큰으로 처리 (GitHub Actions: post-account.yml).
키친·홈 + 육아(life, 2026-12-18~ 게시 회차를 Actions 로 옮김, 시크릿 THREADS_TOKEN_LIFE·IG_TOKEN·YT_CREDENTIALS).
육아 요청 파일은 저장소 맨 위 outbox/ 에 둠.

--take <계정> --moved: 통합(2027-01-02) 때 옛 계정에서 옮기는 영상 대기열 specs/both/moved/ 에서 꺼냄.
  옛 계정을 숨겨 옛 릴스가 안 보이므로 인스타·Threads·유튜브 모두 올림.
--take <계정>: 예약 시간에 <계정>/specs/both/ready/ 의 맨 앞 spec(이름순, <YYYYMMDD>-<n>-<slug>.json)을
  <계정>/specs/both/<slug>.json 으로 옮기고 요청 파일을 만든 뒤 바로 처리. 오늘 날짜보다 미래인 spec 은 꺼내지 않음.
요청 파일: {"spec": "kitchen/specs/both/<slug>.json", "only": null|"ig"|"threads"|"yt"}
계정 시크릿(THREADS_TOKEN_<X>, IG_TOKEN_<X>, YT_CREDENTIALS_<X>)을 THREADS_TOKEN, IG_TOKEN, YT_CREDENTIALS 로 넘겨
post_both.py 를 돌림. 성공한 요청 파일은 지우고, 실패하면 남겨서 다음 push 때 다시 시도.
없는 토큰의 채널은 건너뜀(예: 유튜브 토큰이 아직 없으면 인스타·Threads 만).
"""
import glob, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import accounts

ROOT = accounts.REPO
# 숨긴 계정(accounts.json hidden, 2027-01-02 키친·홈)은 게시·토큰 점검에서 뺌
ACTIVE = [n for n in ("life", "kitchen", "home") if not accounts.get(n).get("hidden")]


def secret_env(name):
    """계정 시크릿 환경 변수(THREADS_TOKEN_<X> 등, 육아는 _LIFE)를 THREADS_TOKEN·IG_TOKEN·YT_CREDENTIALS 로."""
    sec = accounts.get(name)["secret"] or "LIFE"
    return {k: os.environ[f"{k}_{sec}"] for k in ("THREADS_TOKEN", "IG_TOKEN", "YT_CREDENTIALS")
            if os.environ.get(f"{k}_{sec}")}


def subscribe_comments(token):
    """인스타 댓글 웹훅 구독을 켬(이미 켜져 있어도 그대로). 즉시 DM 서버가 이 계정 댓글을 받게 함."""
    if not token or not token.startswith("IG"):
        return
    r = subprocess.run(["curl", "-s", "-XPOST", "https://graph.instagram.com/v23.0/me/subscribed_apps",
                        "--data-urlencode", "subscribed_fields=comments",
                        "--data-urlencode", f"access_token={token}"], capture_output=True, text=True)
    print("댓글 웹훅 구독:", (r.stdout or r.stderr)[:200])


def check(name, env):
    """토큰이 살아 있는지와 어느 계정에 연결됐는지만 확인(게시 없음, 토큰은 출력 안 함)."""
    import urllib.parse, urllib.request
    acc = accounts.get(name)
    ok = True

    def get(url, **q):
        try:
            return json.load(urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=30))
        except Exception as e:
            return {"error": getattr(e, "read", lambda: str(e).encode())()[:200].decode("utf-8", "replace")}
    if env.get("THREADS_TOKEN"):
        r = get("https://graph.threads.net/v1.0/me", fields="username", access_token=env["THREADS_TOKEN"])
        print(f"[{name}] Threads:", r.get("username") or r)
        ok = ok and r.get("username") == acc.get("threads_user")
    if env.get("IG_TOKEN"):
        t = env["IG_TOKEN"]
        api = "https://graph.instagram.com/v23.0" if t.startswith("IG") else "https://graph.facebook.com/v23.0"
        r = get(f"{api}/{acc['ig_id'] or 'me'}", fields="username", access_token=t)
        print(f"[{name}] 인스타({t[:4]}…):", r.get("username") or r)
        ok = ok and r.get("username") == acc.get("ig_user")
    if env.get("YT_CREDENTIALS"):
        c = json.loads(env["YT_CREDENTIALS"])
        try:
            data = urllib.parse.urlencode({"client_id": c["YT_CLIENT_ID"], "client_secret": c["YT_CLIENT_SECRET"],
                                           "refresh_token": c["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
            at = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=30))["access_token"]
            req = urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                                         headers={"Authorization": "Bearer " + at})
            ch = json.load(urllib.request.urlopen(req, timeout=30))["items"][0]
            print(f"[{name}] 유튜브:", ch["snippet"]["title"], ch["id"])
        except Exception as e:
            print(f"[{name}] 유튜브 확인 실패:", e)
            ok = False
    return ok


def take(name, folder="ready"):
    """대기열(specs/both/<folder>) 맨 앞 spec 을 꺼내 outbox 요청으로 만듦. 꺼낼 게 없으면 False."""
    import datetime
    acc = accounts.get(name)
    kst = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=9)
    ready = sorted(glob.glob(f"{acc['root']}/specs/both/{folder}/*.json"))
    ready = [f for f in ready if os.path.basename(f)[:8] <= f"{kst:%Y%m%d}"]
    if not ready:
        print(f"[{name}] 게시할 영상이 대기열에 없어요"); return False
    src = ready[0]
    slug = json.load(open(src))["slug"]
    dst = f"{acc['root']}/specs/both/{slug}.json"
    subprocess.run(["git", "-C", ROOT, "mv", "-f", src, dst], check=True)
    os.makedirs(f"{acc['root']}/outbox", exist_ok=True)
    json.dump({"spec": os.path.relpath(dst, ROOT), "only": None},
              open(f"{acc['root']}/outbox/{kst:%Y-%m-%d-%H%M}-{slug}.json", "w"), ensure_ascii=False, indent=1)
    print(f"[{name}] 대기열에서 꺼냄: {os.path.basename(src)}")
    return True


def main():
    args = sys.argv[1:]
    if "--check-all" in args:
        # 매일 아침 토큰 점검: 시크릿이 있는 계정·채널을 조회해서 하나라도 끊겼으면 실패로 끝냄
        bad = []
        for name in ACTIVE:
            env = secret_env(name)
            if env and not check(name, env):
                bad.append(name)
        if bad:
            print("::error::토큰 점검 실패:", ", ".join(bad), "(위 로그에서 어느 채널인지 확인)")
            sys.exit(1)
        print("토큰 점검: 모두 정상")
        return
    if "--take" in args:
        take(args[args.index("--take") + 1], "moved" if "--moved" in args else "ready")
    fails = 0
    for name in ACTIVE:
        acc = accounts.get(name)
        boxes = sorted(glob.glob(f"{acc['root']}/outbox/*.json"))
        env = dict(os.environ, LP_ACCOUNT=name)
        for k in ("THREADS_TOKEN", "IG_TOKEN", "YT_CREDENTIALS"):
            env.pop(k, None)
        env.update(secret_env(name))
        if name == "life" and not boxes:
            continue  # 육아 토큰 점검은 --check-all 에서
        if not boxes:
            if "--take" not in args:  # 수동 실행인데 보낼 게 없으면 토큰 점검만
                check(name, env)
            continue
        have = {"threads": "THREADS_TOKEN" in env, "ig": "IG_TOKEN" in env, "yt": "YT_CREDENTIALS" in env}
        print(f"[{name}] 토큰:", have)
        if not (have["threads"] or have["ig"]):
            print(f"[{name}] 인스타·Threads 토큰이 없어서 요청을 남겨 둬요"); fails += 1; continue
        subscribe_comments(env.get("IG_TOKEN"))
        for box in boxes:
            req = json.load(open(box))
            o = req.get("only")
            onlys = ([o] if isinstance(o, str) else list(o)) if o else [c for c in ("ig", "threads", "yt") if have[c]]
            try:
                spec = json.load(open(os.path.join(ROOT, req["spec"])))
            except Exception:
                spec = {}
            if not o and spec.get("skip_threads"):
                onlys = [c for c in onlys if c != "threads"]  # 룰북 6장: Threads 영상글 하루 1개(저녁 spec 은 건너뜀)
            ok = True
            failed = []
            for only in onlys:
                if not have[only]:
                    print(f"[{name}] {only} 토큰 없음, 건너뜀"); continue
                r = subprocess.run([sys.executable, f"{ROOT}/scripts/post_both.py", f"{ROOT}/{req['spec']}",
                                    "--account", name, "--only", only], env=env, cwd=ROOT,
                                   capture_output=True, text=True)
                print(f"[{name}] {os.path.basename(box)} {only}:", r.stdout.strip()[-600:], r.stderr.strip()[-600:])
                ok = ok and r.returncode == 0
                if r.returncode != 0:
                    failed.append(only)
            if ok:
                os.remove(box)
            else:
                # 성공한 채널은 다음 실행 때 다시 올리지 않게, 실패한 채널만 남김(중복 게시 방지)
                if failed:
                    req["only"] = failed if len(failed) > 1 else failed[0]
                    json.dump(req, open(box, "w"), ensure_ascii=False, indent=1)
                fails += 1
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
