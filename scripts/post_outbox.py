#!/usr/bin/env python3
"""키친·홈 게시 요청(<계정>/outbox/*.json)을 계정별 토큰으로 처리 (GitHub Actions: post-account.yml).

요청 파일: {"spec": "kitchen/specs/both/<slug>.json", "only": null|"ig"|"threads"|"yt"}
계정 시크릿(THREADS_TOKEN_<X>, IG_TOKEN_<X>, YT_CREDENTIALS_<X>)을 THREADS_TOKEN, IG_TOKEN, YT_CREDENTIALS 로 넘겨
post_both.py 를 돌림. 성공한 요청 파일은 지우고, 실패하면 남겨서 다음 push 때 다시 시도.
없는 토큰의 채널은 건너뜀(예: 유튜브 토큰이 아직 없으면 인스타·Threads 만).
"""
import glob, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import accounts

ROOT = accounts.REPO


def subscribe_comments(token):
    """인스타 댓글 웹훅 구독을 켬(이미 켜져 있어도 그대로). 즉시 DM 서버가 이 계정 댓글을 받게 함."""
    if not token or not token.startswith("IG"):
        return
    r = subprocess.run(["curl", "-s", "-XPOST", "https://graph.instagram.com/v23.0/me/subscribed_apps",
                        "--data-urlencode", "subscribed_fields=comments",
                        "--data-urlencode", f"access_token={token}"], capture_output=True, text=True)
    print("댓글 웹훅 구독:", (r.stdout or r.stderr)[:200])


def main():
    fails = 0
    for name in ("kitchen", "home"):
        acc = accounts.get(name)
        boxes = sorted(glob.glob(f"{acc['root']}/outbox/*.json"))
        if not boxes:
            continue
        sec = acc["secret"]
        env = dict(os.environ, LP_ACCOUNT=name)
        for k in ("THREADS_TOKEN", "IG_TOKEN", "YT_CREDENTIALS"):
            env.pop(k, None)
            if os.environ.get(f"{k}_{sec}"):
                env[k] = os.environ[f"{k}_{sec}"]
        have = {"threads": "THREADS_TOKEN" in env, "ig": "IG_TOKEN" in env, "yt": "YT_CREDENTIALS" in env}
        print(f"[{name}] 토큰:", have)
        if not (have["threads"] or have["ig"]):
            print(f"[{name}] 인스타·Threads 토큰이 없어서 요청을 남겨 둬요"); fails += 1; continue
        subscribe_comments(env.get("IG_TOKEN"))
        for box in boxes:
            req = json.load(open(box))
            onlys = [req["only"]] if req.get("only") else [c for c in ("ig", "threads", "yt") if have[c]]
            ok = True
            for only in onlys:
                if not have[only]:
                    print(f"[{name}] {only} 토큰 없음, 건너뜀"); continue
                r = subprocess.run([sys.executable, f"{ROOT}/scripts/post_both.py", f"{ROOT}/{req['spec']}",
                                    "--account", name, "--only", only], env=env, cwd=ROOT,
                                   capture_output=True, text=True)
                print(f"[{name}] {os.path.basename(box)} {only}:", r.stdout.strip()[-600:], r.stderr.strip()[-600:])
                ok = ok and r.returncode == 0
            if ok:
                os.remove(box)
            else:
                fails += 1
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
