#!/usr/bin/env python3
"""光栅卡：把一组照片交错成光栅片下面的那张图，打节距测试，预览每个角度看到什么。
Turn a set of photos into a lenticular card.

  python3 lenticular.py plan --size card --dpi 600 --lpi 75 --frames 3 --effect flip
  python3 lenticular.py pitch-test --lpi 75 --dpi 600 --lens horizontal -o pitch-75.png
  python3 lenticular.py interlace a.jpg b.jpg -o card.png --size card --dpi 600 --lpi 75.2 --effect flip
  python3 lenticular.py viewer a.jpg b.jpg -o card.html --size card --effect flip      # 只做屏幕呈现
  python3 lenticular.py --selftest

几个词
  LPI    光栅片每英寸几条透镜（包装上写的线数）。节距测试找出它在你这台打印机上的实际值，
         常差零点几，差 0.1 在一张卡上就看得出条纹。
  DPI    打印机的原生分辨率：爱普生 720（或 1440），佳能、惠普 600（或 1200）。按它出图，
         100% 打印；驱动里任何缩放都会把节距打乱。
  lens   horizontal：透镜线左右走向，上下翻看。翻转、动画、缩放、变形用它，两只眼看到同一帧。
         vertical：透镜线上下走向，左右转看。立体用它，两只眼各看一个视角。

interlace 的产出
  card.png            打印文件：图像区（成品加出血）在白边里，带裁切线、对位条和一行参数
  card.json           用到的每个数，以及提醒
  card-preview.gif    每个角度看到的画面，从打印文件里还原出来的，用来核对交错
  card-viewer.html    屏幕上的呈现：横向滑条（左右）、纵向滑条（上下）、拖卡片、方向键看翻转、动画（2D）
                      与立体（3D）；手机上可开陀螺仪，前后、左右两个轴都读，倾斜手机就是倾斜卡片
                      （要用 https 打开）。跨透镜线的方向换画面，沿透镜线只倾斜。单文件，图都内嵌

交错按像素算：每个像素中心落在第几条透镜、透镜下的哪个位置，就取哪一帧，
所以 600 DPI ÷ 75.2 LPI = 7.98 px 这种非整数节距也能出干净的条。
每帧先按透镜数缩到「每条透镜一个采样」（跨透镜方向），顺着透镜方向保留打印机分辨率。
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
except ImportError as exc:  # pragma: no cover
    sys.exit(f"lenticular.py 需要 Pillow 与 numpy：python3 -m pip install pillow numpy（{exc}）")

import image_io  # noqa: E402  共享的照片读写：方向、ICC、不覆盖原图、字体

VERSION = "0.1.0"
MM_PER_IN = 25.4

# 成品尺寸，宽 × 高（mm），横放
SIZES = {
    "card": (85.6, 54.0),        # 银行卡、会员卡（ISO/IEC 7810 ID-1）
    "business": (90.0, 54.0),    # 国内名片
    "4x6": (152.4, 101.6),
    "5x7": (177.8, 127.0),
    "a6": (148.0, 105.0),
    "postcard": (148.0, 100.0),
    "square": (100.0, 100.0),
}
PAPERS = {"a4": (210.0, 297.0), "letter": (215.9, 279.4), "a5": (148.0, 210.0), "4x6": (101.6, 152.4)}

EFFECTS = {
    # 透镜线走向、透镜下的顺序要不要倒过来、建议帧数、预览每帧停多久（ms）
    "flip":      {"lens": "horizontal", "reverse": False, "frames": (2, 3),  "ms": 700},
    "animation": {"lens": "horizontal", "reverse": False, "frames": (4, 12), "ms": 120},
    "zoom":      {"lens": "horizontal", "reverse": False, "frames": (4, 12), "ms": 120},
    "morph":     {"lens": "horizontal", "reverse": False, "frames": (4, 12), "ms": 150},
    "3d":        {"lens": "vertical",   "reverse": True,  "frames": (4, 12), "ms": 150},
}
NATIVE_DPI = (300, 360, 600, 720, 1200, 1440, 2400, 2880)
PRINT_NOTE = ("100% 实际尺寸打印：不要「适合页面」，不要无边距（无边距会放大约 3%，节距全乱）；"
              "关掉打印机的自动增强；用和节距测试同一台打印机、同一种纸、同一档质量")


class CardError(Exception):
    pass


# ---------------------------------------------------------------- geometry


def parse_size(text: str, presets: dict = SIZES) -> tuple[float, float]:
    """预设名，或 WxH 带单位（mm、cm、in），如 90x55mm、4x6in、9x5.5cm；不写单位按 mm。"""
    t = text.strip().lower().replace("×", "x").replace("*", "x").replace(" ", "")
    if t in presets:
        return presets[t]
    unit = 1.0
    for suffix, factor in (("mm", 1.0), ("cm", 10.0), ("in", MM_PER_IN), ('"', MM_PER_IN)):
        if t.endswith(suffix):
            t, unit = t[: -len(suffix)], factor
            break
    try:
        w, h = (float(v) for v in t.split("x"))
    except ValueError:
        raise CardError(f"尺寸「{text}」看不懂：用预设（{'、'.join(presets)}）或 宽x高 加单位，如 90x55mm、4x6in") from None
    if w <= 0 or h <= 0:
        raise CardError(f"尺寸「{text}」要大于 0")
    return round(w * unit, 3), round(h * unit, 3)


def mm_to_px(mm: float, dpi: float) -> int:
    return int(round(mm / MM_PER_IN * dpi))


def phase(n: int, dpi: float, lpi: float, frames: int, start_px: float = 0.0):
    """沿交错方向每个像素属于第几条透镜、落在透镜下的第几格（0..frames-1）。

    像素 x 的中心在透镜坐标 (x + 0.5 - start_px) × lpi / dpi 上：整数部分是透镜号，小数部分是它在透镜下的位置。
    start_px 是图像区起点，页边上的对位条用它接上同一套透镜格。"""
    pos = (np.arange(n, dtype=np.float64) + 0.5 - start_px) * (lpi / dpi)
    lens = np.floor(pos).astype(np.int64)
    slot = np.minimum(((pos - lens) * frames).astype(np.int64), frames - 1)
    return lens, slot


def frame_order(frames: int, reverse: bool) -> np.ndarray:
    seq = np.arange(frames)
    return seq[::-1].copy() if reverse else seq


def check_numbers(*, dpi: float, lpi: float, frames: int, effect: str) -> list[str]:
    """出图前能算出来的问题：报错的直接抛，其余作为提醒返回。"""
    if not 10 <= lpi <= 200:
        raise CardError(f"LPI {lpi} 不像光栅片的线数（常见 40–100）；看包装上的数，或先打节距测试")
    if dpi < 150:
        raise CardError(f"DPI {dpi} 太低，透镜下放不下几帧；用打印机的原生分辨率（600、720 或更高）")
    ppl = dpi / lpi
    if frames > ppl:
        raise CardError(f"{dpi} DPI ÷ {lpi} LPI = 每条透镜 {ppl:.2f} px，放不下 {frames} 帧（每帧至少 1 px）。"
                        f"减到 {int(ppl)} 帧以内，或提高 DPI、换线数更低的光栅片")
    notes = []
    if int(round(dpi)) not in NATIVE_DPI:
        notes.append(f"{dpi} DPI 不是常见的打印机原生分辨率；驱动会重采样，条纹会糊。爱普生用 720，佳能、惠普用 600")
    lo, hi = EFFECTS[effect]["frames"]
    if frames < lo:
        notes.append(f"{effect} 至少 {lo} 帧")
    if frames > hi:
        notes.append(f"{effect} 一般不超过 {hi} 帧；帧越多每帧的条越窄，相邻帧串得越厉害（重影）")
    if ppl / frames < 2:
        notes.append(f"每帧在每条透镜下只有 {ppl / frames:.1f} px，重影会明显；少用几帧，或换线数更低的光栅片")
    return notes


# ---------------------------------------------------------------- frames


def cover_box(w: float, h: float, aspect: float, focus=(0.5, 0.5)) -> tuple[float, float, float, float]:
    """w × h 里能放下的最大的 aspect（宽/高）框，尽量以 focus（0–1）为中心。"""
    if w / h > aspect:
        cw, ch = h * aspect, h
    else:
        cw, ch = w, w / aspect
    left = min(max(focus[0] * w - cw / 2, 0.0), w - cw)
    top = min(max(focus[1] * h - ch / 2, 0.0), h - ch)
    return left, top, left + cw, top + ch


def load_photos(paths) -> list[Image.Image]:
    """按 EXIF 摆正、从嵌入的色彩配置转成 sRGB。"""
    out = []
    for p in paths:
        img, meta = image_io.open_image(p)
        out.append(image_io.to_srgb(img, meta["icc_profile"]))
    return out


def estimate_shifts(imgs, mode: str) -> list[tuple[float, float]]:
    """相位相关估平移：第 i 帧的内容相对第 0 帧挪了多少（全尺寸像素）。mode "y" 只认上下位移（立体用）。"""
    base_w, base_h = imgs[0].size
    scale = min(1.0, 512 / max(base_w, base_h))
    size = (max(16, int(base_w * scale)), max(16, int(base_h * scale)))
    window = np.outer(np.hanning(size[1]), np.hanning(size[0]))

    def gray(img):
        g = np.asarray(img.convert("L").resize(size, Image.BILINEAR), dtype=np.float64)
        return (g - g.mean()) * window

    ref = np.fft.fft2(gray(imgs[0]))
    shifts = [(0.0, 0.0)]
    for img in imgs[1:]:
        cur = img if img.size == (base_w, base_h) else img.resize((base_w, base_h), Image.LANCZOS)
        r = np.fft.fft2(gray(cur)) * np.conj(ref)
        r /= np.abs(r) + 1e-12
        corr = np.fft.ifft2(r).real
        dy, dx = np.unravel_index(int(np.argmax(corr)), corr.shape)
        dy = dy - size[1] if dy > size[1] // 2 else dy
        dx = dx - size[0] if dx > size[0] // 2 else dx
        shifts.append((0.0 if mode == "y" else dx / scale, dy / scale))
    return shifts


def align_photos(imgs, mode: str) -> tuple[list[Image.Image], list[tuple[float, float]]]:
    """把每帧挪回第 0 帧的位置，裁到大家都有的那一块。"""
    W, H = imgs[0].size
    imgs = [im if im.size == (W, H) else im.resize((W, H), Image.LANCZOS) for im in imgs]
    shifts = estimate_shifts(imgs, mode)
    x_lo = max(0.0, *(-sx for sx, _ in shifts))
    x_hi = min(float(W), *(W - sx for sx, _ in shifts))
    y_lo = max(0.0, *(-sy for _, sy in shifts))
    y_hi = min(float(H), *(H - sy for _, sy in shifts))
    if x_hi - x_lo < W * 0.6 or y_hi - y_lo < H * 0.6:
        raise CardError("几帧之间挪得太多（超过画面的四成），自动对齐不可靠；先手工裁齐，或去掉 --align")
    out = [im.crop(tuple(int(round(v)) for v in (x_lo + sx, y_lo + sy, x_hi + sx, y_hi + sy)))
           for im, (sx, sy) in zip(imgs, shifts)]
    return out, shifts


def frame_samples(img: Image.Image, *, axis: str, n_lens: int, along_px: int, across_virtual: float,
                  fit: str, focus, background, sharpen: float, ppl: float) -> np.ndarray:
    """一帧照片缩成：跨透镜方向每条透镜一个采样，顺着透镜方向保留打印机分辨率。"""
    if axis == "x":      # 透镜线竖着，沿 x 交错
        vw, vh, out_size = across_virtual, float(along_px), (n_lens, along_px)
    else:                # 透镜线横着，沿 y 交错
        vw, vh, out_size = float(along_px), across_virtual, (along_px, n_lens)
    aspect = vw / vh
    if fit == "contain":
        w, h = img.size
        s = min(vw / w, vh / h)
        canvas = Image.new("RGB", (max(1, round(vw)), max(1, round(vh))), background)
        fitted = img.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
        canvas.paste(fitted, ((canvas.width - fitted.width) // 2, (canvas.height - fitted.height) // 2))
        src, box = canvas, None
    else:
        src, box = img, cover_box(*img.size, aspect, focus)
    if sharpen > 0:
        # 锐化要在透镜尺度上做：先缩到打印机分辨率，按半条透镜的半径锐化，再沿跨透镜方向缩到每条一个采样
        mid = src.resize((max(1, round(vw)), max(1, round(vh))), Image.LANCZOS, box=box)
        mid = mid.filter(ImageFilter.UnsharpMask(radius=max(0.5, 0.6 * ppl), percent=int(100 * sharpen), threshold=2))
        res = mid.resize(out_size, Image.LANCZOS)
    else:
        res = src.resize(out_size, Image.LANCZOS, box=box)
    return np.asarray(res.convert("RGB"), dtype=np.uint8)


def interlace_area(stack: np.ndarray, lens: np.ndarray, fidx: np.ndarray, axis: str) -> np.ndarray:
    """stack：沿 x 交错时是 (帧, 高, 透镜, 3)，沿 y 时是 (帧, 透镜, 宽, 3)。"""
    if axis == "x":
        return np.ascontiguousarray(np.transpose(stack[fidx, :, lens, :], (1, 0, 2)))
    return np.ascontiguousarray(stack[fidx, lens, :, :])


def views_from_area(area: np.ndarray, lens: np.ndarray, fidx: np.ndarray, axis: str, frames: int) -> list[np.ndarray]:
    """从交错好的图里把每一帧取回来：每条透镜下取这一帧那一格中间的像素。预览与自检都用它。"""
    views = []
    for k in range(frames):
        sel = np.where(fidx == k)[0]
        _, first, counts = np.unique(lens[sel], return_index=True, return_counts=True)
        pick = sel[first + counts // 2]
        views.append(area[:, pick, :] if axis == "x" else area[pick, :, :])
    return views


# ---------------------------------------------------------------- marks and output


def draw_marks(canvas: Image.Image, *, area_box, trim_box, dpi: float, lpi: float, frames: int,
               axis: str, label: str) -> None:
    """裁切线、对位条（透镜格第 0 格涂黑：对齐时从某个角度看整条一片黑）、参数行，都画在图像区外的白边里。"""
    d = ImageDraw.Draw(canvas)
    ax0, ay0, ax1, ay1 = area_box
    tx0, ty0, tx1, ty1 = trim_box
    gap, lw = mm_to_px(1.0, dpi), max(1, mm_to_px(0.15, dpi))
    bar = mm_to_px(3.0, dpi)
    top_end = ay0 - gap - (bar + gap if axis == "x" else 0)     # 对位条那一侧的裁切线让开对位条
    left_end = ax0 - gap - (bar + gap if axis == "y" else 0)
    for x in (tx0, tx1):
        d.line([(x, gap), (x, top_end)], fill=0, width=lw)
        d.line([(x, ay1 + gap), (x, canvas.height - gap)], fill=0, width=lw)
    for y in (ty0, ty1):
        d.line([(gap, y), (left_end, y)], fill=0, width=lw)
        d.line([(ax1 + gap, y), (canvas.width - gap, y)], fill=0, width=lw)
    rgb = np.asarray(canvas).copy()
    if axis == "x":                       # 沿 x 交错：对位条横在上方白边里，和图像区共用一套透镜格
        _, slot = phase(ax1 - ax0, dpi, lpi, frames)
        y1 = ay0 - gap
        rgb[max(0, y1 - bar):y1, ax0:ax1][:, slot == 0] = 0
    else:                                 # 沿 y 交错：对位条竖在左侧白边里
        _, slot = phase(ay1 - ay0, dpi, lpi, frames)
        x1 = ax0 - gap
        rgb[ay0:ay1, max(0, x1 - bar):x1][slot == 0, :] = 0
    canvas.paste(Image.fromarray(rgb))
    size = mm_to_px(2.0, dpi)
    try:
        font, _ = image_io.load_font(size, text=label)
        ImageDraw.Draw(canvas).text((tx0 + 2 * gap, ay1 + gap), label, fill=(0, 0, 0), font=font)
    except image_io.ImageIOError:
        pass


def save_print(img: Image.Image, out: Path, dpi: float, inputs) -> Path:
    out = image_io.check_output_path(out, inputs)
    fmt = {".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF"}.get(out.suffix.lower())
    if fmt is None:
        raise CardError(f"打印文件用 .png 或 .tif（无损）；{out.suffix or '没有扩展名'} 不行，JPEG 会把一两个像素宽的条压糊")
    if not out.parent.exists():
        raise CardError(f"输出文件夹不存在：{out.parent}")
    extra = {"compression": "tiff_lzw"} if fmt == "TIFF" else {}
    img.save(out, fmt, dpi=(dpi, dpi), icc_profile=image_io.srgb_icc_bytes(), **extra)
    return out


# ---------------------------------------------------------------- on-screen viewer

VIEWER_BLEND = {"flip": 0.2, "animation": 0.5, "zoom": 0.5, "morph": 0.5, "3d": 0.6}   # 帧交界处交叉淡化占多少
EFFECT_LABEL = {"flip": "翻转", "animation": "动画", "zoom": "缩放", "morph": "变形", "3d": "立体"}

VIEWER_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>__TITLE__</title>
<style>
  :root { --bg: #111214; --fg: #f1f1f3; --muted: #9b9ca4; --line: rgba(255,255,255,.16); color-scheme: dark; }
  @media (prefers-color-scheme: light) {
    :root { --bg: #ebedf0; --fg: #17181b; --muted: #5f6168; --line: rgba(0,0,0,.16); color-scheme: light; }
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; min-height: 100%; background: var(--bg); color: var(--fg);
    font: 15px/1.5 -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; }
  main { min-height: 100vh; min-height: 100dvh; display: grid; align-content: center; justify-items: center;
    gap: 22px; padding: 32px 16px; }
  .view { display: grid; grid-template-columns: var(--w) auto; gap: 14px; align-items: center; }
  .stage { width: var(--w); perspective: 1200px; }
  .card { position: relative; width: 100%; aspect-ratio: __ASPECT__; border-radius: __RADIUS__; overflow: hidden;
    transform: rotateX(var(--rx, 0deg)) rotateY(var(--ry, 0deg));
    box-shadow: 0 28px 56px -22px rgba(0,0,0,.6), 0 0 0 1px var(--line);
    touch-action: none; cursor: grab; outline: none; user-select: none; -webkit-user-select: none; }
  .card:active { cursor: grabbing; }
  .card:focus-visible { box-shadow: 0 0 0 3px var(--fg); }
  .card img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0;
    pointer-events: none; -webkit-user-drag: none; }
  .ridges { position: absolute; inset: 0; z-index: 3; pointer-events: none; opacity: .14; mix-blend-mode: overlay;
    background: repeating-linear-gradient(var(--ridge-dir), rgba(255,255,255,.7) 0 1px, rgba(0,0,0,.45) 1px 3px); }
  .glare { position: absolute; inset: -60%; z-index: 4; pointer-events: none; mix-blend-mode: soft-light;
    background: linear-gradient(135deg, transparent 42%, rgba(255,255,255,.55) 50%, transparent 58%);
    transform: translate(var(--gx, 0%), var(--gy, 0%)); }
  input[type=range] { margin: 0; accent-color: var(--fg); }
  #tiltX { width: var(--w); }
  #tiltY { writing-mode: vertical-lr; direction: rtl; width: 28px; }
  .controls { width: calc(var(--w) + 42px); display: grid; gap: 10px; padding-right: 42px; }
  .row { display: flex; gap: 8px 16px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
  .buttons { display: flex; gap: 8px; }
  button { font: inherit; font-size: 14px; color: var(--fg); background: none; border: 1px solid var(--line);
    border-radius: 8px; padding: 6px 12px; cursor: pointer; }
  button[aria-pressed="true"] { background: var(--fg); color: var(--bg); border-color: var(--fg); }
  .meta, .msg { color: var(--muted); font-size: 13px; }
  .msg:empty { display: none; }
  @media (prefers-reduced-motion: reduce) { .glare { display: none; } }
</style>
</head>
<body>
<main>
  <div class="view">
    <div class="stage"><div class="card" tabindex="0" role="img" aria-label="__TITLE__">
      __IMGS__
      <div class="ridges"></div><div class="glare"></div>
    </div></div>
    <input id="tiltY" type="range" min="0" max="1000" value="500" orient="vertical" aria-label="上下倾斜">
  </div>
  <div class="controls">
    <input id="tiltX" type="range" min="0" max="1000" value="500" aria-label="左右倾斜">
    <div class="row">
      <span class="meta" id="meta"></span>
      <span class="buttons">
        <button id="auto" type="button" aria-pressed="false">自动</button>
        <button id="gyro" type="button" aria-pressed="false">陀螺仪</button>
      </span>
    </div>
    <div class="msg" id="msg"></div>
  </div>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
(() => {
  const D = JSON.parse(document.getElementById('data').textContent);
  const card = document.querySelector('.card'), imgs = [...card.querySelectorAll('img')];
  const sx = document.getElementById('tiltX'), sy = document.getElementById('tiltY');
  const meta = document.getElementById('meta'), msg = document.getElementById('msg');
  const autoBtn = document.getElementById('auto'), gyroBtn = document.getElementById('gyro');
  const seq = D.seq, M = seq.length, H = D.lens === 'horizontal', TILT = 12, RANGE = 20;
  // 跨透镜线的那个方向换画面：横向透镜线上下翻看（y），竖向透镜线左右转看（x）。另一个方向和实物一样，只倾斜、反光移动
  const AX = H ? 'y' : 'x', HINT = H ? '上下翻看换画面，左右只是倾斜' : '左右转看换画面，上下只是倾斜';
  const period = Math.max(1.6, M * D.ms / 1000 * 2);           // 自动播放一个来回多少秒
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.documentElement.style.setProperty('--w', D.portrait ? 'min(64vw, 400px, 60vh)' : 'min(82vw, 680px)');
  card.style.setProperty('--ridge-dir', H ? '0deg' : '90deg');
  new ResizeObserver(() => { sy.style.height = card.getBoundingClientRect().height + 'px'; }).observe(card);
  const tgt = { x: 0.5, y: 0.5 }, cur = { x: 0.5, y: 0.5 };
  // 陀螺仪的起点：帧数为偶数时 0.5 正好是两帧交界（两张各一半），挪半格停在一帧干净的画面上，再倾斜约 5° 就换
  const MID = { x: 0.5, y: 0.5 };
  MID[AX] = M % 2 === 0 ? 0.5 - (D.blend / 2 + 0.02) / (M - 1) : 0.5;
  tgt[AX] = cur[AX] = 0;
  let auto = !reduce, gyro = false, seen = false, base = null, t0 = performance.now(), last = '';
  autoBtn.setAttribute('aria-pressed', String(auto));
  const clamp = v => Math.min(1, Math.max(0, v));

  // 帧与帧之间大部分是干净的一帧，只在两帧正中短暂交叉淡化，像透镜换帧
  function render() {
    const x = cur[AX] * (M - 1), i = Math.min(M - 2, Math.floor(x)), f = x - i;
    const b = D.blend, u = Math.min(1, Math.max(0, (f - 0.5 + b / 2) / b)), s = u * u * (3 - 2 * u);
    const now = seq[i], next = seq[i + 1];
    imgs.forEach((im, k) => {
      im.style.opacity = k === now ? 1 : (k === next ? s : 0);
      im.style.zIndex = k === next ? 2 : (k === now ? 1 : 0);
    });
    const t = reduce ? 0 : TILT;
    card.style.setProperty('--rx', ((cur.y - 0.5) * 2 * t).toFixed(2) + 'deg');
    card.style.setProperty('--ry', ((cur.x - 0.5) * 2 * t).toFixed(2) + 'deg');
    card.style.setProperty('--gx', ((cur.x - 0.5) * 60).toFixed(1) + '%');
    card.style.setProperty('--gy', ((0.5 - cur.y) * 60).toFixed(1) + '%');
    const label = D.label + ' · 第 ' + (seq[Math.round(x)] + 1) + ' / ' + imgs.length + ' 张 · ' + HINT;
    if (label !== last) { last = label; meta.textContent = label; }
  }
  function tick(clock) {
    if (auto) {
      tgt[AX] = 0.5 - 0.5 * Math.cos(((clock - t0) / 1000) * 2 * Math.PI / period);
      syncSliders();
    }
    for (const k of ['x', 'y']) {
      cur[k] += (tgt[k] - cur[k]) * (reduce ? 1 : 0.2);
      if (Math.abs(tgt[k] - cur[k]) < 1e-4) cur[k] = tgt[k];
    }
    render();
    requestAnimationFrame(tick);
  }
  const syncSliders = () => { sx.value = Math.round(tgt.x * 1000); sy.value = Math.round(tgt.y * 1000); };
  const set = (k, v) => { tgt[k] = clamp(v); };
  const stopAuto = () => { if (auto) { auto = false; autoBtn.setAttribute('aria-pressed', 'false'); } };

  sx.addEventListener('input', () => { stopAuto(); set('x', sx.value / 1000); });
  sy.addEventListener('input', () => { stopAuto(); set('y', sy.value / 1000); });
  let drag = null;   // 拖卡片：左右拖是左右倾斜，上下拖是上下倾斜
  card.addEventListener('pointerdown', e => {
    stopAuto(); drag = { x: e.clientX, y: e.clientY, vx: tgt.x, vy: tgt.y }; card.setPointerCapture(e.pointerId);
  });
  card.addEventListener('pointermove', e => {
    if (!drag) return;
    const r = card.getBoundingClientRect();
    set('x', drag.vx + 1.2 * (e.clientX - drag.x) / r.width);
    set('y', drag.vy + 1.2 * (drag.y - e.clientY) / r.height);
    syncSliders();
  });
  const endDrag = () => { drag = null; };
  card.addEventListener('pointerup', endDrag);
  card.addEventListener('pointercancel', endDrag);
  card.addEventListener('keydown', e => {
    const step = { x: AX === 'x' ? 1 / (M - 1) : 0.1, y: AX === 'y' ? 1 / (M - 1) : 0.1 };
    const move = { ArrowRight: ['x', 1], ArrowLeft: ['x', -1], ArrowUp: ['y', 1], ArrowDown: ['y', -1] }[e.key];
    if (!move) return;
    stopAuto(); set(move[0], tgt[move[0]] + move[1] * step[move[0]]); syncSliders(); e.preventDefault();
  });
  autoBtn.addEventListener('click', () => {
    auto = !auto;
    autoBtn.setAttribute('aria-pressed', String(auto));
    t0 = performance.now() - Math.acos(1 - 2 * cur[AX]) / (2 * Math.PI) * period * 1000;   // 从当前角度接着播
  });

  // 陀螺仪：两个轴都读。打开那一刻手机的角度算正中，倾斜 ±RANGE° 走完全程；横屏时换轴
  function onOrient(e) {
    if (e.beta == null || e.gamma == null) return;
    const raw = screen.orientation && typeof screen.orientation.angle === 'number' ? screen.orientation.angle
      : (typeof window.orientation === 'number' ? window.orientation : 0);
    const a = ((raw % 360) + 360) % 360;
    const up = a === 90 ? -e.gamma : a === 270 ? e.gamma : a === 180 ? -e.beta : e.beta;
    const side = a === 90 ? e.beta : a === 270 ? -e.beta : a === 180 ? -e.gamma : e.gamma;
    if (base === null) base = { up, side };
    seen = true;
    set('y', MID.y + (up - base.up) / (2 * RANGE));
    set('x', MID.x + (side - base.side) / (2 * RANGE));
    syncSliders();
  }
  gyroBtn.addEventListener('click', async () => {
    if (gyro) {
      gyro = false; gyroBtn.setAttribute('aria-pressed', 'false');
      removeEventListener('deviceorientation', onOrient); msg.textContent = '';
      return;
    }
    if (!window.isSecureContext) { msg.textContent = '读陀螺仪要用 https 打开这个页面，本地文件和局域网 http 读不到；滑条和拖动照常能用'; return; }
    if (typeof DeviceOrientationEvent === 'undefined') { msg.textContent = '这个浏览器没有陀螺仪接口；滑条和拖动照常能用'; return; }
    try {
      if (typeof DeviceOrientationEvent.requestPermission === 'function' &&
          await DeviceOrientationEvent.requestPermission() !== 'granted') { msg.textContent = '没有拿到陀螺仪权限'; return; }
    } catch (err) { msg.textContent = '没有拿到陀螺仪权限（要在手机上点按钮授权）'; return; }
    stopAuto(); base = null; seen = false; gyro = true; gyroBtn.setAttribute('aria-pressed', 'true');
    msg.textContent = '以现在手机的角度为起点，停在一帧干净的画面上；上下、左右各倾斜约 ±' + RANGE + '° 走完全程；再点一下关掉';
    addEventListener('deviceorientation', onOrient);
    setTimeout(() => { if (gyro && !seen) msg.textContent = '没有读到陀螺仪数据，这台设备可能没有陀螺仪'; }, 1500);
  });
  syncSliders();
  requestAnimationFrame(tick);
})();
</script>
</body>
</html>
"""


