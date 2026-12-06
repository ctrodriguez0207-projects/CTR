#!/usr/bin/env python3
"""Point manifest rows at re-uploaded files: python3 pipeline/apply_uploads.py WEEK UPLOADS_CSV"""
import csv, sys
week, up = sys.argv[1], sys.argv[2]
new = {r["file"]: r for r in csv.DictReader(open(up))}
mp = f"reports/{week}-manifest.csv"
rows = list(csv.DictReader(open(mp)))
n = 0
for r in rows:
    name = r["file"].split("/")[-1]
    if name in new:
        r["drive_file_id"], r["video_url"] = new[name]["drive_file_id"], new[name]["public_download_url"]
        n += 1
w = csv.DictWriter(open(mp, "w", newline=""), fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print(f"updated {n} rows")
