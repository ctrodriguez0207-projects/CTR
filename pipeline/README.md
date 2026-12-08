# Formed weekly short-form pipeline

Weekly loop: top 5 eligible Reels → 5 edits each (A–E) → Instagram Trial Reels + YouTube Shorts.

## Variants
| | Pace | Edit | Hook angle |
|---|---|---|---|
| A | 1.0× | original | stronger on-screen hook |
| B | 0.9× | original | the viewer's problem |
| C | 1.1× | dead air trimmed (gaps > 0.5s cut to 0.24s) | the result or takeaway |
| D | 1.0× | subtle warm grade, 1.12× punch-in on first 2s | curiosity |
| E | 1.0× | strongest line cold-opened in first 2s | speaks directly to the viewer |

Captions (SRT timed to the original) are re-timed through every cut and speed change.
Hook: top safe zone (y≥260). Captions: above bottom UI (560px margin), clear of right button rail.
Output: 1080×1920 H.264/AAC, `exports/<week>/formed_<week>_<reelId>_<variant>.mp4`.

## Run
```bash
python3 pipeline/make_variants.py jobs/<reelId>.json --week 2026-W49   # see docstring for job format
python3 pipeline/ledger.py plan --week 2026-W49 --start 2026-12-07 <reelId1> ... <reelId5>
python3 pipeline/ledger.py check  --reel <id> --variant A --platform instagram_trial   # before each upload
python3 pipeline/ledger.py record --week 2026-W49 --reel <id> --variant A --platform instagram_trial --post-id <id>
```
Trial Reel slots: max 5/day, at least 60 min apart, 10am–8pm ET, spread over 7+ days.
`ledger/posts.csv` is the dedup log (reel, variant, platform, slot, post ID, status). Rows stay
`ready_manual` until a scheduler that supports Trial Reels returns a post ID.

## Raw-footage series (from 2026-12-07)
The user shares a Drive folder every few days with: one example video (the style to copy), raw takes,
and overlay images if any. Workflow per folder:
1. Download everything to `raw/<series>/` (gitignored). Name images by what they show (`img/<item>.png`).
2. Write `raw/<series>/series.json` (title, subtitle, categories → items with phrase + image).
3. `python3 pipeline/make_list_reel.py raw/<series>/series.json TAKE --align-only` checks every item is heard.
4. Render 8 unique edits per take (looks A–H), `--side` = the side away from the speaker.
5. Send the user one finished edit before the series' first post. Then post each take twice a day
   for 4 days (8 edits per take), 10am–8pm ET, 60+ min apart, max 5 posts/day, never the same file twice.
`make_list_reel.py` fits "numbered list" examples. A different example style needs a new template.

Looks I–Q (added 2026-12-08) give up to 17 unique edits per take. They use new fonts (Teko, Barlow Condensed,
Alfa Slab One, Poppins, Rubik), title colours and boxes, coloured numbers, and `rise`/`sweep` image animations.
Render them with `LOOKS="I J K" pipeline/render_series.sh ...`. J, L, N and P are mirrored.
`series.json` needs one title per look (17). When several takes post on the same day, pass `--title-idx` so no
title repeats that day. foods_cutting (Dec 8–12) runs at 9 posts a day: 3 edits per take, 30-minute gaps, approved by the user.