def viewer_frames(photos, *, trim_mm, bleed: float, fit: str, focus, background, long_edge: int = 1080):
    """屏幕呈现用的帧：和打印文件同样的裁切（先按图像区裁，再去掉出血），长边缩到 long_edge。"""
    tw, th = trim_mm
    area_aspect = (tw + 2 * bleed) / (th + 2 * bleed)
    out = []
    for img in photos:
        if fit == "contain":
            w, h = img.size
            aspect = tw / th
            cw, ch = (w, w / aspect) if w / h > aspect else (h * aspect, h)
            crop = Image.new("RGB", (round(cw), round(ch)), background)
            crop.paste(img.convert("RGB"), (round((cw - w) / 2), round((ch - h) / 2)))
        else:
            left, top, right, bottom = cover_box(*img.size, area_aspect, focus)
            ix = (right - left) * bleed / (tw + 2 * bleed)
            iy = (bottom - top) * bleed / (th + 2 * bleed)
            crop = img.crop((round(left + ix), round(top + iy), round(right - ix), round(bottom - iy)))
        scale = long_edge / max(crop.size)
        if scale < 1:
            crop = crop.resize((max(1, round(crop.width * scale)), max(1, round(crop.height * scale))), Image.LANCZOS)
        out.append(crop.convert("RGB"))
    return out


