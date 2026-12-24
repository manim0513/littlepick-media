#!/usr/bin/env python3
"""유튜브 쇼츠 전용 영상 만들기: 공용 영상(videos/reels/<slug>.mp4)에 작은 글씨 두 가지를 얹어
videos/reels/<slug>-yt.mp4 로 저장.
 1) 처음부터 끝까지 위쪽에 대가성 표시(DISCLOSURE). 쿠팡 파트너스 FAQ: 유튜브(쇼츠 포함)는 댓글·설명란 외에
    제목 또는 영상 안에도 표시해야 함(2026-12-24 확인, 사용자 승인).
 2) 마지막 2초에 "프로필 링크 → 상품 모음 N번"(쇼츠는 설명·댓글 링크가 안 눌림).

인스타·Threads 는 공용 영상 그대로(캡션·댓글이 링크 안내를 함). Flow 크레딧은 안 씀.
post_both.py 는 <slug>-yt.mp4 가 있으면 유튜브에만 그 파일을 씀.

사용: make_yt_end.py <ready spec 경로> [--account life|kitchen|home]
      (번호는 그 계정 catalog 의 no, 제작 때 ready spec·catalog 를 만든 직후에 실행)
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import accounts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf"
SECONDS = 2.0
DISCLOSURE = "쿠팡 파트너스 활동으로 수수료를 제공받습니다"


def label_png(text, width, path, scale=0.048, fill=(255, 255, 255, 235), color=(30, 30, 30, 255)):
    size = int(width * scale)
    f = ImageFont.truetype(FONT, size)
    tw = f.getbbox(text)[2]
    pad_x, pad_y = int(size * 0.8), int(size * 0.45)
    w, h = tw + pad_x * 2, size + pad_y * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=fill)
    d.text((pad_x, pad_y - int(size * 0.08)), text, font=f, fill=color)
    im.save(path)


def probe(path, entry):
    show = "format=duration" if entry == "duration" else f"stream={entry}"
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", show,
                           "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()


def main():
    args = sys.argv[1:]
    acct = args[args.index("--account") + 1] if "--account" in args else "life"
    spec_path = [a for a in args if a.endswith(".json")][0]
    spec = json.load(open(spec_path))
    slug = spec["slug"]
    A = accounts.get(acct)
    cat = json.load(open(f"{A['root']}/data/catalog.json"))
    no = cat[slug]["no"]
    src = f"{ROOT}/videos/reels/{slug}.mp4"
    out = f"{ROOT}/videos/reels/{slug}-yt.mp4"
    width = int(probe(src, "width"))
    dur = float(probe(src, "duration"))
    start = max(0.0, dur - SECONDS)
    with tempfile.TemporaryDirectory() as t:
        png = f"{t}/label.png"
        label_png(f"프로필 링크 → 상품 모음 {no}번", width, png)
        ad = f"{t}/ad.png"
        label_png(DISCLOSURE, width, ad, scale=0.034, fill=(0, 0, 0, 130), color=(255, 255, 255, 255))
        # 화면 아래 쇼츠 버튼·제목 영역(아래 약 25%)을 피해 70% 높이에 가운데 정렬
        # 대가성 표시는 쇼츠 위쪽 아이콘·'유료 프로모션 포함' 표시 아래, 영상 자막(26% 높이) 위에 계속
        vf = (f"[0:v][2:v]overlay=x=(W-w)/2:y=H*0.14[a];"
              f"[a][1:v]overlay=x=(W-w)/2:y=H*0.66:enable='gte(t,{start:.2f})'[v]")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", png, "-i", ad, "-filter_complex", vf,
                        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out],
                       check=True, stdin=subprocess.DEVNULL)
    print(f"{os.path.relpath(out, ROOT)}: 끝 {SECONDS:.0f}초에 '상품 모음 {no}번' 자막 + 대가성 표시(전체 구간)")


if __name__ == "__main__":
    main()
