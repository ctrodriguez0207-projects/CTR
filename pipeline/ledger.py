#!/usr/bin/env python3
"""Posting plan + dedup ledger for the weekly batch.

  plan:   python3 pipeline/ledger.py plan --week 2026-W49 --start 2026-12-07 R1 R2 R3 R4 R5
          Writes a rotation (A of every reel, then B of every reel, ...) so edits of the
          same Reel never run back-to-back, spread across 7 days, for both platforms.
          Rows start as status=ready_manual until a scheduler confirms a post ID.
  record: python3 pipeline/ledger.py record --week W --reel R --variant A --platform youtube_shorts --post-id XYZ
          Refuses to record a second post for the same (reel, variant, platform).
  check:  python3 pipeline/ledger.py check --reel R --variant A --platform instagram_trial
          Exit 1 if that edit was already scheduled/posted (call this before every upload).
"""
import argparse
import csv
import datetime as dt
import os
import sys

LEDGER = os.path.join(os.path.dirname(__file__), "..", "ledger", "posts.csv")
FIELDS = ["week", "source_reel_id", "variant", "platform", "file", "slot",
          "scheduled_post_id", "status", "updated"]
PLATFORMS = ["instagram_trial", "youtube_shorts"]
# Posting slots (local time). 25 edits over 7 days -> 3-4 per day.
SLOT_TIMES = ["07:15", "12:10", "17:40", "20:05"]


def load():
    if not os.path.exists(LEDGER):
        return []
    with open(LEDGER, newline="") as f:
        return list(csv.DictReader(f))


def save(rows):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def key(r):
    return (r["source_reel_id"], r["variant"], r["platform"])


def done(rows, reel, variant, platform):
    return any(key(r) == (reel, variant, platform) and r["status"] in ("scheduled", "posted")
               for r in rows)


def plan(args):
    rows = load()
    order = [(reel, v) for v in "ABCDE" for reel in args.reels]
    start = dt.date.fromisoformat(args.start)
    per_day = -(-len(order) // 7)
    added = 0
    for i, (reel, v) in enumerate(order):
        day = start + dt.timedelta(days=i // per_day)
        slot = f"{day} {SLOT_TIMES[i % per_day]}"
        for p in PLATFORMS:
            if any(key(r) == (reel, v, p) for r in rows):
                continue
            rows.append(dict(week=args.week, source_reel_id=reel, variant=v, platform=p,
                             file=f"exports/{args.week}/formed_{args.week}_{reel}_{v}.mp4",
                             slot=slot, scheduled_post_id="", status="ready_manual",
                             updated=dt.datetime.now().isoformat(timespec="seconds")))
            added += 1
    save(rows)
    print(f"added {added} rows to {os.path.normpath(LEDGER)}")


def record(args):
    rows = load()
    if done(rows, args.reel, args.variant, args.platform):
        sys.exit(f"DUPLICATE: {args.reel} {args.variant} {args.platform} already scheduled/posted")
    match = [r for r in rows if key(r) == (args.reel, args.variant, args.platform)]
    if not match:
        sys.exit("no planned row for that edit; run `plan` first")
    match[0].update(scheduled_post_id=args.post_id, status=args.status,
                    updated=dt.datetime.now().isoformat(timespec="seconds"))
    save(rows)


def check(args):
    sys.exit(1 if done(load(), args.reel, args.variant, args.platform) else 0)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--week", required=True)
    p.add_argument("--start", required=True)
    p.add_argument("reels", nargs="+")
    r = sub.add_parser("record")
    c = sub.add_parser("check")
    for s in (r, c):
        s.add_argument("--reel", required=True)
        s.add_argument("--variant", required=True, choices=list("ABCDE"))
        s.add_argument("--platform", required=True, choices=PLATFORMS)
    r.add_argument("--week", required=True)
    r.add_argument("--post-id", required=True)
    r.add_argument("--status", default="scheduled", choices=["scheduled", "posted"])
    a = ap.parse_args()
    {"plan": plan, "record": record, "check": check}[a.cmd](a)


if __name__ == "__main__":
    main()
