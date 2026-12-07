# Posting a scheduled Trial Reel

Each slot fires a reminder into the session with: week (or series name), source_reel_id, variant.
The manifest is `reports/<week or series>-manifest.csv`.

1. `python3 pipeline/ledger.py check --reel <id> --variant <V> --platform instagram_trial`
   exit 1 = already posted -> stop (no duplicates).
2. Confirm now is inside 10:00–20:00 America/New_York and no other Trial Reel posted in the last 60 min
   and fewer than the daily cap today (ledger `updated` timestamps). The cap is 5 unless the manifest row's
   `max_per_day` column says otherwise (the user allowed 6/day for the foods_cutting series). If not, skip and report.
3. Look up the row in `reports/<week>-manifest.csv`; Windsor `execute_action`:
   connector `instagram`, account `17841442270768334`, action `create_video_post`,
   params `{video_url, caption: ig_caption, trial_params: {graduation_strategy: "MANUAL"}}`.
4. On success: `ledger.py record --week W --reel R --variant V --platform instagram_trial --post-id <media id> --status posted`,
   commit + push the ledger. On failure: retry once; if it fails again leave the row `ready_manual` and report.
