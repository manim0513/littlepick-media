#!/usr/bin/env python3
"""내레이션(무료 AI 목소리) + 말자막 릴스 생성. 무료 도구만(edge-tts, PIL, numpy, ffmpeg).

형식: 첫 장면 큰 2줄 훅 제목 → 1~2초 빠른 컷 → 목소리에 맞춰 2~4단어씩 바뀌는 자막 → 댓글 CTA.

사용: make_voice_reel.py spec.json out.mp4

spec.json:
{
  "voice": "ko-KR-SunHiNeural", "rate": "+15%",
  "music": {"file": "track.mp3", "start": 20, "volume": 0.16},   # 무료 음원(Pixabay 등), 목소리 뒤에 작게
  "hook": "아기방 가습기\n세척 귀찮아서 안 쓰지?",               # 첫 줄을 말하는 동안 보이는 큰 제목(표지 겸용)
  "lines": [
    {"say": "말할 문장", "shots": [ {"video": "clip.mp4", "start": 2}, {"image": "a.jpg", "layout": "card"} ]}
  ]
}
shots 옵션은 make_reel.py 와 같음(move, focus, layout, dark, start, speed). 문장 길이를 shots 개수로 나눠 컷함.
"""
import asyncio, json, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_reel import W, H, FPS, camera, base_plate, clip_frames  # noqa: E402

SR = 24000
NANUM = "/usr/share/fonts/truetype/nanum/"
SUB_FONT = NANUM + "NanumBarunpenB.ttf"  # 참고 릴스 자막(펜 손글씨체)과 가장 비슷한 무료 폰트
HOOK_FONT = NANUM + "NanumSquareEB.ttf"
HOOK_COLORS = [(255, 255, 255), (60, 230, 255)]  # 1줄 흰색, 2줄 하늘색


# ---------- 목소리 ----------
async def _tts(text, voice, rate, mp3):
    import edge_tts
    c = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary",
                             proxy=os.environ.get("HTTPS_PROXY") or None)
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append([ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]])
    return words


def tts(text, voice, rate, tmp, i):
    mp3 = f"{tmp}/l{i}.mp3"
    for attempt in range(4):  # 서비스가 가끔 연결을 끊음 → 재시도
        try:
            words = asyncio.run(_tts(text, voice, rate, mp3))
            if words and os.path.getsize(mp3) > 0:
                break
        except Exception as e:  # noqa: BLE001
            print("tts retry", attempt, e, file=sys.stderr)
    else:
        raise SystemExit("TTS 실패: " + text)
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", mp3, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    s = max(0.0, words[0][0] - 0.03); e = words[-1][1] + 0.12  # 앞뒤 무음 잘라 말이 바로 이어지게
    a = a[int(s * SR):int(e * SR)]
    for w in words:
        w[0] -= s; w[1] -= s
    return a, words


