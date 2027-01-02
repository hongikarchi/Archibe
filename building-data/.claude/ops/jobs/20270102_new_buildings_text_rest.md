# Text analysis of the new buildings: the other 37,630 (2027-01-02, #541)

Continues `20270102_new_buildings_text.md` with the same tool, method, model and input (`entries.jsonl`, SHA-256
`b7518dfa…47d8e`). User decision 2027-01-02, 19:10: analyse the rest. All 42,630 new buildings with a description now have
their texts; the 4,137 without one have none. No database was read or written.

Results: `data/new_buildings_v1/text_full/` in the main checkout (git-ignored), copy in `new-buildings-v1/text/` of the
raw data store, in place of the files of the first 5,000. `texts.jsonl` has the same format.

## Run

| | This run | With the first 5,000 |
|---|---|---|
| Buildings | 37,630 | 42,630 |
| Tokens (ledger) | 31,947,917 | 36,207,449 (cap 40,000,000) |
| Tokens per building | 849 | 849 |
| Calls | 3,799, of which 44 came back incomplete: 45 buildings asked again | 4,304 |
| Wall time | 19:15 to 22:23 | |

- Steps of 400 buildings; before each one the account's use, free memory and CPU were read. 6 workers in 77 steps, 3 in 19.
  A step of 400 took about 88 s with 6 workers.
- Memory: nine steps were ended and repeated because less than 4 GB stayed free for about 10 s (other programs needed it).
  Their calls in flight, at most 27, are not in the ledger: about 0.2 million tokens at most.
- Use of the account's week: 55 % before, 73 % after. Other sessions used the same account.

## Checks (all 42,630)

| Check | Number |
|---|---|
| Different ids / doubles / missing / empty fields | 42,630 / 0 / 0 / 0 |
| Values outside the vocabulary | 0 of 170,520; 7 in first answers, asked again |
| `visual_description` shorter than the 40 words asked for | 20,895 (median 40, shortest 14, longest 59) |
| `visual_description` that talks about its source ("the source gives no further detail") | about 1,870 (4.4 %), found by a word search; 190 of them in the first 5,000 |
| A Korean letter inside an English description | 1 (`vnx_bld_031845`, a plan shape copied from the source) |

20 random answers of this run (`random.Random("new-buildings-text-check-rest")`) read against the part of their source
text that the model saw, without pictures:

| Field | Wrong |
|---|---|
| program, style, atmosphere | 0 |
| color_tone | 0 against the text; several texts name no colour, so the value is a guess there |
| material_visual | 7 name a material that the text does not (glass, concrete, corrugated steel, paving); others list parts such as "atrium void" |
| visual_description | 0 with a made-up fact; 1 talks about its source |

As in the first 5,000, `material_visual` is a guess in about a third of the buildings.

## Open

The descriptions that talk about their source read badly in the app. They come from buildings whose text says little about
the look. Whether to shorten them, ask again or leave them is not decided.

## Result files

| File | Bytes | SHA-256 |
|---|---|---|
| `texts.jsonl`, one line per building | 21,046,388 | `c7dc1e25cd606c20a8f3af182b0619fbabc6f2d7bd8e9243c1599909dbe3ec7d` |
| `answers_B.jsonl`, every call | 21,814,406 | `18c537da405df9be3b54e44809c4eb65eb4be6781e6f0c846a50382e1d5051c9` |
| `tokens.jsonl` | 133,428 | `7c2810ce6098dc0ca30df73ad677a5ba8715d58ef6b301a71c64ae86ae4821dd` |
| `report.json` | 606 | `9b964ca5e26ac41ba0808d812d933ef3b52f4aa487c9c2f0634b72069d760581` |

The uploaded files were read back; all four SHA-256 are the same.
