#!/usr/bin/env python3
"""Zoom-out photo loop reel ("picture in picture" Droste edit).

Every photo carries the previous photo as a small inset. On the beat the view
jumps out in steps, so the full photo shrinks into its inset spot inside the
next photo. The last photo leads back into the first, so the reel loops.

Usage:
  render.py photo1.jpg ... photo10.jpg -o reel.mp4 [--bpm 125] [--layout layout.json]
  render.py ... --sheet sheet.jpg   # only the contact sheet, no video

Needs Pillow, numpy and ffmpeg on PATH.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

OUT_W, OUT_H = 1080, 1920
FPS = 30


# ---------- loading ---------------------------------------------------------

def load(path: Path, w: int, h: int) -> Image.Image:
    """Open, honour EXIF rotation, centre-crop to w:h, resize with Lanczos."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.45))


# ---------- inset placement -------------------------------------------------

def saliency(gray: np.ndarray) -> np.ndarray:
    """Spectral-residual saliency (Hou & Zhang 2007): what the eye goes to first."""
    f = np.fft.fft2(gray)
    log_amp = np.log(np.abs(f) + 1e-9)
    k = np.ones((3, 3)) / 9
    pad = np.pad(log_amp, 1, mode="wrap")
    avg = sum(pad[i:i + log_amp.shape[0], j:j + log_amp.shape[1]] * k[i, j] for i in range(3) for j in range(3))
    sal = np.abs(np.fft.ifft2(np.exp(log_amp - avg + 1j * np.angle(f)))) ** 2
    img = Image.fromarray((255 * sal / (sal.max() + 1e-12)).astype("uint8")).filter(ImageFilter.GaussianBlur(3))
    return np.asarray(img, float)


def busy_map(img: Image.Image) -> np.ndarray:
    """Where an inset would hurt: salient subjects, detail and the centre. High = keep free."""
    ww = 160
    hh = round(ww * img.height / img.width)
    small = img.convert("L").resize((ww, hh), Image.BILINEAR)
    sal = saliency(np.asarray(small, float) / 255)
    edges = np.asarray(small.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.BoxBlur(2)), float)
    yy, xx = np.mgrid[0:hh, 0:ww]
    centre = np.exp(-(((xx - ww / 2) / (ww * 0.2)) ** 2 + ((yy - hh * 0.55) / (hh * 0.28)) ** 2))
    m = sal / (sal.mean() + 1e-6) + 0.6 * edges / (edges.mean() + 1e-6) + 1.0 * centre
    # grow the "keep free" zones a little so an inset never touches a subject
    grown = np.asarray(Image.fromarray(np.clip(m * 40, 0, 255).astype("uint8")).filter(ImageFilter.MaxFilter(7)), float) / 40
    return 0.5 * m + 0.5 * grown


def auto_spot(img: Image.Image, s: float, avoid: tuple[float, float] | None) -> tuple[float, float]:
    """Return the inset's top-left corner as fractions of the photo (fx, fy)."""
    m = busy_map(img)
    hh, ww = m.shape
    rw, rh = max(1, round(ww * s)), max(1, round(hh * s))
    margin = 0.05
    best, best_xy = None, (0.12, 0.12)
    for fy in np.linspace(margin, 1 - margin - s, 13):
        for fx in np.linspace(margin, 1 - margin - s, 15):
            x0, y0 = round(fx * ww), round(fy * hh)
            score = m[y0:y0 + rh, x0:x0 + rw].mean()
            score += 0.3 * fy  # skies and upper thirds first, like the original edit
            edge_gap = min(fx, fy, 1 - s - fx, 1 - s - fy)
            score += 0.5 * math.exp(-edge_gap / 0.05)  # sit a little inward, not jammed in a corner
            if avoid is not None:  # do not park every inset on the same spot
                score += 0.6 * math.exp(-((fx - avoid[0]) ** 2 + (fy - avoid[1]) ** 2) / 0.02)
            if best is None or score < best:
                best, best_xy = score, (float(fx), float(fy))
    return best_xy


# ---------- composition -----------------------------------------------------

