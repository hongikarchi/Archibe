# ALGO-ACCURACY-1 (#367) — offline taste-evaluation harness

## 요약 (Korean)
- 운영자·개발자용 채점 명령 `evaluate_taste` 하나. 사용자 화면 없음. DB는 읽기만 (세션 생성·저장 없음).
- ① replay: taste_v2 실제 세션의 처음 k번 스와이프로, 그 뒤 실제 좋아요가 몇 등인지 + 좋아요/싫어요 구분(AUC). 무작위 기준과 비교.
- ② simulate: 정답 취향을 숨긴 가상 사용자가 실제 카드 선택기·수렴 규칙으로 최대 30번 스와이프. 몇 번째에 취향을 잡는지, "찾았다" 판정이 정직한지.
- 시작 태그: 태그 있음/없음 둘 다 돌려 비교 (사용자 결정 2027-01-01).
- 한계: 정답 취향도 설명 글 임베딩 공간이라 사진 대 설명 글 문제(#367 CRITICAL)는 못 잡음 — 보고서에 명시.
- 데이터 현황 (2026-12-31 dev DB): taste_v2 세션 중 좋아요 5개 이상 34개, 그중 31개가 한 계정. 북마크 지표는 기능 삭제로 사용 불가.

Branch: `feature/algo-eval-harness`. Owner: the algorithm collaborator (the user) asked for this directly; it measures, it does not tune.

## Backend spec

New package `backend/apps/recommendation/evaluation/` (pure computation, no DB) + thin DB loaders + command
`backend/apps/recommendation/management/commands/evaluate_taste.py`.

Read-only everywhere: no ORM writes, no `AnalysisSession`/`SwipeEvent` creation, no cache writes that outlive the process.
Building queries go through `connections['buildings']` raw SQL with `is_publishable = true`.

### Shared
- `evaluation/corpus.py`: `sample_negatives(n, seed, exclude_ids)` — `n` random publishable ids (seeded:
  `ORDER BY md5(canonical_bld_id || %s)` or `TABLESAMPLE` + Python shuffle; must be deterministic for a seed);
  embeddings via `engine.get_pool_embeddings(ids)`.
- `evaluation/metrics.py` (pure numpy): `percentile_rank(score_target, scores_negatives)` (0 = best, 0.5 = random),
  `hit_at(k)`, `auc(pos_scores, neg_scores)` (Mann–Whitney, ties = 0.5), `summarize(values)` → n / mean / median /
  p25 / p75 / bootstrap 95% CI (seeded).
- Ranker = what the result page uses: cosine to the global centroid from
  `engine.compute_taste_centroids(like_vectors, round_num, multimodal_floor)`; also report the max-over-centroids
  variant (`session_selector._relevance` semantics). `like_vectors` entries are `{'embedding': list, 'round': int}`.

### Mode 1 — replay (`evaluation/replay.py`)
- Sessions: `session_pool.is_v2(session)` and ≥ `--min-likes` (default 5) likes. Swipes ordered by
  `(created_at, id)`. Optional `--since`, `--exclude-user <id>` (repeatable), `--max-per-user N` (default none;
  report the per-user session count so single-account dominance is visible).
- For each prefix k in `--prefixes` (default 3,5,8,10,15) where the session has ≥1 like after k:
  build like_vectors from likes in the first k swipes (round = swipe index), skip if 0 likes in prefix.
  Targets = likes after k. Negatives = `--negatives` (default 3000) sampled publishable ids excluding everything the
  session was shown. Metrics per target: percentile rank, hit@10, hit@50. Per session: AUC(later likes vs later
  dislikes) when both exist.
- Baseline: same metrics with a random ranker (seeded) → expected ~0.5 percentile.

### Mode 2 — simulate (`evaluation/simulate.py`)
- Persona = hidden taste: `single` (1 anchor building), `dual` (2 anchors far apart, like if near either),
  `noisy` (single + 10% flipped answers). Anchors drawn from the seeded publishable sample.
- Like rule: `cos(card, nearest anchor) >= τ`, τ calibrated per persona on the pool so the expected like rate is
  `--like-rate` (default 0.66, the observed rate: 786 / 1182 swipes); `noisy` flips after the rule.
- Start tags, both variants per persona (`--tags both|with|without`, default both). Fix cycle 1: the harness draws
  untagged start ids and pools from its own `ORDER BY canonical_bld_id` seeded query instead of
  `get_diverse_random` / `build_pool` (unordered SQL broke determinism); the copies follow their semantics:
  - with: 1–3 want tags from `taste_start.vocab.AXIS_VOCAB` that the anchor matches (`matching.score_ids`), built
    with `recognizer.make_tag`; start ids = `matching.top_matches(tags, limit=3)`; pool =
    `session_pool.build_pool(tags, start_ids, exclude_ids=[])`.
  - without: tags = []; start ids = 3 ids from `engine.get_diverse_random`; pool via `build_pool([], start_ids, [])`.
- Loop up to `--max-swipes` (default 30): `session_selector.build_ctx(...)` + `session_selector.select_next(...)`
  with the persona's running like_vectors / dislike embeddings / recent actions; phase rules mirrored from
  `services/swipe_service.py` `_track_convergence`, `_enter_analyzing_if_ready`, `_converge_if_ready` using the pure
  helpers (`swipe_rules.should_enter_analyzing`, `swipe_rules.convergence_floor_met`, `engine.compute_convergence`,
  `engine.check_convergence`, RC `convergence_threshold` / `convergence_window` / `convergence_min_recent_likes`).
  Keep the mirror in one function with a comment naming the swipe_service functions it follows; do not refactor
  swipe_service. Pool refresh (`refresh_if_low`) is out of scope: stop when the pool runs out and record it.
- Per swipe i: precision@10 of the result ranking against the persona's like rule, over ONE candidate set per persona
  shared by both tag variants (seeded corpus sample ∪ with-pool ∪ without-pool, minus exposed; `base_like_rate` on
  the same set); capture cosine `cos(global centroid, nearest anchor)`. Rankers: `centroid` and `mmr` (the result
  page: `engine.get_top_k_mmr` semantics, max-over-centroids relevance + MMR penalty).
- Per persona: `swipes_to_capture` = first i where precision@10 ≥ `--capture-precision` (default 0.7) holds for
  `--capture-window` (default 3) consecutive swipes (None if never) — a one-swipe spike is not capture (fix cycle 1);
  `converged_at` = swipe where phase became converged; `honest` = precision@10 at `converged_at` ≥ threshold.
- Report per persona type × tag variant: distribution of swipes_to_capture, share captured by 10 and by 15 swipes,
  converged_at distribution, honest share, pool-exhausted count. Default `--personas 50`, `--seed 0`.

### Command
`python manage.py evaluate_taste --mode replay|simulate [options] [--json]`. Text output: short tables plus a caveat
block (single-account dominance for replay; caption-embedding ground truth for simulate). `--json` dumps everything.
Runs in minutes on the local Neon branch; print progress to stderr.

### Tests (`backend/apps/recommendation/tests/test_evaluate_taste.py`, SQLite, no network)
- metrics: percentile_rank / auc / hit_at on hand-made arrays (perfect, random, ties).
- replay on synthetic sessions with patched loaders: a session whose later likes equal earlier likes ranks near 0.
- simulate with synthetic embeddings + patched DB helpers: a single persona whose anchor sits inside the pool is
  captured; deterministic for a fixed seed; no DB writes (assert model counts unchanged).
- command smoke with everything patched, `--json` parses.

## Acceptance
- `tools/back-validate.sh recommendation` passes (flake8, migration check — no new migration, pytest).
- No writes to any DB; no new dependency; every building query has `is_publishable = true`.
- Same seed → identical JSON.
- Running both modes on the local dev DB completes and prints numbers (session will run this after commit).

## PR Plan
One PR into develop, `Closes #367`. Follow-ups to file: an online metric to replace the dead bookmark rate; a
photo-embedding channel experiment (#367 CRITICAL) once numbers exist.
