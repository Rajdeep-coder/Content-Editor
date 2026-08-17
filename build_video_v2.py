#!/usr/bin/env python3
"""
build_video.py (v2) — Flexible faceless-video assembler.

Supports:
  - Images AND real video clips mixed in the same timeline
  - Narration is now OPTIONAL (music-only or silent videos work too)
  - Music is optional (unchanged)
  - Captions are optional (unchanged)
  - Many more motion styles: in, out, left, right, up, down, diag, static, random
  - Many more transition styles between clips (fade, slide, wipe, circleopen,
    dissolve, pixelize, radial, random...) instead of only "fade"

CONFIG CSV FORMAT:
    path,duration_seconds,media_type,zoom,transition

    path            - image or video file
    duration_seconds- how long this clip shows (for video, it will be trimmed
                       or looped to this length)
    media_type      - image | video
    zoom            - in | out | left | right | up | down | diag | static | random
                       (ignored for media_type=video, video clips play as-is)
    transition      - fade | wipeleft | wiperight | wipeup | wipedown |
                       slideleft | slideright | slideup | slidedown |
                       circleopen | circleclose | dissolve | pixelize |
                       radial | smoothleft | random
                       (this is the transition used going INTO the next clip;
                       leave blank on the last row, it's unused)

Example row:
    img1.jpg,6.0,image,in,fade
    clip1.mp4,4.0,video,,slideleft
    img2.jpg,5.0,image,random,random

USAGE:
    python3 build_video.py --config shots.csv \
        [--narration voice.mp3] [--music music.mp3] [--captions captions.srt] \
        --output final.mp4

    All of --narration, --music, --captions are optional. At least one
    audio source (narration or music) is recommended but not required —
    without either, the output will have no audio track.
"""

import argparse
import csv
import random
import subprocess
import sys
import os

FPS = 30
WIDTH = 1920
HEIGHT = 1080
XFADE_DURATION = 0.4  # seconds of crossfade overlap between clips

ZOOM_STYLES = ["in", "out", "left", "right", "up", "down", "diag", "static"]
TRANSITION_STYLES = [
    "fade", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown",
    "circleopen", "circleclose", "dissolve", "pixelize",
    "radial", "smoothleft", "smoothright",
]


def read_config(path):
    shots = []
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if rows and rows[0][0].strip().lower() == "path":
        rows = rows[1:]
    for row in rows:
        if not row or not row[0].strip():
            continue
        row = row + [""] * (5 - len(row))  # pad missing trailing columns
        p, duration, media_type, zoom, transition = [c.strip() for c in row[:5]]
        media_type = media_type.lower() if media_type else "image"
        zoom = zoom.lower() if zoom else "in"
        transition = transition.lower() if transition else "fade"

        if zoom == "random":
            zoom = random.choice(ZOOM_STYLES)
        if transition == "random":
            transition = random.choice(TRANSITION_STYLES)
        if transition not in TRANSITION_STYLES:
            transition = "fade"
        if zoom not in ZOOM_STYLES:
            zoom = "in"

        shots.append({
            "path": p,
            "duration": float(duration),
            "type": media_type,
            "zoom": zoom,
            "transition": transition,
        })
    return shots


def image_filter(shot, index):
    d = shot["duration"]
    frames = int(round(d * FPS))
    zoom = shot["zoom"]

    zoom_expr_map = {
        "in":     "zoom+0.0015",
        "out":    "if(eq(on,1),1.15,max(1.001,zoom-0.0015))",
        "left":   "1.08",
        "right":  "1.08",
        "up":     "1.08",
        "down":   "1.08",
        "diag":   "zoom+0.0012",
        "static": "1.0",
    }
    z_expr = zoom_expr_map[zoom]

    if zoom == "left":
        x_expr, y_expr = "if(eq(on,1),(iw-iw/zoom),(x-2))", "ih/2-(ih/zoom/2)"
    elif zoom == "right":
        x_expr, y_expr = "if(eq(on,1),0,(x+2))", "ih/2-(ih/zoom/2)"
    elif zoom == "up":
        x_expr, y_expr = "iw/2-(iw/zoom/2)", "if(eq(on,1),(ih-ih/zoom),(y-2))"
    elif zoom == "down":
        x_expr, y_expr = "iw/2-(iw/zoom/2)", "if(eq(on,1),0,(y+2))"
    elif zoom == "diag":
        x_expr, y_expr = "if(eq(on,1),0,(x+1.2))", "if(eq(on,1),0,(y+1.2))"
    else:  # in, out, static
        x_expr, y_expr = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"

    filt = (
        f"[{index}:v]"
        f"scale=3840:2160:force_original_aspect_ratio=increase,"
        f"crop=3840:2160,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"setsar=1"
        f"[v{index}]"
    )
    return filt


def video_filter(shot, index):
    d = shot["duration"]
    filt = (
        f"[{index}:v]"
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={WIDTH}:{HEIGHT},"
        f"fps={FPS},setsar=1,"
        f"trim=duration={d},setpts=PTS-STARTPTS,"
        f"loop=loop=-1:size=32767:start=0,trim=duration={d},setpts=PTS-STARTPTS"
        f"[v{index}]"
    )
    return filt


