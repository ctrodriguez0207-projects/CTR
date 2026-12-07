#!/usr/bin/env python3
"""Formed weekly short-form pipeline: render the five A-E edits of one source Reel.

Usage:
  python3 pipeline/make_variants.py JOB.json [--week 2026-W49] [--out exports/]

JOB.json (one per source Reel):
{
  "reel_id": "C1234567890",              # Instagram media ID / shortcode
  "reel_url": "https://www.instagram.com/reel/...",
  "views": 48210,
  "source": "originals/C1234567890.mp4", # clean original, no IG text/watermark
  "captions": "originals/C1234567890.srt", # optional, timed to the ORIGINAL clip
  "strong_moment": [7.4, 10.2],           # seconds in the original, used by variant E
  "hook_band": [180, 600],                # optional: solid band (y0, y1 px of 1920) behind the hook,
                                          # for sources with a burned-in title to cover for 2.6 s
  "hooks": {                              # on-screen hooks; must match what's actually said
    "A": "...", "B": "...", "C": "...", "D": "...", "E": "..."
  }
}

Each variant is described as: a list of source segments (start, end, zoom),
a playback speed and an optional color treatment. Captions are re-timed through
the same segment map + speed, so they stay in sync after cuts and speed changes.
Output: 1080x1920, H.264/AAC, named formed_<week>_<reel_id>_<variant>.mp4
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile

W, H = 1080, 1920
FPS = 30
FONT_DIR = "/usr/share/fonts/opentype/inter"
FONT = "Inter"
# Safe zones (px, 1080x1920): IG/YT overlay ~220 top, ~420 bottom (caption + buttons), ~150 right rail.
HOOK_TOP = 260
CAPTION_BOTTOM = 560
MARGIN_L, MARGIN_R = 90, 160

SILENCE_DB = -35
SILENCE_MIN = 0.5   # gaps longer than this count as dead air (variant C)
SILENCE_KEEP = 0.12  # breath kept on each side of a trimmed gap
PUNCH_IN = 1.12      # variant D opening reframe
PUNCH_IN_SECS = 2.0


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw)


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
               "-of", "json", path]).stdout
    info = json.loads(out)
    return float(info["format"]["duration"]), any(s["codec_type"] == "audio" for s in info["streams"])


def detect_speech_segments(path, duration):
    """Return [(start, end)] of the clip with dead air removed."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af",
                          f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN}", "-f", "null", "-"],
                         text=True, capture_output=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    ends += [duration] * (len(starts) - len(ends))
    keep, cursor = [], 0.0
    for s, e in zip(starts, ends):
        s = max(s, 0.0)
        cut_from = s + SILENCE_KEEP if s > 0 else 0.0
        cut_to = e - SILENCE_KEEP if e < duration else duration
        if cut_to - cut_from <= 0.05:
            continue
        if cut_from > cursor:
            keep.append((cursor, cut_from))
        cursor = cut_to
    if cursor < duration:
        keep.append((cursor, duration))
    return keep or [(0.0, duration)]


