#!/usr/bin/env python3
r"""이야기 자막 영상 조립(룰북 3-0장): 상황을 말해 주는 큰 자막 + 현장 소리. 목소리 없음.

사용: make_story_reel.py <spec.json> <출력.mp4>
준비: 나눔스퀘어라운드 글꼴(fonts-nanum), pillow
spec: {"fps": 24,
 "cuts":  [{"clip": "a.mp4", "start": 0.2, "dur": 2.7, "crop": [왼쪽, 위, 비율], "zoom": 0.2}],
 "story": [{"at": 0, "until": 2.7, "text": "밥 먹는데\n*악어가* 만두를 가져감"}],
 "sfx":   [make_scene_reel.py 의 sfx 와 같음]}
*별표* = 노란 핵심어, \n = 줄바꿈(두 줄까지). zoom = 컷이 끝날 때까지 더 확대할 비율(멈춘 화면용).
"""
import json, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont
from make_scene_reel import W, H, YT_TOP, mix, overlaps

FONT = "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf"
SIZE, Y, LINE = 88, 395, 112


def caption_png(text, path):
    im = Image.new("RGBA", (W, H))
    d, f = ImageDraw.Draw(im), ImageFont.truetype(FONT, SIZE)
    for row, line in enumerate(text.split("\n")):
        parts = [(t, i % 2) for i, t in enumerate(line.split("*")) if t]
        w = sum(d.textlength(t, font=f) for t, _ in parts)
        if w > W - 100:
            sys.exit(f"자막이 한 줄에 안 들어감, 나눠 쓰세요: {line}")
        x = (W - w) / 2
        for t, key in parts:
            d.text((x, Y + row * LINE), t, font=f, fill=(255, 222, 60) if key else "white",
                   stroke_width=9, stroke_fill=(20, 20, 20))
            x += d.textlength(t, font=f)
    im.save(path)


def check(spec, total):
    notes, story = [], spec["story"]
    if not 7 <= total <= 12:
        notes.append(f"길이 {total:.1f}초 (기본 7~12초)")
    if story[0]["at"] > 0.1 or story[0]["until"] < 1.5:
        notes.append("첫 자막은 처음부터 1.5초 넘게 나와야 함")
    if overlaps((Y - 10, Y + SIZE + 20), YT_TOP):
        notes.append("자막이 쇼츠 대가성 표시와 겹침")
    for a, b in zip(story, story[1:]):
        if a["until"] > b["at"] + 0.01:
            notes.append(f"자막이 서로 겹침: {a['text']} / {b['text']}")
    for s in story:
        if s["text"].count("\n") > 1:
            notes.append(f"자막이 두 줄을 넘음: {s['text']}")
        if s["until"] - s["at"] < 0.6:
            notes.append(f"자막이 너무 짧게 지나감: {s['text']}")
    return notes


def picture(spec, total, tmp, out):
    fps, args, fc = spec.get("fps", 30), [], []
    for i, c in enumerate(spec["cuts"]):
        args += ["-ss", str(c["start"]), "-t", str(c["dur"]), "-i", c["clip"]]
        x, y, r = c.get("crop", [0.01, 0.01, 0.98])
        n = round(c["dur"] * fps)
        zoom = (f"scale={W * 2}:{H * 2},zoompan=z='1+{c['zoom'] / n:.5f}*on':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/3'"
                f":d=1:s={W}x{H}:fps={fps}" if c.get("zoom") else f"scale={W}:{H}")
        fc.append(f"[{i}:v]fps={fps},crop=iw*{r}:ih*{r}:iw*{x}:ih*{y},{zoom},setsar=1,trim=end_frame={n},"
                  f"setpts=PTS-STARTPTS[c{i}]")
    k = len(spec["cuts"])
    fc.append("".join(f"[c{i}]" for i in range(k)) + f"concat=n={k}:v=1[v0]")
    for i, s in enumerate(spec["story"]):
        png = f"{tmp}/{i}.png"
        caption_png(s["text"], png)
        args += ["-i", png]
        a, b = s["at"], s["until"]
        fc.append(f"[v{i}][{k + i}:v]overlay=0:'if(lt(t-{a},0.12),14*(1-(t-{a})/0.12),0)'"
                  f":enable='gte(t,{a})*lt(t,{b})'[v{i + 1}]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", ";".join(fc), "-map",
                    f"[v{len(spec['story'])}]", "-t", f"{total:.3f}", "-c:v", "libx264", "-crf", "20", "-maxrate", "10M",
                    "-bufsize", "20M", "-pix_fmt", "yuv420p", out], check=True)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    spec, out = json.load(open(sys.argv[1])), sys.argv[2]
    total = sum(c["dur"] for c in spec["cuts"])
    lufs = spec.get("lufs", -14.5)
    for n in check(spec, total):
        print("주의:", n)
    with tempfile.TemporaryDirectory() as tmp:
        video = f"{tmp}/v.mp4"
        picture(spec, total, tmp, video)
        mix(video, spec["sfx"], lufs, out, tmp)
        print(out)


if __name__ == "__main__":
    main()