class Reel:
    def __init__(self, photos: list[Image.Image], spots: list[tuple[float, float]], s: float):
        self.p, self.spots, self.s = photos, spots, s
        self.n = len(photos)
        self.W, self.H = photos[0].size
        self._full: dict[int, Image.Image] = {}

    def rect(self, j: int) -> tuple[float, float, float, float]:
        fx, fy = self.spots[j]
        return fx * self.W, fy * self.H, self.s * self.W, self.s * self.H

    def full(self, j: int, depth: int = 4) -> Image.Image:
        """Photo j with photo j-1 inside it, which holds j-2, and so on."""
        if depth == 0:
            return self.p[j]
        key = (j, depth)
        if key in self._full:
            return self._full[key]
        im = self.p[j].copy()
        x, y, w, h = self.rect(j)
        inner = self.full((j - 1) % self.n, depth - 1)
        im.paste(inner.resize((round(w), round(h)), Image.LANCZOS), (round(x), round(y)))
        self._full[key] = im
        return im

    def view(self, j: int, z: float) -> Image.Image:
        """Photo j zoomed by z (1 = whole photo, 1/s = its inset fills the frame).

        The zoom pivots on the point that maps the inset onto the frame, so
        z = 1/s shows exactly photo j-1 and the steps between are seamless.
        """
        W, H, s = self.W, self.H, self.s
        x, y, w, h = self.rect(j)
        px, py = x / (1 - s), y / (1 - s)
        # source box of photo j that is visible at zoom z
        bx0, by0 = px - px / z, py - py / z
        box = (bx0, by0, bx0 + W / z, by0 + H / z)
        out = self.p[j].resize((W, H), Image.LANCZOS, box=box)
        # the inset, drawn fresh at its on-screen size so it stays sharp
        ix, iy = px + z * (x - px), py + z * (y - py)
        iw, ih = z * w, z * h
        inner = self.full((j - 1) % self.n)
        if iw >= W - 0.5:
            return inner.copy()
        out.paste(inner.resize((round(iw), round(ih)), Image.LANCZOS), (round(ix), round(iy)))
        return out