def chunks(words, max_words=3, max_chars=10):
    """단어들을 2~4단어 자막 덩어리로(자동). 문장부호 뒤에서 끊음."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x[2] for x in cur)
        if len(cur) >= max_words or len(txt) >= max_chars or w[2][-1:] in ",.?!":
            out.append(cur); cur = []
    if cur:
        if out and len(" ".join(x[2] for x in cur)) <= 4:
            out[-1] += cur
        else:
            out.append(cur)
    return [(c[0][0], " ".join(x[2] for x in c).rstrip(",.")) for c in out]


def norm(t):
    return "".join(ch for ch in t if ch.isalnum())


def manual_chunks(say, words):
    """say 에 '/' 로 직접 끊은 자막. 글자 위치로 단어 시간에 맞춤(의미 단위로 끊을 때 더 자연스러움)."""
    parts = [p.strip() for p in say.split("/") if p.strip()]
    starts, pos = [], 0
    for w in words:
        starts.append((pos, w[0])); pos += len(norm(w[2]))
    out, pos = [], 0
    for p in parts:
        t = starts[0][1]
        for cpos, wt in starts:
            if cpos <= pos:
                t = wt
        out.append((t, p.rstrip(",.")))
        pos += len(norm(p))
    return out


# ---------- 글자 ----------
def outlined(d, xy, text, f, fill, stroke):
    d.text(xy, text, font=f, fill=fill + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))


HIGHLIGHT = []


def sub_layer(text):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    size = 80; f = ImageFont.truetype(SUB_FONT, size)
    while d.textlength(text, font=f) > W - 140:
        size -= 4; f = ImageFont.truetype(SUB_FONT, size)
    x = (W - d.textlength(text, font=f)) / 2; y = 470
    # 참고 릴스처럼: 흰 펜 손글씨 + 얇은 어두운 테두리 + 번진 그림자
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((x + 3, y + 5), text, font=f, fill=(0, 0, 0, 200), stroke_width=7, stroke_fill=(0, 0, 0, 200))
    layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    d.text((x, y), text, font=f, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(30, 30, 30, 230))
    for kw in HIGHLIGHT:  # 가격·핵심 단어는 노란색으로 한 번 더 덮어 강조
        i = text.find(kw)
        if kw and i >= 0:
            d.text((x + d.textlength(text[:i], font=f), y), kw, font=f, fill=(255, 214, 10, 255),
                   stroke_width=3, stroke_fill=(30, 30, 30, 230))
    return layer


def hook_layer(text):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    lines = text.split("\n"); size = 128; f = ImageFont.truetype(HOOK_FONT, size)
    while max(d.textlength(l, font=f) for l in lines) > W - 90:
        size -= 4; f = ImageFont.truetype(HOOK_FONT, size)
    y = 560 - len(lines) * size * 0.6
    for i, l in enumerate(lines):
        tw = d.textlength(l, font=f)
        outlined(d, ((W - tw) / 2, y), l, f, HOOK_COLORS[min(i, 1)], 14)
        y += size * 1.22
    return layer


# ---------- 조립 ----------
def main(spec_path, out):
    spec = json.load(open(spec_path))
    HIGHLIGHT[:] = spec.get("highlight", [])
    tmp = tempfile.mkdtemp()
    gap = spec.get("gap", 0.12)
    voice, rate = spec.get("voice", "ko-KR-SunHiNeural"), spec.get("rate", "+15%")
    audio, subs, segs, t = [], [], [], 0.0
    for i, ln in enumerate(spec["lines"]):
        a, words = tts(ln["say"].replace("/", " "), voice, rate, tmp, i)
        d = len(a) / SR + gap
        if i == 0 and spec.get("hook"):
            subs.append((t, None))  # 첫 줄은 큰 훅 제목만
        else:
            cs = manual_chunks(ln["say"], words) if "/" in ln["say"] else chunks(words)
            subs += [(t + s, txt) for s, txt in cs]
        segs.append((t, d, ln["shots"]))
        audio.append(np.concatenate([a, np.zeros(int(gap * SR), np.float32)]))
        t += d
    tail = spec.get("tail", 0.6); total = t + tail
    voice_pcm = np.concatenate(audio + [np.zeros(int(tail * SR), np.float32)])

    shots = []  # (시작, 길이, shot)
    for s0, d, sh in segs:
        k = len(sh)
        for j, s in enumerate(sh):
            shots.append((s0 + d * j / k, d / k, s))
    last = shots[-1]; shots[-1] = (last[0], last[1] + tail, last[2])

    sub_imgs = {}
    hook = hook_layer(spec["hook"]) if spec.get("hook") else None
    vtmp = f"{tmp}/v.mp4"
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                          "-crf", "20", "-preset", "medium", vtmp], stdin=subprocess.PIPE)
    n = 0
    for st, dur, s in shots:
        frames = clip_frames(s, dur) if s.get("video") else None
        plate = None if frames else base_plate(s)
        end = round((st + dur) * FPS)
        while n < end:
            now = n / FPS; tt = max(0.0, now - st)
            fr = camera(next(frames) if frames else plate, s, tt / dur, tt).convert("RGBA")
            cur = None
            for s_t, txt in subs:
                if s_t <= now + 0.03:
                    cur = txt if txt is not None else "__hook__"
            if cur == "__hook__":
                fr.alpha_composite(hook)
            elif cur:
                if cur not in sub_imgs:
                    sub_imgs[cur] = sub_layer(cur)
                fr.alpha_composite(sub_imgs[cur])
            p.stdin.write(fr.convert("RGB").tobytes()); n += 1
    p.stdin.close(); p.wait()

    wav = f"{tmp}/voice.wav"
    import wave
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(voice_pcm, -1, 1) * 32767).astype(np.int16).tobytes())
    m = spec.get("music")
    if m:
        fm = (f"[1:a]atrim=start={m.get('start', 0)}:duration={total:.3f},asetpts=PTS-STARTPTS,"
              f"afade=t=in:d=0.3,afade=t=out:st={total - 1:.3f}:d=1,volume={m.get('volume', 0.16)}[m];"
              f"[2:a]aresample=44100,volume=1.0[v];[v][m]amix=inputs=2:normalize=0:duration=first,"
              f"loudnorm=I=-14:TP=-1.5[a]")
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", vtmp, "-i", m["file"], "-i", wav, "-filter_complex", fm]
    else:
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", vtmp, "-i", wav, "-filter_complex",
               "[1:a]aresample=44100,loudnorm=I=-14:TP=-1.5[a]"]
    subprocess.run(cmd + ["-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                          "-ar", "44100", "-shortest", "-movflags", "+faststart", out], check=True)
    print(f"{out}: {total:.1f}s, 컷 {len(shots)}개, 자막 {len(subs)}개")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
