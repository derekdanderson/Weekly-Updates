# Winter Updates — Design

**Date:** 2026-12-03 · **Status:** approved 2026-12-03

## Intent

Run the fall weekly-update and Instep routine through the winter season, with Winter Guard and Winter Drumline each getting their own drafts.

**Not in scope:** posting to group channels automatically, changing the fall files or tasks, changing the winter calendar sync.

## Approaches considered

| Approach | Trade-off |
|---|---|
| **One daily task for both groups (chosen)** | One set of instructions; a badly broken run affects both |
| One task per group | Independently pausable; two near-identical prompts writing to one repo |
| Four tasks, copying fall | Closest to fall; most duplication |

Derek chose the single daily task.

## Groups

| | Winter Guard | Winter Drumline |
|---|---|---|
| Director (name used in posts) | Michelle (Michelle Barnes, `U02SEA07F1N`) | Paul (Paul Weber, `U02SEA09848`) |
| Paste target | `#2027-winter-guard` (`C0BPQSWD3HR`) | `#2027-drumline` (`C0BPQT2CN2X`) |
| Website heading | "2027 Winter Guard" | "2027 Winter Drumline" |
| Draft header | `IRONDALE WINTER GUARD` | `IRONDALE WINTER DRUMLINE` |
| Files | `winter/guard/` | `winter/drumline/` |

## The task

- A new cloud scheduled task, "Winter updates check", on `derekdanderson/Weekly-Updates`, with the GitHub and Slack connectors.
- Runs once a day at 7:00pm Central.
- Each run checks both groups on `weekly-updates.html` and `insteps.html`, taking each link from under that group's heading. Pages are read with `curl`, not WebFetch.
- Sources may be Google Docs or PDFs. Google Docs are read through their Markdown export, which keeps hyperlinks and gave an identical SHA-256 on two downloads on 2026-12-03.
- Change detection: a `.checksums.json` in each `updates/` and `insteps/` folder, keyed by source (Google Doc ID or PDF URL). Google Docs compare the export's SHA-256; PDFs keep fall's ETag-then-SHA-256 check.
- New item: archive as Markdown, then send one draft. Revised item (weekly update or Instep): overwrite the file and send a full draft that starts with a list of what changed.
- Delivery: one Slack DM per item to Derek (`U03FHQD6MBN`, channel `D03FFDGPD6W`) through the Slack connector, naming the channel to paste into. Nothing is posted to any other channel.
- "Coming Soon!" or no link means nothing to do, with no message.
- A failure in one group is reported by DM and does not stop the other.
- After a run, commit and fast-forward into `main`, as in fall. Only drafts that were sent get recorded as seen.
- After April 30, 2027, the task does no checks and DMs Derek to turn it off.

## Files and formatting

```
winter/
  guard/     updates/YYYY-MM-DD.md   insteps/2027-instep-N-slug.md
  drumline/  updates/YYYY-MM-DD.md   insteps/2027-instep-N-slug.md
```

- The weekly update date comes from the website link text (for example "11/22/2026 - Weekly Update").
- `slack_post_formatting_guide.md` gets a short Winter section: the group table above, headers flanked by `:ihsmk_knight:`, the draft subtitle linked to the source document, and the director's first name in place of "Dr. L" and first-person wording.
- Director contact: use a Slack @-mention. No director email addresses go in this public repo.
- All other fall formatting and Instep rules apply unchanged. Instep sign-offs still match the source.
- `README.md` gets a Winter section.

## Rollout

1. Add the folders, guide section and README section.
2. With Derek's OK, push to `main` (the cloud task reads from GitHub).
3. With Derek's OK, create the task and run it once. Expected result: one draft for Guard's 11/22 update, nothing for Drumline.
4. If the cloud environment cannot reach Google Docs, try the Google Drive connector, and tell Derek.

## Change on 2026-12-03, after the first run

Derek asked for messages from Knight Bot, as the calendar sync sends them, and for drafts with no posting instructions. This replaces the Slack connector delivery and the "name the channel to paste into" line above. Revision change lists and notes go in separate messages.

## Separate issue

`.claude/settings.local.json` on public `main` contains a Slack bot token. Revoking it is Derek's action and is not part of this work.