def place(frame: Image.Image, mode: str) -> Image.Image:
    if mode == "fill":
        return frame.resize((OUT_W, OUT_H), Image.LANCZOS)
    canvas = Image.new("RGB", (OUT_W, OUT_H), (0, 0, 0))
    ph = round(OUT_W * frame.height / frame.width)
    canvas.paste(frame.resize((OUT_W, ph), Image.LANCZOS), (0, (OUT_H - ph) // 2))
    return canvas


# ---------- timeline --------------------------------------------------------

STYLES = {
    # name: (easing, zoom length in eighths, motion blur subframes)
    "classic": ("steps", None, 1),   # the original edit: 3 hard jumps on the beat
    "snap": ("expo-out", 1.0, 5),    # one fast whoosh that lands softly, on one eighth
    "whip": ("expo-in-out", 1.5, 7), # slow start, very fast middle, soft landing
    "glide": ("sine", 3.0, 1),       # calm, even zoom over three eighths
}

EASE = {
    "sine": lambda q: 0.5 - 0.5 * math.cos(math.pi * q),
    "expo-out": lambda q: 1.0 if q >= 1 else (1 - 2 ** (-10 * q)) / (1 - 2 ** -10),
    "expo-in-out": lambda q: q if q in (0, 1) else (
        2 ** (20 * q - 10) / 2 if q < 0.5 else (2 - 2 ** (-20 * q + 10)) / 2),
}


def state(t: float, n: int, s: float, steps: int, hold: int, ease: str, zlen: float,
          steplen: float = 1.0) -> tuple[int, float]:
    """(photo index, zoom) at time t, measured in eighth notes.

    One cycle per photo, hold + (steps - 1) * steplen eighths long. In
    "steps" the view jumps out in `steps` equal log-steps after the hold, one
    jump every `steplen` eighths (1 = eighth notes, 0.5 = sixteenths); otherwise it zooms continuously during the last
    `zlen` eighths of the cycle and lands exactly on the next cycle's beat.
    After n cycles the reel is back at photo 0, so the file loops.
    """
    cyc = hold + (steps - 1) * steplen
    j = int(t // cyc) % n
    r = t - (t // cyc) * cyc
    nxt = (j + 1) % n
    if ease == "steps":
        if r < hold:
            return j, 1.0
        k = min(steps - 1, int((r - hold) / steplen + 1e-9) + 1)
        return nxt, (1 / s) ** (1 - k / steps)
    zlen = min(zlen, cyc - 0.5)
    start = cyc - zlen
    if r < start:
        return j, 1.0
    q = EASE[ease]((r - start) / zlen)
    return nxt, (1 / s) ** (1 - q)


def frames(reel: Reel, bpm: float, steps: int, hold: int, ease: str, zlen: float, blur: int, mode: str,
           steplen: float = 1.0):
    tick = 60 / bpm / 2
    total = round(reel.n * (hold + (steps - 1) * steplen) * tick * FPS)
    last_key, last_frame = None, None
    for f in range(total):
        t = f / FPS / tick
        j, z = state(t, reel.n, reel.s, steps, hold, ease, zlen, steplen)
        if blur <= 1 or z == 1.0:
            if (j, z) != last_key:  # holds repeat the same picture, render it once
                last_key, last_frame = (j, z), place(reel.view(j, z), mode)
            yield last_frame
            continue
        last_key = None
        # motion blur: average sub-frames across the shutter (half a frame)
        acc = None
        for k in range(blur):
            tk = (f + 0.5 * k / blur) / FPS / tick
            jk, zk = state(tk, reel.n, reel.s, steps, hold, ease, zlen, steplen)
            arr = np.asarray(reel.view(jk, zk), np.float32)
            acc = arr if acc is None else acc + arr
        yield place(Image.fromarray((acc / blur + 0.5).astype(np.uint8)), mode)


# ---------- beat ------------------------------------------------------------

def beat_grid(audio: Path, sr: int = 22050) -> tuple[float, float]:
    """Tempo (BPM) and time of the first strong beat (s) of a song file.

    Spectral flux onsets, tempo from the autocorrelation of that envelope
    (60-180 BPM, mild preference around 120), phase from the beat grid that
    collects the most onset energy.
    """
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(audio), "-t", "60", "-ac", "1",
                          "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    if len(x) < sr * 4:
        sys.exit("audio is shorter than 4 s")
    hop, n = 256, 1024
    frames_ = np.lib.stride_tricks.sliding_window_view(x, n)[::hop] * np.hanning(n)
    mag = np.log1p(10 * np.abs(np.fft.rfft(frames_, axis=1)))
    d = np.maximum(0, np.diff(mag, axis=0))
    low = int(250 * n / sr)  # kick drum band, so the grid locks on beats, not hi-hats
    flux = d.sum(axis=1) / d.shape[1] + 4 * d[:, 1:low].sum(axis=1) / low
    env = np.maximum(flux - np.convolve(flux, np.ones(32) / 32, mode="same"), 0)
    env /= env.max() + 1e-9
    # time of each envelope sample: the onset is first seen when it enters the
    # Hann window's bulk, about LAG seconds after the frame start
    t_env = (np.arange(len(env)) + 1) * hop / sr + 0.5 * n / sr

    def comb(bpm: float) -> tuple[float, float]:
        period = 60 / bpm
        best = (-1.0, 0.0)
        for ph in np.arange(0, period, 0.01):
            beats = np.arange(ph, t_env[-1], period)
            s = np.interp(beats, t_env, env).sum() / len(beats)
            if s > best[0]:
                best = (s, ph)
        return best

    # coarse pass, then refine around the winner
    cands = []
    for bpm in np.arange(70, 180, 0.5):
        s, ph = comb(bpm)
        cands.append((s * np.exp(-0.5 * (np.log2(bpm / 120) / 1.2) ** 2), bpm, ph))
    _, b0, _ = max(cands)
    _, bpm, first = max((comb(b)[0], b, comb(b)[1]) for b in np.arange(b0 - 0.6, b0 + 0.6, 0.05))
    return round(float(bpm), 2), round(float(first), 3)


# ---------- output ----------------------------------------------------------

def sheet(reel: Reel, path: Path) -> None:
    """Contact sheet of every final state, small enough to check by eye."""
    tw = 360
    th = round(tw * reel.H / reel.W)
    cols = min(5, reel.n)
    rows = math.ceil(reel.n / cols)
    out = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 30) + 8), (24, 24, 24))
    d = ImageDraw.Draw(out)
    for j in range(reel.n):
        c, r = j % cols, j // cols
        x0, y0 = 8 + c * (tw + 8), 8 + r * (th + 30)
        out.paste(reel.full(j).resize((tw, th), Image.LANCZOS), (x0, y0 + 22))
        fx, fy = reel.spots[j]
        d.text((x0, y0 + 4), f"{j + 1}  inset {fx:.2f},{fy:.2f}", fill=(255, 220, 0))
        x, y, w, h = reel.rect(j)
        k = tw / reel.W
        d.rectangle([x0 + x * k, y0 + 22 + y * k, x0 + (x + w) * k, y0 + 22 + (y + h) * k], outline=(255, 220, 0))
    out.save(path, quality=88)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photos", nargs="+", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("zoom-reel.mp4"))
    ap.add_argument("--bpm", type=float, default=125, help="song tempo; one step = one eighth note")
    ap.add_argument("--audio", type=Path, help="song file: measure tempo and first beat instead of --bpm")
    ap.add_argument("--preview", action="store_true",
                    help="with --audio: also write <out>-preview.mp4 with the song, for checking only")
    ap.add_argument("--aspect", choices=["auto", "3:2", "4:5"], default="auto",
                    help="photo shape in letterbox mode; auto = 4:5 if most photos are portrait")
    ap.add_argument("--hold", type=int, default=None,
                    help="eighths each photo stays whole (default 3, more for few photos so the reel runs ~8 s)")
    ap.add_argument("--steps", type=int, default=3,
                    help="jumps per transition in classic style, 2-20 (default 3, as in the original)")
    ap.add_argument("--step-len", type=float, default=None,
                    help="eighths per jump: 1 = eighth notes, 0.5 = sixteenths "
                         "(default 1 for up to 4 jumps, 0.5 above)")
    ap.add_argument("--inset", type=float, default=0.24, help="inset width as share of the photo (default 0.24)")
    ap.add_argument("--mode", choices=["letterbox", "fill"], default="letterbox",
                    help="letterbox = 3:2 photos on black like the original, fill = full 9:16 frame")
    ap.add_argument("--style", choices=list(STYLES), default="classic",
                    help="classic = 3 beat jumps like the original, snap = fast whoosh, "
                         "whip = very fast middle, glide = calm continuous zoom")
    ap.add_argument("--zoom-len", type=float, help="zoom length in eighths for snap/whip/glide (overrides the style)")
    ap.add_argument("--fps", type=int, choices=[30, 60], default=None,
                    help="frame rate; default 30 for classic, 60 for the continuous styles")
    ap.add_argument("--smooth", action="store_true", help="same as --style glide (kept for old commands)")
    ap.add_argument("--layout", type=Path, help='JSON {"spots": [[fx, fy], ...]} to set inset corners by hand')
    ap.add_argument("--sheet", type=Path, help="write the contact sheet and stop")
    ap.add_argument("--scale", type=float, default=1.0, help="render size factor, 2 = 4K master")
    a = ap.parse_args()

    if not 2 <= len(a.photos) <= 10:
        sys.exit("Use 2 to 10 photos.")
    global OUT_W, OUT_H, FPS
    OUT_W, OUT_H = round(1080 * a.scale) // 2 * 2, round(1920 * a.scale) // 2 * 2
    pw = OUT_W * 2  # work at 2x so the steps stay crisp after the downscale
    aspect = a.aspect
    if aspect == "auto":
        portrait = 0
        for p in a.photos:
            w, h = ImageOps.exif_transpose(Image.open(p)).size
            portrait += h > w
        aspect = "4:5" if portrait > len(a.photos) / 2 else "3:2"
    if a.mode == "fill":
        ph = round(pw * 16 / 9)
    else:
        ph = round(pw * (5 / 4 if aspect == "4:5" else 2 / 3))
        print(f"photo shape: {aspect}")
    offset = 0.0
    if a.audio:
        a.bpm, offset = beat_grid(a.audio)
        print(f"beat: {a.bpm:g} BPM, first beat at {offset:.2f} s in the song")
    photos = [load(p, pw, ph) for p in a.photos]

    if a.layout:
        spots = [tuple(xy) for xy in json.loads(a.layout.read_text())["spots"]]
        if len(spots) != len(photos):
            sys.exit(f"layout has {len(spots)} spots for {len(photos)} photos")
    else:
        spots, prev = [], None
        for im in photos:
            prev = auto_spot(im, a.inset, prev)
            spots.append(prev)
        print(json.dumps({"spots": [[round(x, 3), round(y, 3)] for x, y in spots]}))

    if a.smooth:
        a.style = "glide"
    ease, zlen, blur = STYLES[a.style]
    if a.zoom_len:
        zlen = a.zoom_len
    if not 2 <= a.steps <= 20:
        sys.exit("--steps must be between 2 and 20")
    steplen = a.step_len or (1.0 if a.steps <= 4 else 0.5)
    jump_s = steplen * 30 / a.bpm
    # fast jump runs need 60 fps, or single jumps would last only a frame or two
    FPS = a.fps or (30 if ease == "steps" and jump_s >= 4 / 30 else 60)
    if a.hold is None:  # 3 like the original, longer when few photos would make it too short
        a.hold = 3
        while len(photos) * (a.hold + (a.steps - 1) * steplen) * 30 / a.bpm < 7.5 and a.hold < 8:
            a.hold += 1
    reel = Reel(photos, spots, a.inset)
    if a.sheet:
        sheet(reel, a.sheet)
        print(f"sheet: {a.sheet}")
        return 0

    a.out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-an", str(a.out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    for fr in frames(reel, a.bpm, a.steps, a.hold, ease, zlen, blur, a.mode, steplen):
        proc.stdin.write(fr.tobytes())
        n += 1
    proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    print(f"video: {a.out}  {n} frames, {n / FPS:.2f} s, {len(photos)} photos, {a.bpm:g} BPM, style {a.style}, {FPS} fps"
          + (f", {a.steps} jumps every {steplen:g} eighth" if ease == "steps" else ""))
    if a.audio and a.preview:
        prev = a.out.with_name(a.out.stem + "-preview.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(a.out), "-ss", f"{offset:.3f}",
                        "-i", str(a.audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "192k", "-shortest", str(prev)], check=True)
        print(f"preview with song: {prev} (do not post this one, add the sound in the app)")
    if a.audio:
        print(f"in the app: start the sound at {offset:.2f} s so the jumps land on the beat")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
