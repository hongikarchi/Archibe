# Text analysis of the new buildings: the first 5,000 (2027-01-02, #541)

Scope: `tools/vnext_text_methods.py --full` (method B: ten buildings per call, `claude-sonnet-5-6`, low effort, Claude
subscription). User decision 2027-01-02: 5,000 now; the other 37,630 and any load into a database wait for their own yes.
No database was read or written except the curated source databases (read only). How B was chosen:
`20261229_new_buildings_pictures_text.md`.

Results: `data/new_buildings_v1/text_full/` in the main checkout (git-ignored), copy in `new-buildings-v1/text/` of the
raw data store.

## Input

42,630 of the 46,767 buildings have a description (37,350 long, 5,280 short). Order: `order.txt` of the pictures, then the
buildings without pictures; the sample of 100 comes first, so its 92 with a description were asked again.
`entries.jsonl` (not uploaded, `entries --full` writes it again): SHA-256 `b7518dfa…47d8e`.
As in the comparison, the model sees the first 1,500 characters of a description (`d1_enrich_codex.MAX_DESC_LEN`).

## Run

| | 50 | 5,000 (the 50 included) |
|---|---|---|
| Tokens per building | 876 | 852 |
| Tokens | 43,789 | 4,259,532 (cap 4,800,000) |
| Wall time | 14 s, 5 at once | 25 min (10:46 to 11:11), 6 at once, 3 for one step of 500 at low memory |
| Calls | 5 | 505, 5 of them came back incomplete: 11 buildings asked again |

Use of the account's week: 33 % before, 34 % after. The display has whole per cents and other sessions used the account too.

## Checks

| Check | Number |
|---|---|
| Different ids / doubles / empty fields | 5,000 / 0 / 0 |
| Values outside the vocabulary | 0 of 20,000, also in the first answers |
| `visual_description` shorter than the 40 words asked for | 2,398 (median 40, shortest 16) |
| Same value as on 2026-12-29 (92 buildings asked twice) | program 89, style 85, color_tone 77, atmosphere 72 |

20 random answers (`random.Random("new-buildings-text-check-5000")`) read against their source texts, without pictures:

| Field | Wrong |
|---|---|
| program, style, color_tone, visual_description | 0 |
| atmosphere | 1 ("Urban" for a building beside an interstate) |
| material_visual | 6 name a material that the text does not (glass, concrete, stone, wood); some others list parts such as "roof deck" |

`material_visual` is therefore a guess in about a third of the buildings. Check it against the pictures before it is used as a fact.

## Result files

| File | Bytes | SHA-256 |
|---|---|---|
| `texts.jsonl`, one line per building | 2,470,555 | `fef6233dc300a6ed40f48e598b46922e521b3fb797f2e54ba4fe089164a3d6b9` |
| `answers_B.jsonl`, every call; the run resumes from it | 2,560,358 | `021e85dcb0b544a75759f6128574f7f0787d0bfce5adf692cd6cb254be068bed` |
| `tokens.jsonl` | 15,655 | `19630ee3fff90be95661ce2400f14798cecf46187575c53edf8e4dbecb857dd8` |
| `report.json` | 602 | `bd000ab4831d03d4dcac818b4dbd0cf710347836ac5d7a0f22b02f94d7845856` |

The uploaded files were read back; all four SHA-256 are the same.

## The other 37,630 (only after the user's yes)

About 32.1 million tokens and 3.1 hours at this speed; by the one point above about 8 % of a week, at most 15 %.

    python tools/vnext_text_methods.py run --full --method B --new <data>/new_buildings_v1 --workers 6 --cap 40000000 --limit 10000
    python tools/vnext_text_methods.py report --full --new <data>/new_buildings_v1

Raise `--limit` in steps and read the account's use in between; the cap counts the first 5,000 too. Exit code 1 means that
buildings are missing: the same command asks for them again.
