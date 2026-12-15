---
name: zoom-out-reel
description: Turns 2 to 10 photos into a looping 9:16 "zoom-out" reel in four zoom styles (classic beat jumps, fast snap, whip with motion blur, calm glide), cut to the beat of the user's song. Each photo holds the previous one as a small inset, and on the beat the view jumps out in three steps so the whole photo shrinks into its spot inside the next one. The last photo leads back to the first, so the reel loops. This is the viral hiking/travel "picture in picture" photo-dump edit (e.g. peak.hikes). Use it whenever someone wants to make a reel, TikTok or Short from a handful of photos with a zoom-out, frame-in-frame, Droste or "photo inside photo" transition, wants to "make a video like this" from such a reel, or asks for a photo-dump reel from up to 10 pictures, even if they never say "zoom".
---

# zoom-out-reel

Makes a silent 1080×1920 MP4 (30 fps, H.264) from 2–10 photos. Measured from the reference reel (peak.hikes, 12 s, 9 photos):
- 3:2 photos letterboxed on black, no border, no text
- inset about 24 % of the photo width, placed in a calm part of the next photo (sky, rock, grass)
- the zoom-out is not smooth: it cuts in 3 steps on eighth notes (100 % → 62 % → 37 % → 24 %), each held about 0.24 s
- each photo stays whole for about 3 eighths, so a cycle is about 1.2 s per photo

## Steps

1. **Collect the photos and, if there is one, the song.** Need 2 to 10 photos; more than 10 gets refused by the script, so ask which 10 to keep. Portrait or landscape both work: if most photos are portrait (phone photos usually are), the frame becomes 4:5 instead of 3:2 so nothing important gets cut. If the user gives a folder, list it and use the image files in name order unless they say otherwise. If they have the sound they want to post with as a file (mp3, m4a, wav, or a video they downloaded), use it with `--audio`.
2. **Pick the order** (the user's order wins). If they leave it to you, alternate light and dark or warm and cool photos so each jump reads clearly, and end on a photo that leads well back into the first.
3. **Check the inset spots by eye** (one small image, cheap):
   ```bash
   python3 ~/.claude/skills/zoom-out-reel/scripts/render.py <photos...> --sheet /tmp/zr-sheet.jpg
   ```
   The script prints the auto spots as JSON and draws each inset with a yellow box. Look at the sheet. If an inset covers a face, a person, the main subject or the horizon line that the photo is about, write the JSON it printed to a file, move that spot (`[fx, fy]` = top-left corner as a fraction of the photo, both between 0.04 and 0.72) and re-run with `--layout spots.json` until the sheet is clean.
4. **Render:**
   ```bash
   python3 ~/.claude/skills/zoom-out-reel/scripts/render.py <photos...> --layout spots.json -o reel.mp4 --audio song.mp3 --preview
   ```
   With `--audio` the script measures the tempo and the first beat (checked on 3 click tracks: tempo within 0.05 BPM, beat within 10 ms; on 3 real songs the tempo matched librosa within 0.2 BPM and the beat sat 1 to 2 frames early, which reads as on the beat; free-tempo epic tracks are less reliable) and prints where the sound has to start in the app. `--preview` also writes `reel-preview.mp4` with the song, only for checking. Without a song use `--bpm` (default 125).
   About 2.5 s of render time per photo. Length = photos × (hold + steps − 1) eighths, so 10 photos at 125 BPM = 12 s; with fewer photos each one is held longer so the reel still runs about 8 s.
5. **Check the result** before handing it over: pull a strip around one transition and the loop point, and look at them.
   ```bash
   ffmpeg -loglevel error -y -ss 0.5 -t 1.4 -i reel.mp4 -vf "fps=10,scale=216:-1,tile=7x2" -frames:v 1 strip.jpg
   ```
   Every step should show the old photo smaller inside the new one, with no jump in position between steps.
6. **Hand over** the MP4 path, the BPM it was cut to and, with a song, the second at which to start the sound in the app.

## Options

| Flag | Default | When to change it |
|---|---|---|
| `--audio` | none | Song file. Sets tempo and beat by itself; prefer it over guessing `--bpm`. |
| `--bpm` | 125 | Only without `--audio`: the tempo of the sound, so the cuts land on the beat. |
| `--aspect` | auto | `3:2` or `4:5` to force the photo shape in letterbox mode. |
| `--hold` | 3 (more for few photos) | Eighths a photo stays whole. Raise it (4–6) for fewer photos or a slower song. |
| `--steps` | 3 | Jumps per transition in classic style, 2 to 20. 3 is the original; 2 feels harder, 4–10 turns into a stutter zoom. |
| `--step-len` | 1 (0.5 above 4 jumps) | Eighths per jump: 1 = eighth notes, 0.5 = sixteenths, 0.25 = thirty-seconds. Keeps many jumps on the beat. |
| `--inset` | 0.24 | Inset size. Below 0.18 the inset gets hard to read on a phone. |
| `--mode` | letterbox | `fill` uses the full 9:16 screen and crops each photo to portrait. |
| `--style` | classic | The look of the zoom-out, see below. |
| `--zoom-len` | per style | Zoom length in eighths for snap, whip and glide, e.g. `0.5` for an even faster snap. |
| `--fps` | 30 / 60 | 30 for classic, 60 for the continuous styles so fast zooms stay fluid. |
| `--scale` | 1 | `2` renders a 4K master (2160×3840); post the 1080 one. |

## Styles

Pick the style with the user, because it is what makes the reel theirs. In classic, also ask how many jumps they want (`--steps`, 3 like the original, up to 20); with more than 4 jumps each one lasts a sixteenth unless they set `--step-len`. If they say "faster", "less laggy", "smoother" or "more energy", move away from classic.

| Style | What it looks like | Fits |
|---|---|---|
| `classic` | 3 hard jumps on eighth notes, like the original edit | trend copy, stop-motion feel |
| `snap` | one fast zoom on a single eighth that lands softly, with motion blur, 60 fps | upbeat songs, "less laggy" |
| `whip` | slow start, very fast middle, soft landing over 1.5 eighths, strong motion blur | action, sport, drops |
| `glide` | calm even zoom over 3 eighths | travel diaries, slow songs |

Every style keeps the same beat grid: the next photo always arrives whole on the beat, so a style change never breaks the sync with the sound.

## Sound

The file is silent on purpose. Add the trending sound in the Instagram or TikTok app, because a sound picked from the platform's library is what the algorithm links to the trend, and a song baked into the file can get muted for copyright. Pick the sound first and pass its tempo as `--bpm`; if the tempo is unknown, 120–130 fits most of these edits.

## How it works

`scripts/render.py` (Pillow, numpy, ffmpeg):
- Photos are cropped to 3:2 (or 9:16) and worked at twice the output size, then scaled down, so every step stays sharp.
- Each "whole" photo is built recursively: photo j with photo j−1 inside it, which holds j−2, four levels deep (the fourth is a few pixels and only there so nothing looks empty).
- The zoom pivots on the point that maps the inset exactly onto the frame. That is why zoom 1/inset shows exactly the previous photo and the cuts line up without a seam. The inset is redrawn at its on-screen size at every step instead of enlarging a small copy.
- Auto spots score a grid of positions by spectral-residual saliency (what the eye goes to first), edge energy, a centre penalty, a slight preference for the upper part, a push away from the very edge and a penalty for repeating the last spot. It still misses large plain subjects (a grey cup on grey), which is why step 3 looks at the sheet.
- Beat finding: spectral flux with extra weight on the kick-drum band, then a comb search over 70–180 BPM and every phase, refined in 0.05 BPM steps.
