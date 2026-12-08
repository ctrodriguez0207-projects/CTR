#!/usr/bin/env python3
"""Render a "numbered list" Reel from a raw talking-head take.

Template (from the user's example video): a title block at the top
("HOW TO EAT" / "(CUTTING)" / category), numbers 1-5 down one side, and each
item's cut-out image popping in next to its number the moment it is said.
The first item said in a category lands on #5, the last on #1. The list
clears when the next category starts.

Item timings come from offline speech alignment (pocketsphinx, restricted to
the series' item phrases), so no network model download is needed.

    python3 pipeline/make_list_reel.py SERIES.json TAKE.mp4 OUT.mp4 --look A [--side left|right]
    python3 pipeline/make_list_reel.py SERIES.json TAKE.mp4 --align-only

SERIES.json:
    {"title": "HOW TO EAT", "subtitle": "(CUTTING)",
     "categories": [{"name": "PROTEIN", "items": [{"phrase": "chicken breast", "image": "path.png"}, ...]}, ...]}
Image paths are relative to the JSON file. Images should be transparent PNG cut-outs.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
FONT = os.path.join(FONT_DIR, "Anton-Regular.ttf")  # numbers always use Anton
# Title font per look, with a size multiplier (Bebas/Oswald run narrow and small).
FONTS = {"A": ("Anton-Regular.ttf", 1.0), "B": ("BebasNeue-Regular.ttf", 1.15), "C": ("ArchivoBlack-Regular.ttf", 0.82),
         "D": ("Oswald-Bold.ttf", 0.95), "E": ("Montserrat-Black.ttf", 0.8), "F": ("Anton-Regular.ttf", 1.0),
         "G": ("ArchivoBlack-Regular.ttf", 0.82), "H": ("BebasNeue-Regular.ttf", 1.15),
         "I": ("Teko-Bold.ttf", 1.2), "J": ("BarlowCondensed-Black.ttf", 1.1), "K": ("AlfaSlabOne-Regular.ttf", 0.78),
         "L": ("Poppins-Black.ttf", 0.76), "M": ("Rubik-Black.ttf", 0.8), "N": ("Teko-Bold.ttf", 1.2),
         "O": ("BarlowCondensed-Black.ttf", 1.1), "P": ("AlfaSlabOne-Regular.ttf", 0.78), "Q": ("Poppins-Black.ttf", 0.76)}
MAX_TEXT_W = 980

# Layout (1080x1920). IG top bar ~0-180, bottom caption/UI from ~1650, right button rail x>960 below y~1000.
TITLE_Y, SUB_Y, CAT_Y = 205, 345, 425
ROW_Y = [700, 905, 1110, 1315, 1520]          # centres of rows 1..5
IMG_BOX = (250, 185)
LAYOUT = {
    "left": dict(num_x=45, img_cx=245, slide=-1),
    "right": dict(num_x=640, img_cx=830, slide=1),
}
END_HOLD = 0.8  # freeze the last frame so the final item is seen

LOOKS = {
    "A": dict(grade="eq=saturation=1.05,colorbalance=rm=0.03:gm=0.01:bm=-0.02", zoom=1.0, cat_color="black", anim="slide"),
    "B": dict(grade="eq=contrast=1.04:saturation=0.98,colorbalance=rm=-0.02:bm=0.04", zoom=1.04, cat_color="0xFFD400", anim="drop"),
    "C": dict(grade="eq=contrast=1.10:saturation=1.12:gamma=0.97", zoom=1.02, cat_color="white", anim="slide"),
    "D": dict(grade="eq=contrast=1.06:saturation=1.10:gamma=0.98,colorbalance=rm=0.03:bm=-0.03", zoom=1.06, cat_color="0x3DDC84", anim="drop"),
    "E": dict(grade="eq=saturation=0.92:gamma=1.03:contrast=1.03,vignette=PI/7", zoom=1.03, cat_color="0xFF5A36", anim="slide"),
    "F": dict(grade="eq=brightness=0.02:saturation=1.08,colorbalance=rh=0.03:bh=-0.03", zoom=1.08, cat_color="0x4FC3F7", anim="fade"),
    "G": dict(grade="eq=contrast=1.08:saturation=0.85:gamma=1.02,colorbalance=bs=0.03", zoom=1.01, cat_color="black", anim="drop"),
    "H": dict(grade="eq=contrast=1.05:saturation=1.15,colorbalance=rm=0.04:gm=0.02:bm=-0.04,vignette=PI/6", zoom=1.05, cat_color="0xFFD400", anim="fade"),
    # I-Q (added 2026-12-08): new fonts plus title colour / title box / number colour and two more image animations.
    "I": dict(grade="eq=contrast=1.05:saturation=1.1,colorbalance=rm=0.05:gm=0.02:bm=-0.05", zoom=1.03, cat_color="0xFFD400",
              anim="rise", title_color="0xFFD400"),
    "J": dict(grade="eq=contrast=1.07:saturation=0.95,colorbalance=rm=-0.03:bm=0.05:bh=0.03", zoom=1.07, cat_color="white",
              anim="sweep", title_box="black@0.75"),
    "K": dict(grade="eq=contrast=1.14:saturation=1.05:gamma=0.95", zoom=1.0, cat_color="0xFF5A36", anim="slide", num_color="0xFFD400"),
    "L": dict(grade="eq=contrast=1.02:saturation=0.8:gamma=1.04,vignette=PI/6", zoom=1.05, cat_color="0x3DDC84",
              anim="fade", title_box="0xE53935@0.95"),
    "M": dict(grade="eq=contrast=1.08:saturation=1.22,colorbalance=bs=0.02", zoom=1.02, cat_color="0x4FC3F7", anim="drop",
              num_color="0x4FC3F7"),
    "N": dict(grade="eq=contrast=1.12:saturation=0.35:gamma=1.0", zoom=1.04, cat_color="0xFFD400", anim="rise"),
    "O": dict(grade="eq=saturation=1.08:gamma=1.02,colorbalance=rm=0.04:rh=0.03:bh=-0.04,vignette=PI/5", zoom=1.06,
              cat_color="black", anim="sweep", title_color="0xFFD400"),
    "P": dict(grade="eq=contrast=1.06:saturation=0.9,colorbalance=rs=-0.03:bs=0.04:bm=0.03", zoom=1.02, cat_color="white",
              anim="drop", title_box="black@0.6"),
    "Q": dict(grade="eq=brightness=0.02:contrast=1.04:saturation=1.12,colorbalance=rm=0.03:bm=-0.03", zoom=1.04,
              cat_color="0xFF5A36", anim="rise", num_color="0xFF5A36"),
}


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path], text=True)
    return float(out.strip())


# ---------- alignment ----------

def align(series, take):
    from pocketsphinx import Decoder
    phrases = [it["phrase"].lower() for c in series["categories"] for it in c["items"]]
    with tempfile.TemporaryDirectory() as td:
        gram = os.path.join(td, "g.gram")
        with open(gram, "w") as f:
            f.write("#JSGF V1.0;\ngrammar g;\n<item> = " + " | ".join(phrases) + ";\n"
                    "public <s> = ([and] <item>)+;\n")
        raw = os.path.join(td, "a.raw")
        run(["ffmpeg", "-v", "error", "-y", "-i", take, "-ac", "1", "-ar", "16000", "-f", "s16le", raw])
        d = Decoder(samprate=16000, jsgf=gram, loglevel="FATAL")
        d.start_utt()
        d.process_raw(open(raw, "rb").read(), full_utt=True)
        d.end_utt()
        words = [(s.word.split("(")[0], s.start_frame / 100, s.end_frame / 100)
                 for s in d.seg() if s.word not in ("<s>", "</s>", "<sil>", "[NOISE]")]
    # Collapse word runs into phrase hits.
    hits, i = [], 0
    by_len = sorted(phrases, key=lambda p: -len(p.split()))
    while i < len(words):
        for p in by_len:
            n = len(p.split())
            if [w for w, _, _ in words[i:i + n]] == p.split():
                hits.append((p, words[i][1], words[i + n - 1][2]))
                i += n
                break
        else:
            i += 1
    # Walk categories in order: each item's first hit after the previous category ended.
    timeline, cursor = [], 0.0
    for c in series["categories"]:
        names = {it["phrase"].lower() for it in c["items"]}
        found = {}
        for p, a, b in hits:
            if p in names and p not in found and a >= cursor:
                found[p] = (a, b)
        missing = names - set(found)
        if missing:
            raise SystemExit(f"{os.path.basename(take)}: not heard in {c['name']}: {sorted(missing)}")
        order = sorted(found.items(), key=lambda kv: kv[1][0])
        timeline.append(dict(name=c["name"], items=[(p, a, b) for p, (a, b) in order]))
        cursor = max(b for _, (a, b) in order)
    return timeline


# ---------- layout helpers ----------

def prep_image(src, dst):
    im = Image.open(src).convert("RGBA")
    bbox = im.getchannel("A").point(lambda a: 255 if a > 12 else 0).getbbox()
    if bbox:
        im = im.crop(bbox)
    im.thumbnail(IMG_BOX, Image.LANCZOS)
    im.save(dst)
    return im.size


def esc(t):
    return t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


# ---------- render ----------

def fit_size(fontfile, text, size):
    from PIL import ImageFont
    while size > 30:
        f = ImageFont.truetype(fontfile, size)
        if f.getlength(text) + 16 <= MAX_TEXT_W:
            return size
        size -= 4
    return size


def render(series, series_dir, take, out, look_key, side, title_idx=None, mirror=False):
    look = LOOKS[look_key]
    titles = series.get("titles") or [[series["title"], series["subtitle"]]]
    if title_idx is None:
        title_idx = sorted(LOOKS).index(look_key)
    title, subtitle = titles[title_idx % len(titles)]
    tfont, tmul = FONTS[look_key]
    tfont = os.path.join(FONT_DIR, tfont)
    tl = align(series, take)
    dur = duration(take)
    total = dur + END_HOLD
    lay = LAYOUT[side]
    images = {it["phrase"].lower(): os.path.join(series_dir, it["image"])
              for c in series["categories"] for it in c["items"]}

    td = tempfile.mkdtemp()
    inputs = ["-i", take]
    z = look["zoom"]
    chains = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"crop=iw/{z}:ih/{z},scale={W}:{H},setsar=1,fps={FPS},{'hflip,' if mirror else ''}{look['grade']},"
              f"tpad=stop_mode=clone:stop_duration={END_HOLD}[v0]"]
    last = "v0"
    # Text: title, subtitle, numbers, category per window.
    def dt(text, size, y, color="white", border=7, bcolor="black", x="(w-text_w)/2", enable=None, font=FONT, box=None):
        e = f":enable='{enable}'" if enable else ""
        b = f":box=1:boxcolor={box}:boxborderw=16" if box else ""
        return (f"drawtext=fontfile={font}:text='{esc(text)}':fontsize={size}:fontcolor={color}:"
                f"borderw={0 if box else border}:bordercolor={bcolor}:x={x}:y={y}{b}{e}")
    ts_ = fit_size(tfont, title, int(128 * tmul))
    ss_ = fit_size(tfont, subtitle, int(66 * tmul))
    cs_ = int(96 * tmul)
    sub_y = TITLE_Y + int(ts_ * 1.12)
    cat_y = sub_y + int(ss_ * 1.25)
    tcol, tbox = look.get("title_color", "white"), look.get("title_box")
    if tbox:
        sub_y += 14
        cat_y += 28
    texts = [dt(title, ts_, TITLE_Y, color=tcol, font=tfont, box=tbox),
             dt(subtitle, ss_, sub_y, border=5, font=tfont, box=tbox)]
    for i, y in enumerate(ROW_Y):
        texts.append(dt(f"{i + 1}.", 92, y - 58, color=look.get("num_color", "white"), x=str(lay["num_x"]), border=6))
    # A category's list stays up until the next one is under way, so its last item is seen for >= 0.7s.
    starts = [0.0] + [min(max(c["items"][0][1] - 0.15, p["items"][-1][1] + 0.7), c["items"][0][1] + 0.45)
                      for p, c in zip(tl, tl[1:])]
    ends = starts[1:] + [total + 1]
    for c, a, b in zip(tl, starts, ends):
        col = look["cat_color"]
        bcol = "white" if col == "black" else "black"
        texts.append(dt(c["name"], cs_, cat_y, color=col, border=6, bcolor=bcol, font=tfont,
                        enable=f"between(t,{a:.3f},{b:.3f})"))
    chains.append(f"[{last}]" + ",".join(texts) + "[vt]")
    last = "vt"
    # Images.
    n = 1
    for c, a_start, a_end in zip(tl, starts, ends):
        k = len(c["items"])
        for j, (phrase, t0, _t1) in enumerate(c["items"]):
            row = (5 - k) + (k - 1 - j)  # first said -> bottom row
            pth = os.path.join(td, f"i{n}.png")
            w, h = prep_image(images[phrase], pth)
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", pth]
            ts = max(0.0, t0 - 0.05, a_start)
            x0 = lay["img_cx"] - w / 2
            y0 = ROW_Y[row] - h / 2
            if look["anim"] == "slide":
                xe = f"{x0:.0f}+{lay['slide'] * 70}*max(0\\,1-(t-{ts:.3f})/0.18)"
                ye = f"{y0:.0f}"
            elif look["anim"] == "fade":
                xe, ye = f"{x0:.0f}", f"{y0:.0f}"
            elif look["anim"] == "rise":
                xe = f"{x0:.0f}"
                ye = f"{y0:.0f}+60*max(0\\,1-(t-{ts:.3f})/0.18)"
            elif look["anim"] == "sweep":
                xe = f"{x0:.0f}-{lay['slide'] * 140}*max(0\\,1-(t-{ts:.3f})/0.22)"
                ye = f"{y0:.0f}"
            else:
                xe = f"{x0:.0f}"
                ye = f"{y0:.0f}-60*max(0\\,1-(t-{ts:.3f})/0.18)"
            chains.append(f"[{n}:v]format=rgba,fade=in:st={ts:.3f}:d=0.14:alpha=1[im{n}]")
            chains.append(f"[{last}][im{n}]overlay=x='{xe}':y='{ye}':"
                          f"enable='between(t,{ts:.3f},{a_end:.3f})'[o{n}]")
            last = f"o{n}"
            n += 1
    chains.append(f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,apad=pad_dur={END_HOLD}[aout]")
    fc = ";\n".join(chains)
    with open(os.path.join(td, "fc.txt"), "w") as f:
        f.write(fc)
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex_script", os.path.join(td, "fc.txt"),
         "-map", f"[{last}]", "-map", "[aout]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", out])
    return dict(side=side, mirror=mirror, look=look_key, title=title, subtitle=subtitle, timeline=tl, duration=round(total, 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("series")
    ap.add_argument("take")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--look", default="A", choices=sorted(LOOKS))
    ap.add_argument("--side", default="left", choices=["left", "right"],
                    help="side the list goes on: the side away from the speaker")
    ap.add_argument("--title-idx", type=int, help="which series title to use (default: by look)")
    ap.add_argument("--mirror", action="store_true", help="flip the footage left-right (pass the side for the flipped frame)")
    ap.add_argument("--align-only", action="store_true")
    a = ap.parse_args()
    series = json.load(open(a.series))
    if a.align_only:
        for c in align(series, a.take):
            print(c["name"], " | ".join(f"{p}@{t0:.2f}" for p, t0, _ in c["items"]))
        return
    info = render(series, os.path.dirname(os.path.abspath(a.series)), a.take, a.out, a.look, a.side, a.title_idx, a.mirror)
    print(json.dumps(info))


if __name__ == "__main__":
    sys.exit(main())
