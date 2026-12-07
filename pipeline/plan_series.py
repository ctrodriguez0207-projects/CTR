#!/usr/bin/env python3
"""Plan a raw-footage series: each take posts twice a day for 4 days (8 looks, A-H).

    python3 pipeline/plan_series.py --series foods_cutting --start 2026-12-08 --max-per-day 6 take1 take2 take3

Writes reports/<series>-manifest.csv (slot, source_reel_id, variant, file, ig_caption, max_per_day;
drive_file_id/video_url filled later by apply_uploads.py) and adds instagram_trial rows to the ledger.
Looks rotate so each take uses all 8 once and takes don't share a look on the same day.
Slots: evenly spaced 10:20-19:45 ET, >= 60 min apart. Captions: reports/<series>-captions.txt, one per line
(literal \\n for line breaks), cycled.
"""
import argparse, csv, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import ledger

LOOKS = "ABCDEFGH"
DAYS, PER_TAKE = 4, 2


def slots(n):
    first, last = 10 * 60 + 20, 19 * 60 + 45
    step = (last - first) / (n - 1)
    mins = [round(first + i * step) for i in range(n)]
    assert all(b - a >= 60 for a, b in zip(mins, mins[1:]))
    return [f"{m // 60:02d}:{m % 60:02d}" for m in mins]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--max-per-day", type=int, default=5)
    ap.add_argument("takes", nargs="+")
    a = ap.parse_args()
    per_day = len(a.takes) * PER_TAKE
    if per_day > a.max_per_day:
        sys.exit(f"{per_day}/day needed but max is {a.max_per_day}; ask the user before raising it")
    caps = [l.rstrip("\n").replace("\\n", "\n") for l in open(f"reports/{a.series}-captions.txt") if l.strip()]
    CTA_FIRST = 'Comment "MEAL" for a custom meal plan'  # always the caption's first line
    caps = [c if c.startswith(CTA_FIRST) else f"{CTA_FIRST}\n\n{c}" for c in caps]
    times = slots(per_day)
    start = dt.date.fromisoformat(a.start)
    out, n = [], 0
    for d in range(DAYS):
        # interleave takes: t1 t2 t3 t1 t2 t3 so the same take is ~half a day apart
        for r in range(PER_TAKE):
            for ti, take in enumerate(a.takes):
                look = LOOKS[(d * PER_TAKE + r + ti * 3) % 8]
                slot = f"{start + dt.timedelta(days=d)} {times[r * len(a.takes) + ti]} ET"
                out.append(dict(slot=slot, source_reel_id=f"{a.series}_{take}", variant=look,
                                file=f"exports/{a.series}/{a.series}_{take}_{look}.mp4",
                                drive_file_id="", video_url="", ig_caption=caps[n % len(caps)],
                                max_per_day=a.max_per_day))
                n += 1
    # each take must use every look exactly once
    for take in a.takes:
        got = sorted(r["variant"] for r in out if r["source_reel_id"].endswith(take))
        assert got == list(LOOKS), (take, got)
    out.sort(key=lambda r: r["slot"])
    path = f"reports/{a.series}-manifest.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    rows = ledger.load()
    added = 0
    for r in out:
        if any(ledger.key(x) == (r["source_reel_id"], r["variant"], "instagram_trial") for x in rows):
            continue
        rows.append(dict(week=a.series, source_reel_id=r["source_reel_id"], variant=r["variant"],
                         platform="instagram_trial", file=r["file"], slot=r["slot"], scheduled_post_id="",
                         status="ready_manual", updated=dt.datetime.now().isoformat(timespec="seconds")))
        added += 1
    ledger.save(rows)
    print(f"{len(out)} posts -> {path}; {added} ledger rows added")


if __name__ == "__main__":
    main()
