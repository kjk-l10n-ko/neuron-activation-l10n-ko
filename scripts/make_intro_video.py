#!/usr/bin/env python3
"""인트로 영상(app/Neuron Logo_Intro MAIN.mp4)의 저장 아이콘 안내문을 한국어로 바꾼 사본을 만든다.

안내문(8.8~17초)은 영상에 박혀 있어 텍스트 패치로는 못 바꾼다. 0~8초는 원본 그대로 스트림 복사하고
8초(키프레임)부터만 다시 인코딩해 이어 붙인다 (배포 델타에 영상 전체가 들어가지 않게).
안내문 자리는 위아래 깨끗한 줄로 배경을 다시 만들고 한국어를 그린다. 영상 끝의 페이드아웃은 프레임마다
배경 밝기 비율로 따라간다. "DEVELOPED BY" 글리치가 같은 자리를 지나가므로 안내문 프레임은 영어 안내문과의
상관도로 고른다.

usage: python3 scripts/make_intro_video.py [--asar backup/resources/app.asar] [--out build/media]
출력: <out>/Neuron Logo_Intro MAIN.mp4  (adapter apply --replace-dir <out> 로 asar 에 넣는다)
"""
import argparse
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "Neuron Logo_Intro MAIN.mp4"
FONT = os.path.join(ROOT, "assets", "fonts", "Montserrat-SemiBold.ttf")  # Noto Sans KR SemiBold 서브셋
LINES = ("이 아이콘은 데이터를 저장하고 있음을 나타냅니다.",
         "이 아이콘이 표시되는 동안 컴퓨터를 끄거나 게임을 종료하지 마십시오.")
BASELINES = (602, 641)          # 1080p 기준 각 줄 글자 바닥
Y0, Y1, X0, X1 = 540, 685, 330, 1590   # 안내문+광채를 덮는 영역 (영어: y 561-663, x 375-1543)
SPLIT = 8                       # 키프레임(1초 간격). 여기부터 다시 인코딩
REF = 120                       # SPLIT 부터 120 프레임 = 12초: 안내문이 완전히 보이는 기준 프레임
SIZE, SHEAR, GLOW, GLOW_GAIN = 30, 0.2, 9, 0.9  # 원본(Roboto Italic + 흰 광채)과 맞춘 값
COLOR = np.array([221, 219, 222], np.float32)
W, H, FPS = 1920, 1080, 30
BLURS = (0, 1, 2, 3, 4, 6, 8, 10, 13, 16)  # 끝 페이드 흐림 후보(가우시안 σ, px)


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def read_src(asar):
    sys.path.insert(0, os.path.join(ROOT, "..", "tools-l10n-ko"))
    from adapters import neuronactivation as na
    header, base = na.read_asar(asar)
    e = header["files"]["app"]["files"][NAME]
    with open(asar, "rb") as f:
        f.seek(base + int(e["offset"]))
        return f.read(e["size"])


def bg(fr):
    """영역 위아래 깨끗한 줄 사이를 세로로 선형 보간한 배경 (부드러운 그라데이션이라 오차 ~0.7)."""
    top, bot = fr[Y0 - 4:Y0 + 1].mean(0), fr[Y1:Y1 + 5].mean(0)
    w = np.linspace(0, 1, Y1 - Y0)[:, None, None]
    return (top[None] * (1 - w) + bot[None] * w)[:, X0:X1]


