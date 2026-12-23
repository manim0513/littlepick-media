#!/usr/bin/env python3
"""닦기·지우기 장면 보정: '깨끗한 면을 닦는 클립' 위에 얼룩을 얹고, 손·도구가 지나간 자리만 지워지게 만듦.

왜: Veo 는 크레파스 같은 얼룩은 시작(더러움)·끝(깨끗함) 프레임을 고정해도 안 지워지다가 한 번에 사라지거나
    얼룩을 더 그림(2026-12-23 시험. 젖은 물감은 잘 닦였으니 먼저 그냥 만들어 보고 안 될 때 사용). 반대로 깨끗한 면을 닦는 동작은 잘 만드므로 얼룩을 편집에서 얹음.

사용:
  wipe_reveal.py wipe.mp4 out.mp4 --dirty before.mp4 [--dirty-at 0] --box x0,y0,x1,y1
                 [--start 0] [--end 8] [--speed 1.0] [--hold 0.4] [--sheet check.jpg] [--min-clean 97]

  wipe.mp4   카메라 고정, 깨끗한 면을 손이 넓게 닦는 클립
  --dirty    같은 구도의 더러운 장면(영상이면 --dirty-at 초의 프레임, 또는 이미지)
  --box      얼룩이 있는 범위(0~1 비율). 더러운 장면에서 손·도구가 들어가지 않게 잡음
  --shift    얼룩을 옮길 거리(가로,세로 비율, 예 0,0.05). 민무늬 면에서 손이 안 지나간 얼룩이 남을 때
  --hold     닦기 전 얼룩을 보여주는 정지 시간(초)
  --sheet    전/중간/후 확인용 이미지

끝에 얼룩이 몇 % 지워졌는지 출력하고, --min-clean 보다 낮으면 실패(종료 코드 1)로 끝남.
필요: pip install opencv-python-headless numpy
"""
import argparse, subprocess, sys
import cv2
import numpy as np


def read(path, a=0.0, b=None):
    c = cv2.VideoCapture(path)
    fps = c.get(cv2.CAP_PROP_FPS) or 24
    out, i = [], 0
    while True:
        ok, f = c.read()
        if not ok or (b is not None and i / fps >= b):
            break
        if i / fps >= a:
            out.append(f)
        i += 1
    if not out:
        sys.exit(f"프레임을 못 읽었어요: {path}")
    return out, fps