def snap_quiet(path, t, window=0.3):
    """Move a cut point to the quietest 20 ms inside +/- window seconds (avoid clipping words)."""
    import numpy as np
    start = max(0.0, t - window)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{2 * window:.3f}",
                          "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    hop = 320
    if len(a) < hop * 3:
        return t
    rms = np.sqrt(np.convolve(a ** 2, np.ones(hop) / hop, mode="valid")[::hop // 4])
    return start + int(np.argmin(rms)) * (hop // 4) / 16000


# Per-variant look so every edit is a visibly different file (Instagram judges "new" by the
# uploaded file): its own colour grade, its own base zoom, and its own hook position.
LOOKS = {
    "A": dict(grade="eq=saturation=1.05,colorbalance=rm=0.03:gm=0.01:bm=-0.02", zoom=1.03, hook_dy=0),
    "B": dict(grade="eq=contrast=1.04:saturation=0.98,colorbalance=rm=-0.02:bm=0.04", zoom=1.06, hook_dy=60),
    "C": dict(grade="eq=contrast=1.10:saturation=1.12:gamma=0.97", zoom=1.0, hook_dy=120),
    "D": dict(grade="eq=contrast=1.06:saturation=1.10:gamma=0.98,colorbalance=rm=0.03:bm=-0.03", zoom=1.0, hook_dy=30),
    "E": dict(grade="eq=saturation=0.90:gamma=1.03:contrast=1.03,vignette=PI/6", zoom=1.05, hook_dy=90),
}


def variant_plan(letter, job, duration, has_audio):
    """Segments are (start, end, zoom) in source seconds."""
    full = [(0.0, duration, 1.0)]
    if letter == "A":
        return dict(segments=full, speed=1.0, color=False)
    if letter == "B":
        return dict(segments=full, speed=0.9, color=False)
    if letter == "C":
        segs = detect_speech_segments(job["source"], duration) if has_audio else [(0.0, duration)]
        return dict(segments=[(s, e, 1.0) for s, e in segs], speed=1.1, color=False)
    if letter == "D":
        if job.get("reframe_open", True) and duration > PUNCH_IN_SECS + 1:
            segs = [(0.0, PUNCH_IN_SECS, PUNCH_IN), (PUNCH_IN_SECS, duration, 1.0)]
        else:
            segs = full
        return dict(segments=segs, speed=1.0, color=True)
    if letter == "E":
        s, e = job["strong_moment"]
        s, e = max(0.0, float(s)), min(duration, float(e))
        if has_audio:
            s = max(0.0, snap_quiet(job["source"], s))
            e = min(duration, snap_quiet(job["source"], e)) if e < duration - 0.3 else duration
        if s < 1.0:  # strong line is already near the top: just cut the lead-in
            segs = [(s, duration, 1.0)]
        else:        # cold open: strongest line first, then the full clip
            segs = [(s, e, 1.0), (0.0, duration, 1.0)]
        return dict(segments=segs, speed=1.0, color=False)
    raise ValueError(letter)


def with_look(letter, plan):
    look = LOOKS[letter]
    plan["segments"] = [(a, b, round(z * look["zoom"], 3)) for a, b, z in plan["segments"]]
    plan["grade"] = look["grade"]
    plan["hook_dy"] = look["hook_dy"]
    return plan


# ---------- captions ----------

def parse_srt(path):
    def ts(x):
        h, m, rest = x.strip().replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(rest)
    cues = []
    for block in re.split(r"\n\s*\n", open(path, encoding="utf-8-sig").read().strip()):
        lines = block.strip().splitlines()
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue
        a, b = lines[idx].split("-->")
        cues.append((ts(a), ts(b), " ".join(lines[idx + 1:]).strip()))
    return cues


def retime(cues, segments, speed):
    """Map source-timed cues through the segment list and speed. A cue can appear
    more than once (E repeats the strong moment) or be clipped at a cut."""
    out, offset = [], 0.0
    for s, e, _ in segments:
        for a, b, text in cues:
            lo, hi = max(a, s), min(b, e)
            if hi - lo > 0.08:
                out.append(((offset + lo - s) / speed, (offset + hi - s) / speed, text))
        offset += e - s
    return out


def ass_time(t):
    t = max(t, 0)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_escape(text):
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


HOOK_SECS = 1.0  # user: on-screen text lasts about a second, then gets out of the way


def write_ass(path, hook, cues, hook_secs=HOOK_SECS, band=None, hook_y=None):
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,{FONT},90,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,18,0,8,{MARGIN_L},{MARGIN_R},{HOOK_TOP},1
Style: HookO,{FONT},62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,5,{MARGIN_L},{MARGIN_R},0,1
Style: Cap,{FONT},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,2,{MARGIN_L},{MARGIN_R},{CAPTION_BOTTOM},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    if band:  # centre the hook in the solid band drawn by build_filter
        tag = f"{{\\an5\\pos({W // 2},{(band[0] + band[1]) // 2})\\bord5\\3c&H000000&\\4a&HFF&}}"
    elif hook_y:  # no box: bold white text with a thick black outline, centred at hook_y
        tag = f"{{\\an5\\pos({W // 2},{hook_y})\\fad(120,200)}}"
    else:
        tag = "{\\fad(0,200)}"
    style = "HookO" if (hook_y and not band) else "Hook"
    ev = [f"Dialogue: 1,{ass_time(0)},{ass_time(hook_secs)},{style},,0,0,0,,{tag}{ass_escape(hook)}"]
    for a, b, text in cues:
        ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Cap,,0,0,0,,{ass_escape(text)}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(ev) + "\n")


# ---------- render ----------

def build_filter(plan, has_audio, ass_path, band=None):
    parts, labels = [], []
    for i, (s, e, z) in enumerate(plan["segments"]):
        v = (f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS,"
             f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}")
        if z > 1.0:
            zw, zh = int(W * z) // 2 * 2, int(H * z) // 2 * 2
            v += f",scale={zw}:{zh},crop={W}:{H}"
        parts.append(v + f",setsar=1,fps={FPS}[v{i}]")
        labels.append(f"[v{i}]")
        if has_audio:
            parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,"
                         f"aresample=48000[a{i}]")
            labels.append(f"[a{i}]")
    n = len(plan["segments"])
    parts.append("".join(labels) + f"concat=n={n}:v=1:a={1 if has_audio else 0}"
                 + ("[vc][ac]" if has_audio else "[vc]"))
    v = f"[vc]setpts=PTS/{plan['speed']}"
    if plan.get("grade"):
        v += "," + plan["grade"]
    if band:
        v += (f",drawbox=x=0:y={band[0]}:w=iw:h={band[1] - band[0]}:color=black:t=fill"
              f":enable='lt(t,{HOOK_SECS})'")
    v += f",fps={FPS},subtitles=filename='{ass_path}':fontsdir='{FONT_DIR}',format=yuv420p[vout]"
    parts.append(v)
    if has_audio:
        a = "[ac]" + (f"atempo={plan['speed']}" if plan["speed"] != 1.0 else "anull") + "[aout]"
        parts.append(a)
    return ";".join(parts)


def render_variant(job, letter, week, out_dir):
    duration, has_audio = probe(job["source"])
    plan = with_look(letter, variant_plan(letter, job, duration, has_audio))
    cues = retime(parse_srt(job["captions"]), plan["segments"], plan["speed"]) if job.get("captions") else []
    out = os.path.join(out_dir, f"formed_{week}_{job['reel_id']}_{letter}.mp4")
    with tempfile.TemporaryDirectory() as td:
        ass = os.path.join(td, "subs.ass")
        band = job.get("hook_band")
        write_ass(ass, job["hooks"][letter], cues, band=band, hook_y=(job["hook_y"] + plan["hook_dy"]) if job.get("hook_y") else None)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", job["source"],
               "-filter_complex", build_filter(plan, has_audio, ass, band), "-map", "[vout]"]
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(job.get("crf", 20)), "-movflags", "+faststart", out]
        run(cmd)
    out_dur, _ = probe(out)
    return dict(file=out, variant=letter, speed=plan["speed"], segments=len(plan["segments"]),
                duration=round(out_dur, 2), hook=job["hooks"][letter])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    iso = dt.date.today().isocalendar()
    ap.add_argument("--week", default=f"{iso[0]}-W{iso[1]:02d}")
    ap.add_argument("--out", default="exports")
    ap.add_argument("--variants", default="ABCDE")
    args = ap.parse_args()
    job = json.load(open(args.job))
    missing = [v for v in args.variants if not job.get("hooks", {}).get(v)]
    if missing:
        sys.exit(f"missing hooks for variants: {missing}")
    if not os.path.exists(job["source"]):
        sys.exit(f"MISSING SOURCE FILE for {job['reel_id']}: {job['source']}")
    out_dir = os.path.join(args.out, args.week)
    os.makedirs(out_dir, exist_ok=True)
    results = [render_variant(job, v, args.week, out_dir) for v in args.variants]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
