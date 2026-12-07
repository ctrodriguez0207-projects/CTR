#!/usr/bin/env python3
"""Join ledger slots + job hooks + Drive upload IDs into reports/<week>-manifest.csv (one row per edit)."""
import csv, json, sys
week = sys.argv[1]
CTA_FIRST = 'Comment "MEAL" for a custom meal plan'  # always the caption's first line
CTA = "Dm me “formed” for 1:1 fitness coaching"
LEAD = {
    "Df58XU0K3Vo": "How to eat on a bulk, carbs to drinks. Save this for your next grocery run.",
    "Df_Hin3h2WO": "How to eat on a cut without starving. Save this.",
    "DfqzbGXqOY6": "Simple meals to build muscle without the dirty bulk.",
    "DfoKhhYK4CM": "Getting shredded doesn't take hours of cooking.",
    "Dfu9SKHqmpn": "Easy meals to get lean on a 9–5 schedule.",
}
ups = {r["file"]: r for r in csv.DictReader(open(f"reports/{week}-uploads.csv"))}
rows = []
for r in csv.DictReader(open("ledger/posts.csv")):
    if r["week"] != week or r["platform"] != "instagram_trial":
        continue
    job = json.load(open(f"jobs/{week}/{r['source_reel_id']}.json"))
    f = r["file"].split("/")[-1]
    hook = job["hooks"][r["variant"]].replace("\n", " ")
    rows.append(dict(slot=r["slot"], source_reel_id=r["source_reel_id"], source_url=job["reel_url"],
                     source_views=job["views"], variant=r["variant"], hook=hook, file=f,
                     drive_file_id=ups.get(f, {}).get("drive_file_id", ""),
                     video_url=ups.get(f, {}).get("public_download_url", ""),
                     ig_caption=f"{CTA_FIRST}\n\n{LEAD[r['source_reel_id']]}\n\n{CTA}",
                     yt_title=(hook if len(hook) <= 90 else hook[:87] + "...") + " #shorts"))
with open(f"reports/{week}-manifest.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
missing = [r["file"] for r in rows if not r["video_url"]]
print(f"{len(rows)} rows; missing uploads: {len(missing)}")