def main():
    p = argparse.ArgumentParser()
    p.add_argument("clip"); p.add_argument("out")
    p.add_argument("--dirty", required=True); p.add_argument("--dirty-at", type=float, default=0.0)
    p.add_argument("--box", required=True)
    p.add_argument("--shift", default="0,0")
    p.add_argument("--start", type=float, default=0.0); p.add_argument("--end", type=float)
    p.add_argument("--speed", type=float, default=1.0); p.add_argument("--hold", type=float, default=0.4)
    p.add_argument("--thr", type=float, default=16); p.add_argument("--sheet")
    p.add_argument("--min-clean", type=float, default=97)
    o = p.parse_args()

    F, fps = read(o.clip, o.start, o.end)
    H, W = F[0].shape[:2]
    clean = np.median(np.stack(F[:: max(1, len(F) // 25)]), axis=0).astype(np.uint8)  # 손이 비킨 바탕
    dirty = cv2.imread(o.dirty) if o.dirty.lower().endswith((".jpg", ".png", ".jpeg")) else read(o.dirty, o.dirty_at)[0][0]
    dirty = cv2.resize(dirty, (W, H))
    sx, sy = [float(v) for v in o.shift.split(",")]

    # 얼룩 층 = 더러운 장면 ÷ 깨끗한 바탕 (곱하기로 얹으면 벽 질감·그림자가 살아 있음)
    x0, y0, x1, y1 = [float(v) for v in o.box.split(",")]
    x0, x1, y0, y1 = int(x0 * W), int(x1 * W), int(y0 * H), int(y1 * H)
    d, c = dirty[y0:y1, x0:x1].astype(np.float32), clean[y0:y1, x0:x1].astype(np.float32)
    base = cv2.medianBlur(dirty, 5)[y0:y1, x0:x1].astype(np.float32)
    diff = np.abs(d - c).max(2)
    bare = diff < np.percentile(diff, 40) + 1
    gain = (base[bare].mean(0) / np.maximum(c[bare].mean(0), 1))  # 두 장면의 밝기 차이 보정
    ratio = np.clip(d / np.maximum(c * gain, 1), 0, 1.6)
    amt = np.abs(ratio - 1).max(2)
    alpha = np.clip((amt - 0.05) / 0.08, 0, 1)
    edge = np.zeros_like(alpha); m = max(4, int(0.02 * W)); edge[m:-m, m:-m] = 1
    alpha *= cv2.GaussianBlur(edge, (0, 0), m / 3)
    if sx or sy:  # 얼룩 층만 옮겨 다시 얹음
        X, Y = x0 + int(sx * W), y0 + int(sy * H)
        if X < 0 or Y < 0 or X + x1 - x0 > W or Y + y1 - y0 > H:
            sys.exit("--shift 가 화면 밖이에요")
        x0, x1, y0, y1 = X, X + x1 - x0, Y, Y + y1 - y0
    stain = alpha > 0.5
    if stain.sum() < 200:
        sys.exit("얼룩을 못 찾았어요. --box 나 --dirty 를 확인하세요")

    k5, k = np.ones((5, 5), np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    wiped = np.zeros(stain.shape, np.float32)
    frames, left = [], []
    for f in F:
        # 손·도구 = 바탕과 다른 부분. 구멍(흰 도구 안쪽)은 채움. 그림자는 옅어서 문턱값으로 빠짐
        g = np.abs(f.astype(np.int16) - clean.astype(np.int16))
        chroma = np.abs((f.astype(np.int16) - f.min(2, keepdims=True)) - (clean.astype(np.int16) - clean.min(2, keepdims=True))).max(2)
        up = (f.astype(np.int16) - clean.astype(np.int16)).min(2)  # 흰 도구는 바탕보다 밝음
        raw = ((g.max(2) > 3 * o.thr) | (chroma > o.thr) | (up > o.thr)).astype(np.uint8)
        raw = cv2.morphologyEx(cv2.morphologyEx(raw, cv2.MORPH_OPEN, k5), cv2.MORPH_CLOSE, k)
        cs, _ = cv2.findContours(raw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        hand = np.zeros((H, W), np.uint8)
        cv2.drawContours(hand, [q for q in cs if cv2.contourArea(q) > 0.004 * W * H], -1, 1, -1)
        soft = cv2.GaussianBlur(hand.astype(np.float32), (0, 0), 1.6)[y0:y1, x0:x1]
        wiped = np.maximum(wiped, cv2.GaussianBlur(cv2.erode(hand, k5).astype(np.float32), (0, 0), 3)[y0:y1, x0:x1])
        a = (alpha * (1 - wiped) * (1 - soft))[..., None]
        r = f.copy()
        roi = f[y0:y1, x0:x1].astype(np.float32)
        r[y0:y1, x0:x1] = np.clip(roi * (1 + (ratio - 1) * a), 0, 255).astype(np.uint8)
        frames.append(r)
        left.append(float((stain & (wiped < 0.5)).sum() / stain.sum()))

    cleaned = 100 * (1 - left[-1])
    n = len(frames)
    hold = [frames[0]] * int(o.hold * fps)
    pr = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(fps * o.speed), "-i", "-", "-r", "24", "-c:v", "libx264", "-crf", "16",
                           "-pix_fmt", "yuv420p", o.out], stdin=subprocess.PIPE)
    for f in hold + frames:
        pr.stdin.write(f.tobytes())
    pr.stdin.close(); pr.wait()
    if o.sheet:
        pick = [frames[int(i * (n - 1) / 7)] for i in range(8)]
        cv2.imwrite(o.sheet, np.hstack([cv2.resize(f, (W // 3, H // 3)) for f in pick]))
    print(f"{o.out}: 얼룩 {cleaned:.0f}% 지워짐, 진행 " + " → ".join(f"{100 - 100 * left[int(i * (n - 1) / 5)]:.0f}%" for i in range(6)))
    if cleaned < o.min_clean:
        print(f"실패: {o.min_clean:.0f}% 미만. 손이 얼룩을 다 지나가는 클립으로 바꾸거나 얼룩 범위를 줄이세요")
        sys.exit(1)


if __name__ == "__main__":
    main()
