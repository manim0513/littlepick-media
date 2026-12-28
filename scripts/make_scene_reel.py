#!/usr/bin/env python3
"""호기심형 영상 조립(룰북 3-0장): 내레이션·음악 없이 클립의 현장 소리와 짧은 자막만으로 이어 붙임.

사용: make_scene_reel.py <spec.json> <출력.mp4>
spec 예시:
{"cuts": [
  {"clip": "/path/a.mp4", "start": 0.3, "dur": 3.7, "caption": "손에 과자 가루 안 묻히는 집게", "gain": 10},
  {"clip": "/path/b.mp4", "start": 4.1, "dur": 3.8, "crop": [0, 0, 0.9], "caption": "바지는 못 지켜 줌", "at": 2.4, "y": 1160, "gain": 12}
], "sounds": [{"file": "/path/tap.wav", "at": 5.0, "gain": 0}]}
crop = [왼쪽, 위, 비율] (원본 대비 0~1), at = 자막이 나오는 시각(컷 안 초), until = 자막이 사라지는 시각(컷 안 초, 없으면 끝까지), y = 자막 위치(px), gain = 소리 크기(dB).
sounds = 동작에 맞춰 얹는 효과음(생략 가능), at = 완성 영상 기준 초. 완성본 소리는 마지막에 TARGET_LUFS 로 맞춤.
"""
import json, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf"
W, H = 1080, 1920
TOP_Y = 365  # 쇼츠 전용 파일의 대가성 표시(위쪽)를 피한 기본 위치
# 쇼츠 전용 파일(make_yt_end.py)이 글자를 얹는 높이: 대가성 표시, 끝 2초 번호 자막
YT_TOP = (265, 345)
YT_END = (1262, 1365)
TARGET_LUFS = -16
MAX_BOOST = 12  # 이보다 더 키워야 하면 원본이 거의 무음이라 잡음만 커짐


def box(y):
    return y - 10, y + 80


def overlaps(a, b):
    return a[0] < b[1] and b[0] < a[1]


def caption_png(text, y, path):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if text:
        d = ImageDraw.Draw(im)
        f = ImageFont.truetype(FONT, 58)
        w = d.textlength(text, font=f)
        if w > W - 120:
            sys.exit(f"자막이 너무 깁니다: {text}")
        top, bottom = box(y)
        d.rounded_rectangle([W / 2 - w / 2 - 26, top, W / 2 + w / 2 + 26, bottom], 18, fill=(0, 0, 0, 150))
        d.text((W / 2 - w / 2, y), text, font=f, fill="white")
    im.save(path)


def check(cuts):
    """막지는 않고 룰북에서 벗어난 점을 알려 줌."""
    notes = []
    total = sum(c["dur"] for c in cuts)
    if not 7 <= total <= 10:
        notes.append(f"길이 {total:.1f}초 (기본 7~10초)")
    if sum(1 for c in cuts if c.get("caption")) > 4:
        notes.append("자막이 4개를 넘음")
    t = 0
    for i, c in enumerate(cuts):
        if c.get("caption"):
            b = box(c.get("y", TOP_Y))
            if overlaps(b, YT_TOP) or (t + c["dur"] > total - 2 and overlaps(b, YT_END)):
                notes.append(f"컷 {i + 1} 자막이 쇼츠 표시와 겹침")
        for o in cuts[:i]:
            if o["clip"] == c["clip"] and c["start"] < o["start"] + o["dur"] and o["start"] < c["start"] + c["dur"]:
                notes.append(f"컷 {i + 1} 이 앞 컷과 같은 구간을 다시 씀")
        t += c["dur"]
    return notes


def loudness(path):
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a", "-af", "ebur128",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])


def finish_audio(src, sounds, tmp, out):
    """효과음을 얹고 전체 소리 크기를 맞춤. 화면은 다시 압축하지 않음."""
    mixed = f"{tmp}/mixed.mov"
    cmd, chains, labels = ["ffmpeg", "-v", "error", "-y", "-i", src], "", "[0:a]"
    for i, s in enumerate(sounds, 1):
        cmd += ["-i", s["file"]]
        ms = int(s["at"] * 1000)
        chains += (f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={s.get('gain', 0)}dB,"
                   f"adelay={ms}:all=1[s{i}];")
        labels += f"[s{i}]"
    chains += f"{labels}amix=inputs={len(sounds) + 1}:duration=first:normalize=0[a]"
    subprocess.run(cmd + ["-filter_complex", chains, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                          "-c:a", "pcm_f32le", mixed], check=True)
    need = TARGET_LUFS - loudness(mixed)
    if need > MAX_BOOST:
        print(f"주의: 소리가 너무 작아 {need:.0f}dB 를 키워야 함. {MAX_BOOST}dB 만 키웠으니 효과음을 넣으세요")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mixed, "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                    "-af", f"volume={min(need, MAX_BOOST):.2f}dB,alimiter=limit=0.84:level=false",
                    "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    print(f"소리 {loudness(out):.1f} LUFS (목표 {TARGET_LUFS})")


def main():
    spec_path, out = sys.argv[1], sys.argv[2]
    spec = json.load(open(spec_path))
    cuts = spec["cuts"]
    for n in check(cuts):
        print("주의:", n)
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, c in enumerate(cuts):
            png, part = f"{tmp}/{i}.png", f"{tmp}/{i}.mp4"
            caption_png(c.get("caption", ""), c.get("y", TOP_Y), png)
            x, y, r = c.get("crop", [0, 0, 1])
            vf = (f"[0:v]crop=iw*{r}:ih*{r}:iw*{x}:ih*{y},scale={W}:{H}:force_original_aspect_ratio=increase,"
                  f"crop={W}:{H},fps=30[v];"
                  f"[v][1:v]overlay=0:0:enable='between(t,{c.get('at', 0)},{c.get('until', 99)})'[o];"
                  f"[0:a:0]volume={c.get('gain', 10)}dB,alimiter=limit=0.7:level=false,"
                  f"afade=t=in:d=0.04,aresample=48000[a]")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(c["start"]), "-t", str(c["dur"]),
                            "-i", c["clip"], "-i", png, "-filter_complex", vf, "-map", "[o]", "-map", "[a]",
                            "-t", str(c["dur"]), "-r", "30", "-c:v", "libx264", "-crf", "22", "-maxrate", "10M",
                            "-bufsize", "20M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-b:a", "160k",
                            part], check=True)
            parts.append(part)
        listing = f"{tmp}/list.txt"
        with open(listing, "w") as f:
            f.writelines(f"file '{p}'\n" for p in parts)
        joined = f"{tmp}/joined.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing,
                        "-c", "copy", joined], check=True)
        finish_audio(joined, spec.get("sounds", []), tmp, out)
    print(out)


if __name__ == "__main__":
    main()