def korean_delta(b_ref):
    """기준 배경 위에 한국어를 그렸을 때 배경 대비 밝기 차이."""
    m = Image.new("L", (X1 - X0, Y1 - Y0), 0)
    d, f = ImageDraw.Draw(m), ImageFont.truetype(FONT, SIZE)
    for txt, by in zip(LINES, BASELINES):
        d.text(((X1 - X0 - d.textlength(txt, font=f)) / 2, by - Y0), txt, font=f, fill=255, anchor="ls")
    h = Y1 - Y0
    m = m.transform(m.size, Image.AFFINE, (1, SHEAR, -SHEAR * h / 2, 0, 1, 0), resample=Image.BICUBIC)  # 기울임
    al = (np.asarray(m, np.float32) / 255)[..., None]
    gl = (np.asarray(m.filter(ImageFilter.GaussianBlur(GLOW)), np.float32) / 255)[..., None]
    c = np.clip(b_ref * (1 - al) + COLOR * al + gl * GLOW_GAIN * 255 * (1 - al), 0, 255)
    return c - b_ref


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asar", default=os.path.join(ROOT, "backup", "resources", "app.asar"))
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "media"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        src = os.path.join(t, "src.mp4")
        with open(src, "wb") as f:
            f.write(read_src(a.asar))
        head, tail, vid = (os.path.join(t, n) for n in ("head.mp4", "tail.mp4", "video.mp4"))
        run("ffmpeg", "-v", "error", "-y", "-i", src, "-t", str(SPLIT), "-map", "0:v", "-c", "copy", head)
        dec = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(SPLIT), "-i", src, "-map", "0:v",
                              "-vf", "scale=in_color_matrix=bt709:in_range=tv,format=rgb24",
                              "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
        frames = np.frombuffer(dec, np.uint8).reshape(-1, H, W, 3)
        ref = frames[REF].astype(np.float32)
        b_ref = bg(ref)
        e_ref = (ref[Y0:Y1, X0:X1] - b_ref).ravel()
        k_delta = korean_delta(b_ref)
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                                "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                                "-c:v", "libx264", "-profile:v", "main", "-level", "4.1", "-bf", "0",
                                "-g", str(FPS), "-crf", "23", "-x264-params", "repeat-headers=1",
                                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                                "-color_range", "tv", "-video_track_timescale", "30000", tail], stdin=subprocess.PIPE)
        hit = 0
        on = False
        e_img = e_ref.reshape(Y1 - Y0, X1 - X0, 3).mean(2)
        for fr in frames:
            f32 = fr.astype(np.float32)
            b = bg(f32)
            d = f32[Y0:Y1, X0:X1] - b
            if not on:  # 안내문이 처음 보이는 프레임부터 끝까지 (끝 페이드에선 상관도가 떨어져도 영어가 희미하게 남는다)
                on = float(d.ravel() @ e_ref) / (np.linalg.norm(d) * np.linalg.norm(e_ref) + 1e-6) > 0.6
            if on:
                # 끝 부분은 페이드와 함께 흐려진다: 영어 안내문과 가장 닮은 흐림 정도를 찾아 한국어에도 같게
                dm, s, best = d.mean(2), 0, None
                for sig in BLURS:
                    e = ndimage.gaussian_filter(e_img, sig) if sig else e_img
                    k = float(dm.ravel() @ e.ravel()) / float(e.ravel() @ e.ravel())
                    err = float(((dm - k * e) ** 2).sum())
                    if best is None or err < best:
                        best, s = err, sig
                kd = ndimage.gaussian_filter(k_delta, (s, s, 0)) if s else k_delta
                f32[Y0:Y1, X0:X1] = b + (b.mean() / b_ref.mean()) * kd  # 페이드아웃 비율을 따라간다
                hit += 1
            enc.stdin.write(np.clip(f32 + 0.5, 0, 255).astype(np.uint8).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise SystemExit("x264 인코딩 실패")
        lst = os.path.join(t, "list.txt")
        with open(lst, "w") as f:
            f.write("file '%s'\nfile '%s'\n" % (head, tail))
        run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid)
        out = os.path.join(a.out, NAME)
        run("ffmpeg", "-v", "error", "-y", "-i", vid, "-i", src, "-map", "0:v", "-map", "1:a", "-c", "copy",
            "-movflags", "+faststart", out)
    print("replaced notice in %d/%d frames -> %s (%.1f MB)" % (hit, len(frames), out, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    main()
