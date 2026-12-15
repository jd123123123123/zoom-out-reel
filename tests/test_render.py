"""Fast checks for the zoom-out reel renderer: geometry, timing, beat finding."""
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/zoom-out-reel/scripts"))
import render  # noqa: E402


def photos(n=4, w=600, h=400):
    rng = np.random.default_rng(0)
    return [Image.fromarray(rng.integers(0, 255, (h, w, 3), dtype=np.uint8)) for _ in range(n)]


def test_zoom_at_inverse_inset_shows_previous_photo_exactly():
    """The pivot maths: zoom 1/s must equal the previous whole photo, so steps never jump."""
    p = photos()
    reel = render.Reel(p, [(0.1, 0.1), (0.6, 0.2), (0.3, 0.6), (0.7, 0.7)], 0.25)
    a = np.asarray(reel.view(2, 1 / 0.25 - 1e-9), float)
    b = np.asarray(reel.full(1), float)
    assert np.abs(a - b).mean() < 6


@pytest.mark.parametrize("style", list(render.STYLES))
def test_every_style_lands_whole_on_the_beat_and_loops(style):
    ease, zlen, _ = render.STYLES[style]
    zlen = zlen or 1.0
    n, s, steps, hold = 5, 0.24, 3, 3
    cyc = hold + steps - 1
    for j in range(n):
        assert render.state(j * cyc, n, s, steps, hold, ease, zlen) == (j, 1.0)
    # just before the loop point we are zooming into photo 0
    jj, z = render.state(n * cyc - 0.01, n, s, steps, hold, ease, zlen)
    assert jj == 0 and z >= 1.0


@pytest.mark.parametrize("style", ["snap", "whip", "glide"])
def test_continuous_zoom_is_monotonic(style):
    ease, zlen, _ = render.STYLES[style]
    zs = [render.state(t, 3, 0.24, 3, 3, ease, zlen)[1] for t in np.linspace(5 - zlen + 0.001, 4.999, 200)]
    assert all(a >= b - 1e-9 for a, b in zip(zs, zs[1:]))


@pytest.mark.parametrize("bpm,first", [(128, 0.37), (96, 0.475), (140, 0.05)])
def test_beat_grid_on_click_track(tmp_path, bpm, first):
    sr = 22050
    x = np.random.default_rng(1).standard_normal(sr * 20).astype(np.float32) * 0.02
    t = first
    while t < 20:
        i, k = int(t * sr), np.arange(int(0.15 * sr))
        seg = x[i:i + len(k)]
        seg += (0.9 * np.exp(-k / 1500) * np.sin(2 * np.pi * 60 * k / sr))[: len(seg)]
        t += 60 / bpm
    wav = tmp_path / "c.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1",
                    "-i", "-", str(wav)], input=x.tobytes(), check=True)
    got_bpm, got_first = render.beat_grid(wav)
    assert abs(got_bpm - bpm) < 0.2
    beat = 60 / bpm
    d = (got_first - first) % beat
    assert min(d, beat - d) < 0.02


def test_end_to_end_small_render(tmp_path):
    files = []
    for i, im in enumerate(photos(3)):
        f = tmp_path / f"{i}.jpg"
        im.save(f)
        files.append(str(f))
    out = tmp_path / "r.mp4"
    subprocess.run([sys.executable, str(Path(render.__file__)), *files, "-o", str(out),
                    "--scale", "0.25", "--style", "snap"], check=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(out)], capture_output=True, text=True).stdout)
    assert 7 < dur < 9


@pytest.mark.parametrize("steps,steplen", [(2, 1.0), (4, 1.0), (10, 0.5), (20, 0.25)])
def test_any_number_of_jumps_is_monotonic_and_lands_on_the_beat(steps, steplen):
    n, s, hold = 4, 0.24, 3
    cyc = hold + (steps - 1) * steplen
    zs = [render.state(t, n, s, steps, hold, "steps", 0, steplen)[1]
          for t in np.linspace(hold + 1e-6, cyc - 1e-6, 400)]
    assert all(a >= b - 1e-12 for a, b in zip(zs, zs[1:]))
    assert len(set(round(z, 9) for z in zs)) == steps - 1  # every jump shows up
    assert render.state(cyc, n, s, steps, hold, "steps", 0, steplen) == (1, 1.0)
