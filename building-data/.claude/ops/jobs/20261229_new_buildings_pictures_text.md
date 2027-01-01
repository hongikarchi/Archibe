# Pictures of the new buildings, and three ways of text analysis (2026-12-29, #541)

Scope: `tools/vnext_new_buildings.py`, `tools/vnext_text_methods.py` and their tests. Input: identity registry, gallery
and curated source databases, frozen S3 engine (all read only). No live or development database was read or written.
Results: `data/new_buildings_v1/` in the main checkout (git-ignored).

## Input

| | |
|---|---|
| Buildings | 46,767: crosswalk `unmatched`, without the open merge candidates |
| Pictures | 627,874; 307 buildings have none |
| Possibly the same building (`possible_same_as`) | 2,512 pairs inside the set, 1,114 with a building the app has already, 412 with one that waits for a merge decision |
| Sample for the first 100 picture sets and the texts | `random.Random("new-buildings-text-v1").sample(sorted ids, 100)` |

## Pictures: done

| Run | Buildings | Pictures | Not fetched | Pictures/s |
|---|---|---|---|---|
| 10 | 10 | 93 | 0 | 3.5 |
| 100 | 100 | 1,236 | 0 | 3.9 |
| all | 46,460 | 627,874 | 12, then 9 after the second try | 4.0 |

Looked at the best pictures of the 100: classes and covers are right, except two covers that show a person or a hand
instead of the building.

- Run 2026-12-29 04:00 to 2026-12-30 23:38, without a restart or a stop by the site.
- The last step, a second try for passing failures, then crashed (`KeyError: 'http_status'`: the row of a file that
  arrived but cannot be read has no such field), and the restarts repeated it. The run was ended by hand; no result was
  lost. The step now fetches only the failed pictures, into `pictures_retry/`, and `finish` puts them in. The 3 pictures
  with HTTP 502 came on the second try.
- The 9 left are `decode_error`: 8 PNG files above the size limit of the image library (179 million pixels) and one
  unreadable file. They stay failed.

| Check | Number |
|---|---|
| Sorted + failed = target | 627,865 + 9 = 627,874 |
| Low confidence | 111,091 (17.7 %) |
| Buildings with a default cover | 45,621 of 46,767; 307 of the others have no picture, 839 no suitable one |
| Covers by tier 1 / 2 / 3 / 4 / 5 / 6 | 23,920 / 4,036 / 9,037 / 7,835 / 201 / 592 |
| Buildings without an outside photograph | 18,793 (40.2 %), the 307 included |

| Result file (`data/new_buildings_v1/results/`) | Bytes | SHA-256 |
|---|---|---|
| `pictures.jsonl` | 380,246,987 | `c3c46c2cb8af7a99f18cf9d8033a52e05b5065b5f4aaf1db69672d9b76cd7c2d` |
| `covers.jsonl` | 23,123,775 | `48e4563efb7b8333de30afdd04c2677c2385d005f1aa30d091d20176ef6d944a` |

Copy of the results: folder `new-buildings-v1/` of the raw data store.

## Texts: done

| | A: one building per call | B: ten per call | C: on this computer |
|---|---|---|---|
| Model | `claude-sonnet-5-6`, low effort | the same | Gemma 4 12B QAT Q4_0 on llama.cpp b13759 |
| Tokens per building | 2,403 | 834 | 844, not from a subscription |
| Wall time for the run | 358 s for 98, 5 at once | 111 s for 100, 3 at once | 118 s for 100, 2 at once, beside the picture run |
| Values outside the vocabulary | 0 of 400 | 0 of 400 | 3 of 400 |
| Right: program / style / color_tone / atmosphere | 98 / 94 / 90 / 95 % | 97 / 94 / 87 / 94 % | 97 / 89 / 89 / 83 % |
| Right: material_visual / visual_description | 90 / 95 % | 89 / 95 % | 88 / 79 % |

- Judge: `gpt-6.1-sol`, low effort, all 100 buildings, with source text and up to four pictures, method names hidden.
- Subscription tokens: 541,325 of 700,000 (A 259,020 with 18,683 of the Codex trial, B 83,400, judge 198,905).
- A and B use Claude instead of Codex: `codex exec` always adds the computer's personal AGENTS.md. That cost 9,341 tokens
  per building (two buildings) and turned one description into Korean.
- 4,137 of the 46,767 buildings have no description: their page only carries the site's slogan. `length_class`
  long / short / none is 80 / 11 / 9 % in the set and 82 / 10 / 8 % in the sample.
- C: `google/gemma-4-12B-it-qat-q4_0-gguf`, Apache-2.0, 7.0 GB, SHA-256 `93567e57…a538b`; llama.cpp is MIT. Both lie in the
  folder `local-llm` of the user's home, without installation or service. Run it with `-c 8192 -np 2 -cram 0
  --load-mode none`: with its defaults it took 14 GB of memory.