def build_filter_complex(shots):
    filters = []
    durations = [s["duration"] for s in shots]

    for i, shot in enumerate(shots):
        if shot["type"] == "video":
            filters.append(video_filter(shot, i))
        else:
            filters.append(image_filter(shot, i))

    n = len(shots)
    if n == 1:
        filters.append("[v0]format=yuv420p[vout]")
        return ";".join(filters), durations[0]

    cumulative = durations[0]
    prev_label = "v0"
    for i in range(1, n):
        out_label = f"vx{i}" if i < n - 1 else "vout_pre"
        offset = cumulative - XFADE_DURATION
        transition = shots[i - 1]["transition"]
        filters.append(
            f"[{prev_label}][v{i}]xfade=transition={transition}:duration={XFADE_DURATION}:offset={offset:.3f}[{out_label}]"
        )
        cumulative = cumulative + durations[i] - XFADE_DURATION
        prev_label = out_label

    filters.append(f"[{prev_label}]format=yuv420p[vout]")
    return ";".join(filters), cumulative


def build_command(shots, narration, music, captions, output):
    filter_complex, total_duration = build_filter_complex(shots)

    cmd = ["ffmpeg", "-y"]
    for shot in shots:
        if shot["type"] == "video":
            cmd += ["-i", shot["path"]]
        else:
            cmd += ["-loop", "1", "-i", shot["path"]]

    next_input_idx = len(shots)
    narration_idx = None
    music_idx = None

    if narration:
        narration_idx = next_input_idx
        cmd += ["-i", narration]
        next_input_idx += 1

    if music:
        music_idx = next_input_idx
        cmd += ["-i", music]
        next_input_idx += 1

    video_out_label = "vout"
    if captions:
        escaped = captions.replace(":", "\\:")
        filter_complex += (
            f";[vout]subtitles={escaped}:force_style="
            f"'FontName=Arial,FontSize=20,PrimaryColour=&H00FFFFFF,"
            f"OutlineColour=&H00000000,BorderStyle=1,Outline=1,Alignment=2,MarginV=60'[vcaptioned]"
        )
        video_out_label = "vcaptioned"

    # ---- audio graph: handle every combination ----
    audio_map = None
    if narration_idx is not None and music_idx is not None:
        filter_complex += (
            f";[{music_idx}:a]volume=0.12,aloop=loop=-1:size=2e9[music_low]"
            f";[{narration_idx}:a][music_low]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        audio_map = "[aout]"
    elif narration_idx is not None:
        audio_map = f"{narration_idx}:a"
    elif music_idx is not None:
        filter_complex += f";[{music_idx}:a]aloop=loop=-1:size=2e9,atrim=duration={total_duration:.3f}[aout]"
        audio_map = "[aout]"
    # else: no audio at all — audio_map stays None

    cmd += ["-filter_complex", filter_complex]
    cmd += ["-map", f"[{video_out_label}]"]
    if audio_map:
        cmd += ["-map", audio_map if audio_map.startswith("[") else f"{audio_map}"]
    cmd += ["-t", f"{total_duration:.3f}"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
    if audio_map:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-r", str(FPS)]
    cmd += [output]
    return cmd


def main():
    ap = argparse.ArgumentParser(description="Assemble a faceless video from images and/or video clips.")
    ap.add_argument("--config", required=True, help="CSV: path,duration_seconds,media_type,zoom,transition")
    ap.add_argument("--narration", default=None, help="Optional narration audio file")
    ap.add_argument("--music", default=None, help="Optional background music file")
    ap.add_argument("--captions", default=None, help="Optional .srt captions file to burn in")
    ap.add_argument("--output", required=True, help="Output mp4 path")
    args = ap.parse_args()

    if not os.path.exists(args.config):
        sys.exit(f"Config not found: {args.config}")
    if args.narration and not os.path.exists(args.narration):
        sys.exit(f"Narration file not found: {args.narration}")
    if args.music and not os.path.exists(args.music):
        sys.exit(f"Music file not found: {args.music}")
    if args.captions and not os.path.exists(args.captions):
        sys.exit(f"Captions file not found: {args.captions}")

    shots = read_config(args.config)
    if not shots:
        sys.exit("No shots found in config CSV.")
    for shot in shots:
        if not os.path.exists(shot["path"]):
            sys.exit(f"Media file not found: {shot['path']}")

    cmd = build_command(shots, args.narration, args.music, args.captions, args.output)

    print(f"Running ffmpeg with {len(shots)} clips "
          f"({sum(1 for s in shots if s['type']=='image')} images, "
          f"{sum(1 for s in shots if s['type']=='video')} video clips)...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("FFMPEG ERROR:\n", result.stderr[-4000:])
        sys.exit(1)
    print(f"Done. Output written to {args.output}")


if __name__ == "__main__":
    main()
