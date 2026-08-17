# Faceless Video Builder — ffmpeg pipeline (v2)

This replaces the manual Shotcut keyframing workflow. Give it a CSV of
images and/or real video clips, plus optional narration, optional music,
optional captions — it outputs a finished 1080p MP4 with motion and
transitions between every clip, automatically.

## v2 — what's new
- **Everything audio-related is now optional.** Run it with narration only,
  music only, both, or neither (silent output, no audio track at all).
- **Mix real video clips with still images** in the same timeline — set
  `media_type` to `video` for any row, it will loop/trim to your chosen
  duration and play alongside your Ken Burns images.
- **8 motion styles** instead of 4: `in, out, left, right, up, down, diag,
  static`, plus `random` to auto-pick a different one per image so a long
  video doesn't feel repetitive.
- **16 transition styles** between clips (`fade, wipeleft, slideright,
  circleopen, dissolve, pixelize, radial...`) instead of only fade, plus
  `random` to vary them automatically.

USE `build_video_v2.py` GOING FORWARD — it's a superset of v1, fully backward
compatible with old 3-column CSVs (media_type/zoom/transition default
sensibly if left blank).

## Requirements
Already installed on Ubuntu by default:
```
sudo apt install ffmpeg python3
```

## How to use it

1. Put all your images, narration mp3, music mp3, and captions .srt in one folder.
2. Create a `shots.csv` file listing every clip in order:

```csv
path,duration_seconds,media_type,zoom,transition
img1.jpg,6.0,image,in,fade
clip1.mp4,4.0,video,,slideleft
img2.jpg,5.5,image,random,random
img3.jpg,6.0,image,left,dissolve
```

   - `media_type`: `image` or `video` — mix both freely in one video
   - `zoom`: `in, out, left, right, up, down, diag, static, random`
     (ignored for video rows — leave blank)
   - `transition`: `fade, wipeleft, wiperight, wipeup, wipedown, slideleft,
     slideright, slideup, slidedown, circleopen, circleclose, dissolve,
     pixelize, radial, smoothleft, smoothright, random`
   - Use `random` on either column to let the script vary it automatically
     so a long video doesn't feel repetitive

3. Run it — narration, music, and captions are all optional now:

```bash
# Full version — narration + music + captions
python3 build_video_v2.py --config shots.csv \
  --narration voice.mp3 --music music.mp3 --captions captions.srt \
  --output final_video.mp4

# Music only, no voice narration
python3 build_video_v2.py --config shots.csv \
  --music music.mp3 --output final_video.mp4

# Silent, just the visual sequence
python3 build_video_v2.py --config shots.csv --output final_video.mp4
```

## Getting captions (.srt)
Use Whisper to auto-generate captions from your narration file:
```bash
pip install openai-whisper --break-system-packages
whisper voice.mp3 --model small --output_format srt
OR
python3 -m whisper voice.mp3 --model small --output_format srt
```
This creates `voice.srt` — pass that as `--captions`.

## Getting exact durations for your shots.csv
Listen to your narration and note the timestamp where each new
image/beat should start. Subtract consecutive timestamps to get each
image's duration. This is the same timing work you were already doing in
Shotcut — it just goes into the CSV instead of dragging clip edges.

## What this fixes vs. Shotcut GUI
- No manual keyframing per image — zoom direction is one word in a CSV
- No GUI hangs — it's a command-line render, same ffmpeg engine Shotcut
  uses under the hood, just scripted directly
- Fully repeatable — next video is just a new CSV + new files, same command
- Captions auto-burn from a .srt instead of manual text track placement

## If something fails
The script prints ffmpeg's actual error at the end if it fails — paste
that error back and it can be diagnosed precisely, unlike a silent GUI hang.
