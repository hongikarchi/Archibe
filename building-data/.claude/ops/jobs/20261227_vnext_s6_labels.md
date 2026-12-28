# vNext S6 labels: picture classes and typed covers for building_images (2026-12-27)

Scope: `tools/vnext_s6_labels.py`, `tools/vnext_s6_labels_validate.py`, `tools/vnext_building_images_apply.py`,
`tests/test_vnext_s6_labels.py`. Input: the live S6-lite artifact, S3 full v1, S4 covers draft (all read only).
No model call and no write to a shared database. **Not loaded to test or live yet.**

| Run | Result |
|---|---|
| Build | 699,038 rows / 39,248 buildings, 53 s |
| Independent checker | PASS, about 30 s |
| Tests | 45 passed (S4, S6-lite, S6 labels) |

| Changed columns | Rows |
|---|---|
| `medium`, `semantic_type`, `spatial_context`, `framing_scale`, `camera_angle`, `drawing_kind`, `project_state`, `project_legibility`, `engine`, `engine_version` | 684,531 classified |
| left unclassified | 14,507: 12,200 out of scope, 2,059 without a semantic type, 248 failed |
| `is_cover_default` | 35,933 buildings; the other 3,315 keep `display_cover_url` only |
| `cover_slot` | exterior 26,228, interior 31,799, drawing 20,393, aerial 4,343, detail 32,272 buildings |
| `projection_version` | all rows, `vnext-s6-labels-v1` |

Unchanged: ids, urls, `sort_order`, number of rows, and `canonical_v2_buildings`.

Why 3,315 buildings have no flagged default: 726 have none in S4, 2,393 have a rendering, model or drawing (tier 4-6),
and 196 have a tier 1-3 pick that its label does not call a photograph. The table allows the flag on photographs only.

## Rehearsal

Throwaway local PostgreSQL 16 with the 39,478 building ids and this loader. No live or test server was used, so times
there will differ (network, smaller machine).

| Step | Rows before | Rows after | Time |
|---|---|---|---|
| S6-lite (today's live state) into an empty table | 0 | 699,038 | 35 s |
| Labels, dry run | 699,038 | rolled back | 50 s |
| Labels, apply | 699,038 | 699,038, 684,531 classified | 61 s |
| Labels again | 699,038 | 699,038, 0 differences | 70 s |
| Going back: S6-lite, apply | 699,038 | 699,038, 0 classified | 54 s |
| Labels again after going back | 699,038 | 699,038, same content md5 | 55 s |

Every run was one transaction with all checks passing. Table with indexes: 291 MB before, 383 MB after. One load
writes every row again, so the table takes roughly the sum of both until the old rows are vacuumed; five loads without
a vacuum in between reached 1.8 GB. Check the free disk first and let a vacuum run between two loads.

## Artifact (not in git)

| File | SHA-256 |
|---|---|
| `building_images.jsonl` (814,715,597 bytes) | `245c58a134a94c56005331b44b7746da8c10a24d2af1ff4e36043380bd33fe3f` |
| `manifest.json` | `b265e5d9049126db3af02d4f005ce0c6c5f861883bf697731d16be214764060d` |

    python tools/vnext_building_images_apply.py --dsn-env <VAR> --manifest <folder>/manifest.json --validation <folder>/validation.json
    # the same with --apply --confirm-db-write writes; the S6-lite manifest and validation with the same command go back

## Loader changes

It loads all 17 columns (before: the five S6-lite filled) and no longer refuses classified rows. The content md5 covers
all columns, so the value for S6-lite differs from the one in the 2026-10-26 entry. The DDL file is pinned by hash;
`pipeline/.gitattributes` now keeps its line endings on Windows.
