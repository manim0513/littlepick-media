#!/usr/bin/env python3
"""호기심형(황당하고 재밌는 상품) 릴스 조립. 무료 도구만(edge-tts, PIL, numpy, ffmpeg).

make_voice_reel.py(문제→해결형)와 다른 점
 - 큰 제목 카드 없음: 첫 프레임부터 이상한 장면 + 말자막 한 줄
 - 줄마다 '뜸'(pause)과 음악 멈춤(music: false)을 넣어 웃음 박자를 만듦
 - 클립에 녹음된 현장음(휴지 뽑는 소리 등)을 살림(sound)
 - 끝을 페이드 없이 끊어 첫 장면으로 이어지게(반복 재생)
 - zoom·cx·cy 로 잘라내기가 실제로 됨

사용: make_fun_reel.py spec.json out.mp4
글꼴: apt-get install fonts-nanum-extra (NanumSquareRoundEB)
규칙(룰북 3장)에 어긋나는 spec 은 만들기 전에 멈춤.

spec.json:
{
  "voice": "ko-KR-InJoonNeural", "rate": "+14%", "pitch": "+0Hz",
  "music": {"file": "track.mp3", "start": 0, "volume": 0.13},
  "sub_y": 0.2,                       # 자막 높이(화면 비율). 0.19 미만은 쇼츠 광고 표시와 겹쳐서 금지
  "lines": [
    {"say": "이 석상은 / 감기에 걸렸습니다.",   # '/' 는 자막 끊는 위치
     "lead": 0.0,                     # 말하기 전 화면만 나오는 시간(초)
     "pause": 0.4,                    # 말한 뒤 뜸(초)
     "music": true,                   # false 면 이 줄(lead~pause) 동안 음악이 멈춤
     "punch": false,                  # true 면 자막을 노란색으로(영상에 1번만)
     "shots": [{"video": "a.mp4", "start": 0.0, "zoom": 1.03, "cx": 0.5, "cy": 0.5,
                "sound": 0.5, "dur": 1.2}],
     "sfx": [{"name": "pull", "at": 0.8, "vol": 0.25}]}   # at: 이 줄 시작부터 초. pull·pop·tap·tick
                                      # sound: 클립 소리 크기(0=끔). dur 생략 시 남은 시간을 똑같이 나눔
  ]
}
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT_DIR = "/usr/share/fonts/truetype/nanum/"


def ff(*args, **kw):
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True,
                          stdin=subprocess.DEVNULL, **kw)


def pcm(path, start=0.0, dur=None, vol=1.0):
    """소리를 44.1kHz 모노 float 로. 소리 트랙이 없으면 빈 배열."""
    cmd = ["ffmpeg", "-loglevel", "quiet", "-ss", str(start), "-i", path]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    out = subprocess.run(cmd + ["-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL).stdout
    return np.frombuffer(out, np.float32) * vol


async def _tts(text, spec, mp3):
    import edge_tts
    c = edge_tts.Communicate(text, spec.get("voice", "ko-KR-InJoonNeural"), rate=spec.get("rate", "+14%"),
                             pitch=spec.get("pitch", "+0Hz"), boundary="WordBoundary",
                             proxy=os.environ.get("HTTPS_PROXY") or None)
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append([ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]])
    return words


def tts(text, spec, mp3):
    for attempt in range(4):
        try:
            words = asyncio.run(_tts(text, spec, mp3))
            if words:
                break
        except Exception as e:  # noqa: BLE001  서비스가 가끔 끊김
            print("tts 다시 시도", attempt + 1, e, file=sys.stderr)
    else:
        raise SystemExit("TTS 실패: " + text)
    a = pcm(mp3)
    s, e = max(0.0, words[0][0] - 0.03), words[-1][1] + 0.12
    return a[int(s * SR):int(e * SR)], [[w0 - s, w1 - s, t] for w0, w1, t in words]


def norm(t):
    return "".join(ch for ch in t if ch.isalnum())


def caption_times(say, words):
    """'/' 로 끊은 자막마다 시작 시각(글자 위치 → 단어 시각)."""
    marks, pos = [], 0
    for w0, _, t in words:
        marks.append((pos, w0))
        pos += len(norm(t))
    out, pos = [], 0
    for part in (p.strip() for p in say.split("/")):
        if part:
            out.append((max((w for c, w in marks if c <= pos), default=0.0), part.rstrip(",.")))
            pos += len(norm(part))
    return out


def caption_png(text, y, punch, path):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    size = 84
    name = "NanumSquareRoundEB.ttf"
    f = ImageFont.truetype(FONT_DIR + name, size)
    while d.textlength(text, font=f) > W - 150:
        size -= 4
        f = ImageFont.truetype(FONT_DIR + name, size)
    x = (W - d.textlength(text, font=f)) / 2
    fill = (255, 226, 60, 255) if punch else (255, 255, 255, 255)
    d.text((x + 3, y * H + 5), text, font=f, fill=(0, 0, 0, 120), stroke_width=8, stroke_fill=(0, 0, 0, 120))
    d.text((x, y * H), text, font=f, fill=fill, stroke_width=7, stroke_fill=(0, 0, 0, 255))
    im.save(path)


def add(track, sig, at):
    i = int(at * SR)
    n = min(len(sig), len(track) - i)
    if n > 0:
        track[i:i + n] += sig[:n]


def band(sig, lo, hi):
    f = np.fft.rfft(sig)
    q = np.fft.rfftfreq(len(sig), 1 / SR)
    f[(q < lo) | (q > hi)] = 0
    return np.fft.irfft(f, len(sig)).astype(np.float32)


def sfx(name):
    """직접 합성한 작은 생활음(저작권 없음). 물건이 실제로 움직이는 순간에만 씀."""
    rng = np.random.default_rng(7)
    if name == "pull":  # 휴지·천이 스윽 빠지는 소리
        n = int(0.55 * SR)
        t = np.linspace(0, 1, n)
        crackle = np.interp(t, np.linspace(0, 1, 60), 0.5 + 0.5 * rng.random(60))
        sig = band(rng.standard_normal(n).astype(np.float32), 1800, 9000) * np.sin(np.pi * t ** 0.7) ** 1.5 * crackle
    elif name == "pop":  # 톡 튀어나오는 소리
        n = int(0.09 * SR)
        t = np.arange(n) / SR
        sig = np.sin(2 * np.pi * (420 * t + 4200 * t ** 2)) * np.exp(-t * 45)
    elif name == "tap":  # 단단한 물건을 톡톡 두드리는 소리
        n = int(0.16 * SR)
        t = np.arange(n) / SR
        sig = (np.sin(2 * np.pi * 210 * t) + 0.5 * np.sin(2 * np.pi * 590 * t)) * np.exp(-t * 48)
    elif name == "tick":  # 정적을 강조하는 시계 초침
        n = int(0.05 * SR)
        t = np.arange(n) / SR
        sig = (np.sin(2 * np.pi * 2300 * t) + 0.6 * np.sin(2 * np.pi * 3700 * t)) * np.exp(-t * 170)
    else:
        raise SystemExit("모르는 효과음: " + name)
    sig = np.asarray(sig, np.float32)
    return sig / max(1e-6, float(np.abs(sig).max()))


def edge_fade(sig, sec=0.03):
    n = min(int(sec * SR), len(sig) // 2)
    if n:
        sig = sig.copy()
        r = np.linspace(0, 1, n, dtype=np.float32)
        sig[:n] *= r
        sig[-n:] *= r[::-1]
    return sig


SALES = r"댓글|링크|후기|평점|\d+\s*원|만\s*원|추천|구매"  # 가격·댓글 유도는 캡션·DM 에서만


def check(spec):
    """룰북 3장: 호기심형 영상 규칙. 어긋난 것 목록."""
    err, lines = [], spec["lines"]
    for ln in lines:
        m = re.search(SALES, ln.get("say", ""))
        if m:
            err.append(f"대사에 '{m.group(0)}' 금지(가격·후기·댓글 유도는 캡션에서만): {ln['say']}")
    if sum(bool(ln.get("punch")) for ln in lines) > 1:
        err.append("노란 자막(punch)은 영상에 1번만")
    if spec.get("sub_y", 0.2) < 0.19:
        err.append("sub_y 는 0.19 이상(쇼츠 광고 표시와 겹침)")
    if len({s["video"] for ln in lines for s in ln["shots"]}) < 2:
        err.append("서로 다른 클립이 2개 이상 필요")
    return err


def main(spec_path, out):
    spec = json.load(open(spec_path))
    err = check(spec)
    if err:
        raise SystemExit("규칙 위반:\n- " + "\n- ".join(err))
    tmp = tempfile.mkdtemp()
    t, segs, caps, voice, quiet, fx = 0.0, [], [], [], [], []
    for i, ln in enumerate(spec["lines"]):
        lead, pause = ln.get("lead", 0.0), ln.get("pause", 0.1)
        if ln.get("say"):
            a, words = tts(ln["say"].replace("/", " "), spec, f"{tmp}/l{i}.mp3")
            cs = caption_times(ln["say"], words)
            end = t + lead + len(a) / SR + pause
            for k, (s, txt) in enumerate(cs):
                stop = t + lead + cs[k + 1][0] if k + 1 < len(cs) else end - max(0.0, pause - 0.35)
                caps.append((t + lead + (0 if k == 0 else s), stop, txt, ln.get("punch", False)))
            voice.append((t + lead, a))
            dur = lead + len(a) / SR + pause
        else:
            dur = lead + pause
        if ln.get("music") is False:
            quiet.append((t, t + dur))
        fx += [(t + x["at"], x["name"], x.get("vol", 0.25)) for x in ln.get("sfx", [])]
        fixed = sum(s.get("dur", 0) for s in ln["shots"])
        free = [s for s in ln["shots"] if not s.get("dur")]
        st = t
        for s in ln["shots"]:
            sd = s.get("dur") or (dur - fixed) / len(free)
            segs.append((st, sd, s))
            st += sd
        t += dur
    total = t
    if not 11 <= total <= 17:
        print(f"주의: {total:.1f}초(기준 12~16초). 대사를 줄이거나 늘리세요")

    # 화면: 컷마다 잘라 만든 뒤 이어 붙이고 자막을 얹음
    used, names = {}, []
    for k, (st, sd, s) in enumerate(segs):
        n = round((st + sd) * FPS) - round(st * FPS)
        a0, sp = s.get("start", 0.0), s.get("speed", 1.0)
        b0 = a0 + n / FPS * sp
        for u0, u1 in used.get(s["video"], []):
            if min(b0, u1) - max(a0, u0) > 0.3:
                print(f"주의: {os.path.basename(s['video'])} {a0:.1f}~{b0:.1f}초가 앞 컷({u0:.1f}~{u1:.1f})과 겹침")
        have = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     s["video"]], capture_output=True, text=True, check=True).stdout)
        if b0 > have + 0.1:
            print(f"주의: {os.path.basename(s['video'])} 가 {(b0 - have) / sp:.1f}초 모자라 마지막 화면이 멈춤")
        used.setdefault(s["video"], []).append((a0, b0))
        z, cx, cy = s.get("zoom", 1.03), s.get("cx", 0.5), s.get("cy", 0.5)
        vf = (f"setpts=(PTS-STARTPTS)/{sp},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={W}:{H},crop={int(W / z) // 2 * 2}:{int(H / z) // 2 * 2}:(iw-ow)*{cx}:(ih-oh)*{cy},"
              f"scale={W}:{H}:flags=lanczos,setsar=1,tpad=stop_mode=clone:stop_duration=2")
        names.append(f"{tmp}/s{k:02d}.mp4")
        ff("-ss", a0, "-i", s["video"], "-an", "-vf", vf, "-frames:v", n, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", 14, "-pix_fmt", "yuv420p", names[-1])
    with open(f"{tmp}/list.txt", "w") as f:
        f.writelines(f"file '{n}'\n" for n in names)

    # 소리: 말 + 현장음 + 음악(멈춤 구간 제외)
    track = np.zeros(int(total * SR), np.float32)
    for at, a in voice:
        add(track, a * 0.95, at)
    for at, name, vol in fx:
        add(track, sfx(name) * vol, at)
    for st, sd, s in segs:
        if s.get("sound"):
            amb = pcm(s["video"], s.get("start", 0.0), sd, s["sound"])
            add(track, edge_fade(amb), st)
    m = spec.get("music")
    if m:
        bg = pcm(m["file"], m.get("start", 0.0), total, m.get("volume", 0.13))
        bg = np.pad(bg, (0, max(0, len(track) - len(bg))))[:len(track)].copy()
        gate = np.ones(len(track), np.float32)
        r = int(0.04 * SR)
        for q0, q1 in quiet:
            i, j = int(q0 * SR), min(len(track), int(q1 * SR))
            gate[i:j] = 0
        gate = np.convolve(gate, np.ones(r, np.float32) / r, "same")
        track += bg * gate
    raw = f"{tmp}/a.f32"
    np.clip(track, -1, 1).astype(np.float32).tofile(raw)

    inputs = ["-f", "concat", "-safe", 0, "-i", f"{tmp}/list.txt", "-f", "f32le", "-ar", SR, "-ac", 1, "-i", raw]
    chain, last = [], "0:v"
    for k, (s, e, txt, punch) in enumerate(caps):
        png = f"{tmp}/c{k}.png"
        caption_png(txt, spec.get("sub_y", 0.2), punch, png)
        inputs += ["-i", png]
        chain.append(f"[{last}][{k + 2}:v]overlay=enable='between(t,{s:.3f},{e - 0.001:.3f})'[v{k}]")
        last = f"v{k}"
    chain.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    ff(*inputs, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "[a]", "-c:v", "libx264",
       "-preset", "medium", "-crf", 19, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", SR,
       "-t", f"{total:.3f}", "-movflags", "+faststart", out)
    print(f"{out}: {total:.1f}초, 컷 {len(segs)}개, 클립 {len(used)}개")
    for st, sd, s in segs:
        print(f"  {st:5.2f}~{st + sd:5.2f}  {os.path.basename(s['video'])} {s.get('start', 0.0):.1f}초부터")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
