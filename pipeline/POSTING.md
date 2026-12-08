# Posting a scheduled Trial Reel

Each slot fires a reminder into the session with: week (or series name), source_reel_id, variant.
The manifest is `reports/<week or series>-manifest.csv`.

1. `python3 pipeline/ledger.py check --reel <id> --variant <V> --platform instagram_trial`
   exit 1 = already posted -> stop (no duplicates).
2. Confirm now is inside 10:00–20:00 America/New_York, no other Trial Reel posted within the gap, and fewer than
   the daily cap today (ledger `updated` timestamps, UTC). Cap = the manifest row's `max_per_day` (default 5) and
   gap = its `min_gap_min` (default 60). foods_cutting: the user set 9/day (3 per take) and 30-minute gaps,
   Dec 8–12. If the row has no `video_url` yet (edit not rendered/uploaded), skip and report. If not, skip and report.
3. Look up the row in `reports/<week>-manifest.csv`; Windsor `execute_action`:
   connector `instagram`, account `17841442270768334`, action `create_video_post`,
   params `{video_url, caption: ig_caption, trial_params: {graduation_strategy: "MANUAL"}}`.
4. On success: `ledger.py record --week W --reel R --variant V --platform instagram_trial --post-id <media id> --status posted`,
   commit + push the ledger. On failure: retry once; if it fails again leave the row `ready_manual` and report.
   On a timeout (outcome unknown) do NOT retry — the post usually goes through anyway; leave the row and ask the
   user to check Instagram, then record it as posted (`--post-id unknown_confirmed_by_user`) once they confirm.

Caption rule: every ig_caption starts with the line `Comment "MEAL" for a custom meal plan` (the builders enforce this).
