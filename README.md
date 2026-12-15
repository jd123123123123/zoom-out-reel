# Zoom-out Reel

**Ten photos in, one looping reel out. Every photo hides the one before it, and the view jumps out on the beat of your song.**

[![test](https://github.com/jd123123123123/zoom-out-reel/actions/workflows/test.yml/badge.svg)](https://github.com/jd123123123123/zoom-out-reel/actions/workflows/test.yml)
[![license](https://img.shields.io/badge/code-MIT-informational)](LICENSE)

```bash
npx skills add jd123123123123/zoom-out-reel
```

Then give Claude your photos and say *"make me a zoom-out reel from these, fast style, with this song"*.

![Ten adventure photos, each one hiding the previous as a small inset](examples/sheet.jpg)

It is the photo-dump edit that travel and hiking accounts made viral: the whole photo shrinks into a small frame inside the next one, again and again, and the last photo leads back to the first so the reel loops forever.

## What you get

- **A 9:16 MP4** at 1080×1920, or a 4K master with `--scale 2`, ready for Instagram, TikTok and YouTube Shorts.
- **Four zoom styles**, so it looks like yours and not like the trend copy:

  | Style | Look |
  |---|---|
  | `classic` | hard jumps on the beat like the original edit, 3 by default, any number from 2 to 20 with `--steps` |
  | `snap` | one fast zoom on a single eighth that lands softly, motion blur, 60 fps |
  | `whip` | slow start, very fast middle, soft landing, strong motion blur, 60 fps |
  | `glide` | calm even zoom over three eighths |

- **Cut to your song.** Pass the song file with `--audio`. The skill measures tempo and first beat and tells you at which second to start the sound in the app. Every style keeps the same beat grid, so the next photo always lands whole on the beat.
- **Portrait or landscape.** If most photos are portrait (phone photos usually are), the frame becomes 4:5 instead of 3:2.
- **Smart inset spots.** The small frame goes where nothing matters: away from what the eye looks at first (spectral-residual saliency), away from detail and the centre. Claude checks a contact sheet before rendering and moves any inset that covers a person.

## Demo

[`examples/demo-whip.mp4`](examples/demo-whip.mp4): 10 openly licensed adventure photos, `whip` style, cut to 120 BPM, 12.5 s, 60 fps. The 4K master is attached to the [v1.0.0 release](https://github.com/jd123123123123/zoom-out-reel/releases/tag/v1.0.0). Photo credits are in [`examples/CREDITS.md`](examples/CREDITS.md).

![whip style, first five photos](examples/demo.gif)

## Run it yourself

Needs Python 3.10+, Pillow, numpy and ffmpeg.

```bash
pip install pillow numpy
python skills/zoom-out-reel/scripts/render.py photos/*.jpg --sheet sheet.jpg          # check the inset spots
python skills/zoom-out-reel/scripts/render.py photos/*.jpg --style snap --audio song.mp3 -o reel.mp4
```

| Flag | Default | |
|---|---|---|
| `--style` | classic | classic, snap, whip, glide |
| `--audio` | | song file, sets tempo and beat |
| `--bpm` | 125 | tempo without a song file |
| `--steps` | 3 | jumps per transition in classic, 2 to 20 |
| `--step-len` | 1 / 0.5 | eighths per jump, 0.5 = sixteenths |
| `--zoom-len` | per style | zoom length in eighths |
| `--hold` | 3 | eighths each photo stays whole, more when there are few photos |
| `--inset` | 0.24 | inset width as share of the photo |
| `--mode` | letterbox | `fill` uses the whole 9:16 screen |
| `--aspect` | auto | 3:2 or 4:5 photo shape |
| `--layout` | | JSON with hand-placed inset spots |
| `--scale` | 1 | 2 = 4K |
| `--fps` | 30 / 60 | 30 for classic, 60 for the continuous styles |

The video is silent on purpose. Add the sound in the app: a sound from the platform's library is what links your reel to the trend, and a song baked into the file can get muted.

## How it works

- Each "whole" photo is built recursively, photo j with photo j−1 inside, which holds j−2, four levels deep.
- The zoom pivots on the one point that maps the inset exactly onto the frame, so zoom 1/inset shows exactly the previous photo and no step ever jumps. The inset is redrawn at its on-screen size each frame instead of enlarging a small copy, and everything is worked at twice the output size.
- Motion blur averages several sub-frames across half a frame's shutter, only while the view moves.
- Beat finding: spectral flux weighted towards the kick drum band, then a comb search over 70–180 BPM and every phase, refined in 0.05 BPM steps. On three songs it matched librosa within 0.2 BPM.

## License

Code: MIT. Demo photos: CC0 or public domain, see [credits](examples/CREDITS.md).
