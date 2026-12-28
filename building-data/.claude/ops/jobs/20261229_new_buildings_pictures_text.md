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

## Pictures: running

| Run | Buildings | Pictures | Not fetched | Pictures/s |
|---|---|---|---|---|
| 10 | 10 | 93 | 0 | 3.5 |
| 100 | 100 | 1,236 | 0 | 3.9 |
| all | 46,460 | 627,874 | running | 3.93 |

Looked at the best pictures of the 100: classes and covers are right, except two covers that show a person or a hand
instead of the building.

- Started 2026-12-29 04:00, process 16900 (it restarts its worker after a crash, not after a clean stop). 626,638
  pictures at 3.93 a second are about 44 hours: end around 2026-12-31 00:30.
- Log `data/new_buildings_v1/pictures.log`, progress `data/new_buildings_v1/pictures/progress.json` (every 10 minutes).
- Resume, also after a restart of the computer (the same command; finished buildings are skipped):
  `<python> -X utf8 data/new_buildings_v1/code/tools/vnext_new_buildings.py pictures --data data --out data/new_buildings_v1 --detach`
  from `building-data/` of the main checkout.
- `<python>` is the one of the `vnext-vision` environment (Python 3.12, torch, transformers, scikit-learn) in the `venvs`
  folder of the user's home, with the picture model in the Hugging Face cache.
- Checked on the running process: interpreter, packages and code (`data/new_buildings_v1/code`, a copy) lie in no
  worktree. **Still, do not archive the worktree of `feature/claude-new-buildings-pictures` before the run is over.**
- It stops by itself on 5 blocked requests (401/403/429) or 50 failed ones among the last 200, on a 12-hour outage, and
  below 60 GB of free disk. A `STOP` file in `pictures/` stops it cleanly.
- Next: `vnext_new_buildings.py finish --out data/new_buildings_v1`, check numbers and SHA-256 into #541, copy to the store.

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
