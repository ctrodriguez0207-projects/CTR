# Posting a scheduled Trial Reel

Each slot fires a reminder into the session with: week (or series name), source_reel_id, variant.
The manifest is `reports/<week or series>-manifest.csv`.

1. `python3 pipeline/ledger.py check --reel <id> --variant <V> --platform instagram_trial`
   exit 1 = already posted -> stop (no duplicates).
2. Confirm now is inside 10:00–20:00 America/New_York and no other Trial Reel posted in the last 60 min
   and fewer than the daily cap today (ledger `updated` timestamps). The cap is 5 unless the manifest row's
   `max_per_day` column says otherwise (the user allowed 6/day for the foods_cutting series). If not, skip and report.
   One-day exception the user approved: on 2026-12-07 only, the foods_cutting posts may go out 25+ min after
   the previous Trial Reel instead of 60 (take3 G 18:30, take1 A 19:00, take1 B 19:30, take2 D retry 19:59 ET).
   take2 D's 17:43 attempt timed out with unknown outcome: before retrying, check Instagram for it; if it's there,
   record it instead of posting again.
3. Look up the row in `reports/<week>-manifest.csv`; Windsor `execute_action`:
   connector `instagram`, account `17841442270768334`, action `create_video_post`,
   params `{video_url, caption: ig_caption, trial_params: {graduation_strategy: "MANUAL"}}`.
4. On success: `ledger.py record --week W --reel R --variant V --platform instagram_trial --post-id <media id> --status posted`,
   commit + push the ledger. On failure: retry once; if it fails again leave the row `ready_manual` and report.

Caption rule: every ig_caption starts with the line `Comment "MEAL" for a custom meal plan` (the builders enforce this).