def write_viewer(path, frames, *, seq, effect: str, lens: str, trim_mm, title: str, inputs) -> Path:
    """单文件网页：滑条、拖卡片、方向键、自动播放、陀螺仪。图都内嵌，不连外网。"""
    out = image_io.check_output_path(path, inputs)
    if out.suffix.lower() not in (".html", ".htm"):
        raise CardError(f"查看页用 .html，收到 {out.suffix or '没有扩展名'}")
    tags = []
    for im in frames:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85, subsampling=0, optimize=True)
        tags.append('<img alt="" src="data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode("ascii") + '">')
    tw, th = trim_mm
    r = 3.18 if {round(tw, 1), round(th, 1)} == {85.6, 54.0} else 0.035 * min(tw, th)   # 卡片圆角，银行卡是 3.18 mm
    data = {"lens": lens, "ms": EFFECTS[effect]["ms"], "blend": VIEWER_BLEND[effect], "seq": list(seq),
            "label": EFFECT_LABEL[effect], "portrait": th > tw}
    page = (VIEWER_HTML.replace("__TITLE__", html.escape(title))
            .replace("__ASPECT__", f"{tw:g} / {th:g}")
            .replace("__RADIUS__", f"{r / tw * 100:.2f}% / {r / th * 100:.2f}%")
            .replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__IMGS__", "\n    ".join(tags)))
    if not out.parent.exists():
        raise CardError(f"输出文件夹不存在：{out.parent}")
    out.write_text(page, encoding="utf-8")
    return out


def make_viewer(paths, out, *, size="card", effect="flip", lens=None, portrait=False, fit="cover",
                focus=(0.5, 0.5), background=(255, 255, 255), align="none", hold=0, title=None) -> dict:
    """只做屏幕上的呈现，不出打印文件：用于分享、给人先看效果。"""
    if effect not in EFFECTS:
        raise CardError(f"效果只认 {'、'.join(EFFECTS)}，收到 {effect}")
    paths = [Path(p) for p in paths]
    if len(paths) < 2:
        raise CardError("至少两张照片")
    lens = lens or EFFECTS[effect]["lens"]
    tw, th = parse_size(size)
    if portrait:
        tw, th = min(tw, th), max(tw, th)
    photos = load_photos(paths)
    if align != "none":
        photos, _ = align_photos(photos, align)
    seq = [0] * hold + list(range(len(paths))) + [len(paths) - 1] * hold
    frames = viewer_frames(photos, trim_mm=(tw, th), bleed=0.0, fit=fit, focus=focus, background=background)
    out = write_viewer(out, frames, seq=seq, effect=effect, lens=lens, trim_mm=(tw, th),
                       title=title or Path(out).stem, inputs=paths)
    return {"viewer": str(out), "effect": effect, "lens_lines": lens, "photos": [str(p) for p in paths],
            "frame_sequence": seq, "trim_mm": [tw, th]}


# ---------------------------------------------------------------- make a card


def make_card(paths, out, *, size="card", dpi=600, lpi=60.0, effect="flip", lens=None, reverse=None,
              mirror=False, bleed=2.0, margin=8.0, marks=True, fit="cover", focus=(0.5, 0.5),
              background=(255, 255, 255), align="none", sharpen=0.0, hold=0, portrait=False,
              preview=True, viewer=True) -> dict:
    if effect not in EFFECTS:
        raise CardError(f"效果只认 {'、'.join(EFFECTS)}，收到 {effect}")
    paths = [Path(p) for p in paths]
    if len(paths) < 2:
        raise CardError("至少两张照片")
    preset = EFFECTS[effect]
    lens = lens or preset["lens"]
    reverse = preset["reverse"] if reverse is None else reverse
    axis = "x" if lens == "vertical" else "y"
    seq = [0] * hold + list(range(len(paths))) + [len(paths) - 1] * hold   # 两端多停几格，端点更稳
    frames = len(seq)
    notes = check_numbers(dpi=dpi, lpi=lpi, frames=frames, effect=effect)

    trim_w, trim_h = parse_size(size)
    if portrait:
        trim_w, trim_h = min(trim_w, trim_h), max(trim_w, trim_h)
    margin = margin if marks else 0.0
    W, H = mm_to_px(trim_w + 2 * bleed, dpi), mm_to_px(trim_h + 2 * bleed, dpi)
    m = mm_to_px(margin, dpi)
    along_px, across_px = (H, W) if axis == "x" else (W, H)
    lens_idx, slot = phase(across_px, dpi, lpi, frames)
    n_lens = int(lens_idx.max()) + 1
    ppl = dpi / lpi

    photos = load_photos(paths)
    sizes = {p.size for p in photos}
    if len(sizes) > 1 and effect != "flip":
        ratios = [w / h for w, h in sizes]
        if max(ratios) / min(ratios) > 1.05:
            notes.append("几张照片的画幅不一样，按同一个比例裁时取景会不一致；动画和立体最好用同一台相机同一个设置连拍")
    shifts = None
    if align != "none":
        photos, shifts = align_photos(photos, align)
    target_aspect = (n_lens * ppl / along_px) if axis == "x" else (along_px / (n_lens * ppl))
    for p, img in zip(paths, photos):
        box = cover_box(*img.size, target_aspect, focus)
        along_src = (box[3] - box[1]) if axis == "x" else (box[2] - box[0])
        if along_px / along_src > 2.0:
            notes.append(f"{p.name} 要放大 {along_px / along_src:.1f} 倍才够这个尺寸，印出来会软；换原图或减小尺寸")
    samples = [frame_samples(img, axis=axis, n_lens=n_lens, along_px=along_px, across_virtual=n_lens * ppl,
                             fit=fit, focus=focus, background=background, sharpen=sharpen, ppl=ppl)
               for img in photos]
    stack = np.stack([samples[i] for i in seq])
    fidx = frame_order(frames, reverse)[slot]
    area = interlace_area(stack, lens_idx, fidx, axis)

    canvas = Image.new("RGB", (W + 2 * m, H + 2 * m), (255, 255, 255))
    canvas.paste(Image.fromarray(area), (m, m))
    b = mm_to_px(bleed, dpi)
    if marks:
        label = f"{lpi:.2f} LPI  {dpi:g} DPI  {effect}  {frames}f  lens {lens}{'  MIRRORED' if mirror else ''}"
        draw_marks(canvas, area_box=(m, m, m + W, m + H), trim_box=(m + b, m + b, m + W - b, m + H - b),
                   dpi=dpi, lpi=lpi, frames=frames, axis=axis, label=label)
    if mirror:
        canvas = ImageOps.mirror(canvas)
    out = save_print(canvas, Path(out), dpi, paths)

    result = {
        "tool": "lenticular-card", "version": VERSION,
        "print_file": str(out), "effect": effect, "lens_lines": lens, "lpi": lpi, "dpi": dpi,
        "photos": [str(p) for p in paths], "frame_sequence": seq, "frames": frames,
        "order_under_each_lens": "reversed" if reverse else "as given",
        "trim_mm": [trim_w, trim_h], "bleed_mm": bleed, "margin_mm": margin,
        "image_px": [W, H], "canvas_px": [canvas.width, canvas.height],
        "canvas_mm": [round(canvas.width / dpi * MM_PER_IN, 1), round(canvas.height / dpi * MM_PER_IN, 1)],
        "px_per_lens": round(ppl, 3), "lenses": n_lens, "max_frames": int(ppl), "mirrored": mirror,
        "aligned_shifts_px": [[round(x, 1), round(y, 1)] for x, y in shifts] if shifts else None,
        "warnings": notes, "print": PRINT_NOTE,
    }
    if preview:
        views = views_from_area(area, lens_idx, fidx, axis, frames)
        disp_w = 720 if W >= H else round(720 * W / H)
        disp_h = round(disp_w * H / W)
        gif = [Image.fromarray(v).resize((disp_w, disp_h), Image.BICUBIC).quantize(colors=255, dither=Image.Dither.NONE)
               for v in views]
        cycle = gif + gif[-2:0:-1]
        prev = image_io.check_output_path(out.with_name(out.stem + "-preview.gif"), paths)
        cycle[0].save(prev, save_all=True, append_images=cycle[1:], duration=preset["ms"], loop=0)
        result["preview"] = str(prev)
    if viewer:
        frames_v = viewer_frames(photos, trim_mm=(trim_w, trim_h), bleed=bleed, fit=fit, focus=focus,
                                 background=background)
        page = write_viewer(out.with_name(out.stem + "-viewer.html"), frames_v, seq=seq, effect=effect, lens=lens,
                            trim_mm=(trim_w, trim_h), title=out.stem, inputs=paths)
        result["viewer"] = str(page)
    side = image_io.check_output_path(out.with_suffix(".json"), paths)
    side.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    result["settings"] = str(side)
    return result


# ---------------------------------------------------------------- pitch test


def make_pitch_test(out, *, lpi: float, dpi: float, lens: str = "horizontal", paper: str = "a4",
                    spread: float = 1.0, step: float = 0.1) -> dict:
    """一组节距略有不同的黑白条。把光栅片放上去，哪一条一片黑、一片白地整体翻转、没有带纹，那个数就是实际 LPI。"""
    check_numbers(dpi=dpi, lpi=lpi, frames=2, effect="flip")
    pw, ph = parse_size(paper, PAPERS)
    W, H = mm_to_px(pw, dpi), mm_to_px(ph, dpi)
    n = int(round(2 * spread / step)) + 1
    values = [round(lpi - spread + i * step, 3) for i in range(n)]
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    margin = mm_to_px(10, dpi)
    head = (f"Pitch test | nominal {lpi:g} LPI | {dpi:g} DPI | lens lines {lens} | "
            f"print at 100%, no fit-to-page, no borderless")
    font, _ = image_io.load_font(mm_to_px(3.0, dpi), text=head)
    small, _ = image_io.load_font(mm_to_px(2.4, dpi), text="0123456789.*")
    d.text((margin, margin), head, fill=(0, 0, 0), font=font)
    # 100 mm 刻度：印出来量一下，不是 100 mm 就是驱动在缩放
    ry = margin + mm_to_px(8, dpi)
    rl = mm_to_px(100, dpi)
    d.line([(margin, ry), (margin + rl, ry)], fill=0, width=max(1, mm_to_px(0.3, dpi)))
    for i in range(11):
        x = margin + mm_to_px(10 * i, dpi)
        d.line([(x, ry - mm_to_px(2 if i % 5 == 0 else 1, dpi)), (x, ry)], fill=0, width=max(1, mm_to_px(0.2, dpi)))
    d.text((margin + rl + mm_to_px(2, dpi), ry - mm_to_px(3, dpi)), "100 mm", fill=(0, 0, 0), font=small)
    top = ry + mm_to_px(6, dpi)
    rgb = np.asarray(img).copy()
    labels = []
    room = (H - margin - top) if lens == "vertical" else (W - 2 * margin)
    pitch = min(mm_to_px(9, dpi), room // n)
    if pitch < mm_to_px(5, dpi):
        raise CardError(f"{n} 条放不下这张纸；收窄 --spread 或加大 --step")
    if lens == "vertical":            # 条横着放，沿 x 交错，标签在左
        label_w = mm_to_px(16, dpi)
        x0, x1 = margin + label_w, W - margin
        for i, v in enumerate(values):
            y0 = top + i * pitch
            _, slot = phase(x1 - x0, dpi, v, 2)
            rgb[y0:y0 + pitch - mm_to_px(2, dpi), x0:x1][:, slot == 0] = 0
            labels.append(((margin, y0), f"{v:.2f}{' *' if abs(v - lpi) < 1e-9 else ''}"))
    else:                             # 条竖着放，沿 y 交错，标签在上
        label_h = mm_to_px(12, dpi)
        y0, y1 = top + label_h, H - margin
        for i, v in enumerate(values):
            x0 = margin + i * pitch
            _, slot = phase(y1 - y0, dpi, v, 2)
            rgb[y0:y1, x0:x0 + pitch - mm_to_px(2, dpi)][slot == 0, :] = 0
            labels.append(((x0, top), f"{v:.2f}{'*' if abs(v - lpi) < 1e-9 else ''}"))
    img = Image.fromarray(rgb)
    d = ImageDraw.Draw(img)
    for (x, y), text in labels:
        if lens == "vertical":
            d.text((x, y), text, fill=(0, 0, 0), font=small)
        else:  # 竖条太窄，标签转 90° 写
            tw = int(d.textlength(text, font=small)) + 4
            tag = Image.new("RGB", (tw, mm_to_px(3.2, dpi)), (255, 255, 255))
            ImageDraw.Draw(tag).text((2, 0), text, fill=(0, 0, 0), font=small)
            img.paste(tag.rotate(90, expand=True), (x, y))
    out = save_print(img, Path(out), dpi, [])
    return {"print_file": str(out), "values": values, "nominal": lpi, "dpi": dpi, "lens_lines": lens,
            "paper_mm": [pw, ph], "print": PRINT_NOTE}


# ---------------------------------------------------------------- plan


def plan(*, size: str, dpi: float, lpi: float, frames: int, effect: str, lens=None, bleed=2.0,
         portrait=False) -> dict:
    lens = lens or EFFECTS[effect]["lens"]
    notes = check_numbers(dpi=dpi, lpi=lpi, frames=frames, effect=effect)
    tw, th = parse_size(size)
    if portrait:
        tw, th = min(tw, th), max(tw, th)
    W, H = mm_to_px(tw + 2 * bleed, dpi), mm_to_px(th + 2 * bleed, dpi)
    across_mm = (tw + 2 * bleed) if lens == "vertical" else (th + 2 * bleed)
    ppl = dpi / lpi
    lo, hi = EFFECTS[effect]["frames"]
    return {"effect": effect, "lens_lines": lens, "trim_mm": [tw, th], "image_px": [W, H], "dpi": dpi, "lpi": lpi,
            "px_per_lens": round(ppl, 3), "lenses": int(math.ceil(across_mm / MM_PER_IN * lpi)),
            "max_frames": int(ppl), "frames": frames, "px_per_frame_per_lens": round(ppl / frames, 2),
            "recommended_frames": [lo, min(hi, int(ppl))], "warnings": notes}


# ---------------------------------------------------------------- self-test


def selftest() -> int:
    checks = []
    tmp = Path(tempfile.mkdtemp(prefix="lenticular-selftest-"))
    try:
        colors = [(220, 30, 30), (30, 200, 60), (40, 60, 230)]
        paths = []
        for i, c in enumerate(colors):
            p = tmp / f"f{i}.png"
            Image.new("RGB", (480, 320), c).save(p)
            paths.append(p)
        checks.append(("尺寸：预设、英寸、厘米", parse_size("card") == (85.6, 54.0)
                       and parse_size("4x6in") == (101.6, 152.4) and parse_size("9x5.5cm") == (90.0, 55.0)))

        lens, slot = phase(3000, 600, 61.3, 3)
        full = lens < lens.max()
        per_lens = {(int(a), int(b)) for a, b in zip(lens[full], slot[full])}
        checks.append(("非整数节距（9.79 px/条）下每条透镜三格都有像素",
                       len(per_lens) == 3 * int(lens.max())))

        r = make_card(paths, tmp / "v.png", size="40x20mm", dpi=300, lpi=40.3, effect="3d", marks=False, bleed=1)
        arr = np.asarray(Image.open(tmp / "v.png").convert("RGB")).astype(int)
        _, s = phase(arr.shape[1], 300, 40.3, 3)
        expect = np.array(colors)[2 - s]          # 立体：透镜下的顺序倒过来
        checks.append(("竖向交错：每一列都是该放的那一帧（立体倒序）",
                       np.abs(arr - expect[None, :, :]).max() <= 2 and r["lens_lines"] == "vertical"))
        with Image.open(tmp / "v.png") as im:
            dpi_ok = abs(im.info.get("dpi", (0, 0))[0] - 300) < 0.5 and im.info.get("icc_profile")
        checks.append(("打印文件带 DPI 与 sRGB 配置", bool(dpi_ok)))

        r = make_card(paths[:2], tmp / "h.png", size="30x30mm", dpi=300, lpi=50, effect="flip", mirror=True)
        page = Path(r["viewer"]).read_text(encoding="utf-8")
        data = json.loads(page.split('<script id="data" type="application/json">')[1].split("</script>")[0])
        checks.append(("查看页：两张内嵌图，横向与纵向两条滑条，陀螺仪两个轴，横向透镜线，帧序列",
                       page.count('<img alt="" src="data:image/jpeg;base64,') == 2
                       and 'id="tiltX"' in page and 'id="tiltY"' in page and "writing-mode: vertical-lr" in page
                       and "deviceorientation" in page and "requestPermission" in page
                       and "e.beta" in page and "e.gamma" in page and "MID[AX]" in page
                       and data["lens"] == "horizontal" and data["seq"] == [0, 1]))
        v = make_viewer(paths, tmp / "only.html", size="card", effect="3d", hold=1)
        vd = Path(v["viewer"]).read_text(encoding="utf-8")
        checks.append(("viewer 子命令：只出查看页，立体竖向，首尾停帧不多存图",
                       v["lens_lines"] == "vertical" and v["frame_sequence"] == [0, 0, 1, 2, 2]
                       and vd.count('<img alt=""') == 3 and not (tmp / "only.png").exists()))
        arr = np.asarray(Image.open(tmp / "h.png").convert("RGB")).astype(int)
        m = mm_to_px(8, 300)
        Wa, Ha = r["image_px"]
        area = arr[m:m + Ha, m:m + Wa]
        _, s = phase(Ha, 300, 50, 2)
        expect = np.array(colors[:2])[s]
        checks.append(("横向交错：每一行是该放的那一帧；白边、裁切线、镜像不碰图像区",
                       np.abs(area - expect[:, None, :]).max() <= 2
                       and r["canvas_px"] == [Wa + 2 * m, Ha + 2 * m] and Path(r["preview"]).exists()))

        a2 = np.asarray(Image.open(tmp / "v.png").convert("RGB"))
        l2, s2 = phase(a2.shape[1], 300, 40.3, 3)
        views = views_from_area(a2, l2, frame_order(3, True)[s2], "x", 3)
        checks.append(("预览从打印文件里取回的每一帧都是原来那张",
                       all(np.abs(v.astype(int) - np.array(c)).max() <= 2 for v, c in zip(views, colors))))

        try:
            make_card(paths, tmp / "x.png", size="20x20mm", dpi=300, lpi=100, effect="animation", hold=1)
            too_many = False
        except CardError:
            too_many = True
        checks.append(("每条透镜放不下这么多帧时报错（300 DPI ÷ 100 LPI = 3 px，5 帧）", too_many))

        try:
            make_card(paths[:2], paths[0], size="20x20mm", dpi=300, lpi=50)
            clobber = False
        except (CardError, image_io.ImageIOError):
            clobber = True
        try:
            make_card(paths[:2], tmp / "j.jpg", size="20x20mm", dpi=300, lpi=50)
            jpeg = False
        except CardError:
            jpeg = True
        checks.append(("不覆盖原图；拒绝 JPEG 打印文件", clobber and jpeg))

        noise = np.random.default_rng(7).integers(0, 256, (240, 360), dtype=np.uint8)
        base = Image.fromarray(noise).filter(ImageFilter.GaussianBlur(1.5)).convert("RGB")
        moved = Image.new("RGB", base.size, (128, 128, 128))
        moved.paste(base, (12, -8))
        _, shifts = align_photos([base, moved], "xy")
        checks.append(("自动对齐找回已知的平移（12, −8 px）",
                       abs(shifts[1][0] - 12) <= 1 and abs(shifts[1][1] + 8) <= 1))

        t = make_pitch_test(tmp / "pitch.png", lpi=60, dpi=300, lens="horizontal", paper="a5", spread=0.5, step=0.1)
        with Image.open(tmp / "pitch.png") as im:
            checks.append(("节距测试：11 条、A5、300 DPI", len(t["values"]) == 11 and im.size == (
                mm_to_px(148, 300), mm_to_px(210, 300))))

        p = plan(size="card", dpi=600, lpi=75, frames=3, effect="flip")
        checks.append(("plan：600 DPI、75 LPI 每条 8 px，最多 8 帧，翻转建议 2–3 帧",
                       p["px_per_lens"] == 8.0 and p["max_frames"] == 8 and p["recommended_frames"] == [2, 3]))

        h = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--help"], capture_output=True, text=True)
        checks.append(("--help 退出 0", h.returncode == 0 and "interlace" in h.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = True
    for name, passed in checks:
        ok &= bool(passed)
        print(f"  {'pass' if passed else 'FAIL'}  {name}")
    print("自检通过" if ok else "自检未通过")
    return 0 if ok else 1


# ---------------------------------------------------------------- CLI


def _focus(text: str) -> tuple[float, float]:
    try:
        x, y = (float(v) for v in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError("--focus 写成 x,y，0–1 之间，如 0.5,0.4") from None
    return min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)


def _color(text: str) -> tuple[int, int, int]:
    t = text.strip().lstrip("#")
    if len(t) != 6:
        raise argparse.ArgumentTypeError("颜色写成 #RRGGBB")
    return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if "--selftest" in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog="lenticular.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--dpi", type=float, default=600, help="打印机原生分辨率，默认 600（爱普生用 720）")
        p.add_argument("--lpi", type=float, required=True, help="光栅片线数，节距测试找出来的实际值")
        p.add_argument("--lens", choices=["horizontal", "vertical"], help="透镜线走向；不写按效果定")

    p = sub.add_parser("plan", help="出图前算一遍：每条透镜几 px、最多几帧、有什么要提醒的")
    common(p)
    p.add_argument("--size", default="card")
    p.add_argument("--frames", type=int, required=True)
    p.add_argument("--effect", choices=list(EFFECTS), default="flip")
    p.add_argument("--bleed", type=float, default=2.0)
    p.add_argument("--portrait", action="store_true")

    p = sub.add_parser("pitch-test", help="节距测试页：找这台打印机加这张光栅片的实际 LPI")
    common(p)
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--paper", default="a4", help="a4、letter、a5、4x6 或 宽x高")
    p.add_argument("--spread", type=float, default=1.0, help="标称值上下各试多少 LPI，默认 1.0")
    p.add_argument("--step", type=float, default=0.1, help="每条差多少 LPI，默认 0.1")

    p = sub.add_parser("interlace", help="把照片交错成打印文件，顺带出预览与参数")
    common(p)
    p.add_argument("photos", nargs="+", help="照片，按出现顺序（立体按机位从左到右）")
    p.add_argument("-o", "--out", required=True, help="打印文件，.png 或 .tif")
    p.add_argument("--size", default="card", help=f"成品尺寸：{'、'.join(SIZES)}，或 宽x高 加单位")
    p.add_argument("--effect", choices=list(EFFECTS), default="flip")
    p.add_argument("--portrait", action="store_true", help="竖放")
    p.add_argument("--bleed", type=float, default=2.0, help="出血，mm，默认 2")
    p.add_argument("--margin", type=float, default=8.0, help="放裁切线与对位条的白边，mm，默认 8")
    p.add_argument("--no-marks", action="store_true", help="只要图像区（交印厂时用）")
    p.add_argument("--mirror", action="store_true", help="直接打在可打印光栅片背面时要镜像")
    p.add_argument("--reverse", action="store_true", help="翻看方向和想要的相反时加")
    p.add_argument("--fit", choices=["cover", "contain"], default="cover")
    p.add_argument("--focus", type=_focus, default=(0.5, 0.5), help="裁切时保留的中心，0–1，如 0.5,0.4")
    p.add_argument("--background", type=_color, default=(255, 255, 255), help="contain 时的填充色")
    p.add_argument("--align", choices=["none", "xy", "y"], default="none",
                   help="自动对齐：手持连拍用 xy，立体只对上下用 y")
    p.add_argument("--sharpen", type=float, default=0.0, help="透镜尺度上的锐化量，照片建议 0.5–1.0")
    p.add_argument("--hold", type=int, default=0, help="首尾两帧各多重复几格（动画两端更稳）")
    p.add_argument("--no-preview", action="store_true")
    p.add_argument("--no-viewer", action="store_true", help="不出屏幕查看页")

    p = sub.add_parser("viewer", help="只做屏幕呈现：滑条、拖动、陀螺仪，不出打印文件")
    p.add_argument("photos", nargs="+")
    p.add_argument("-o", "--out", required=True, help="查看页，.html")
    p.add_argument("--size", default="card")
    p.add_argument("--portrait", action="store_true")
    p.add_argument("--effect", choices=list(EFFECTS), default="flip")
    p.add_argument("--lens", choices=["horizontal", "vertical"], help="透镜线走向；不写按效果定")
    p.add_argument("--fit", choices=["cover", "contain"], default="cover")
    p.add_argument("--focus", type=_focus, default=(0.5, 0.5))
    p.add_argument("--background", type=_color, default=(255, 255, 255))
    p.add_argument("--align", choices=["none", "xy", "y"], default="none")
    p.add_argument("--hold", type=int, default=0)
    p.add_argument("--title", help="网页标题，默认用文件名")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "plan":
            r = plan(size=args.size, dpi=args.dpi, lpi=args.lpi, frames=args.frames, effect=args.effect,
                     lens=args.lens, bleed=args.bleed, portrait=args.portrait)
            print(f"{r['effect']}，透镜线 {r['lens_lines']}：成品 {r['trim_mm'][0]} × {r['trim_mm'][1]} mm，"
                  f"图像区 {r['image_px'][0]} × {r['image_px'][1]} px")
            print(f"每条透镜 {r['px_per_lens']} px，约 {r['lenses']} 条；最多 {r['max_frames']} 帧，"
                  f"这个效果建议 {r['recommended_frames'][0]}–{r['recommended_frames'][1]} 帧；"
                  f"现在 {r['frames']} 帧，每帧每条 {r['px_per_frame_per_lens']} px")
        elif args.cmd == "viewer":
            r = make_viewer(args.photos, args.out, size=args.size, effect=args.effect, lens=args.lens,
                            portrait=args.portrait, fit=args.fit, focus=args.focus, background=args.background,
                            align=args.align, hold=args.hold, title=args.title)
            print(f"查看页：{r['viewer']}（{EFFECT_LABEL[r['effect']]}，{len(r['photos'])} 张，透镜线 {r['lens_lines']}）")
            print("拖滑条或卡片看效果；手机上点「陀螺仪」后倾斜手机，要用 https 打开页面才读得到")
        elif args.cmd == "pitch-test":
            r = make_pitch_test(args.out, lpi=args.lpi, dpi=args.dpi, lens=args.lens or "horizontal",
                                paper=args.paper, spread=args.spread, step=args.step)
            print(f"节距测试：{r['print_file']}（{r['values'][0]:.2f}–{r['values'][-1]:.2f} LPI，共 {len(r['values'])} 条，"
                  f"标 * 的是标称值）")
            print(r["print"])
        else:
            r = make_card(args.photos, args.out, size=args.size, dpi=args.dpi, lpi=args.lpi, effect=args.effect,
                          lens=args.lens, reverse=(not EFFECTS[args.effect]["reverse"]) if args.reverse else None,
                          mirror=args.mirror,
                          bleed=args.bleed, margin=args.margin, marks=not args.no_marks, fit=args.fit,
                          focus=args.focus, background=args.background, align=args.align, sharpen=args.sharpen,
                          hold=args.hold, portrait=args.portrait, preview=not args.no_preview,
                          viewer=not args.no_viewer)
            print(f"打印文件：{r['print_file']}（{r['canvas_mm'][0]} × {r['canvas_mm'][1]} mm，"
                  f"{r['canvas_px'][0]} × {r['canvas_px'][1]} px，{r['dpi']:g} DPI）")
            print(f"{r['effect']}，{r['frames']} 帧，透镜线 {r['lens_lines']}，{r['lpi']:.2f} LPI，"
                  f"每条 {r['px_per_lens']} px{'，已镜像' if r['mirrored'] else ''}")
            if r.get("preview"):
                print(f"预览：{r['preview']}（核对交错）")
            if r.get("viewer"):
                print(f"查看页：{r['viewer']}（滑条、拖动、陀螺仪）")
            print(f"参数：{r['settings']}")
            print(r["print"])
        for w in r.get("warnings", []):
            print(f"注意：{w}")
    except (CardError, image_io.ImageIOError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
