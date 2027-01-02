# Load files of the new buildings, and the tool that loads them (2027-01-02, #541)

Scope: `tools/vnext_new_buildings_bundle.py` makes the files, `tools/vnext_new_buildings_load.py` loads, checks and undoes.
The files hold all 42,630 texts and were tried on a throwaway database. **Not loaded to test or live.**
Texts: `20270102_new_buildings_text.md`, `20270102_new_buildings_text_rest.md`; pictures and covers: `20261229_new_buildings_pictures_text.md`.

## Commands

In `building-data/`, with its `.venv`. `<DATA>` is the raw data folder, `<DIR>` is `<DATA>/new_buildings_v1/load`.
`ARCHI_DATA_DSN` is the name of an environment variable with the address of the database (login `make_db_loader`).

| Step | Command | Time on the office PC |
|---|---|---|
| Make the files again when `text_full/texts.jsonl` has grown | `python tools/vnext_new_buildings_bundle.py --data <DATA>` | 6 min for all texts, about 1 min when the embeddings are in its cache |
| Dry run: does everything, prints the row counts, rolls back | `python tools/vnext_new_buildings_load.py load --dir <DIR> --dsn-env ARCHI_DATA_DSN` | as the load |
| Load | the same with `--apply --confirm-db-write` | 2 min for 29,914 rows |
| Check (read only) | `python tools/vnext_new_buildings_load.py check --dir <DIR> --dsn-env ARCHI_DATA_DSN` | 9 s |
| Undo (dry run without the last two flags) | `python tools/vnext_new_buildings_load.py undo --dir <DIR> --dsn-env ARCHI_DATA_DSN --run <DIR>/run_<time>.jsonl --apply --confirm-db-write` | 15 s |

- Keep the `run_<time>.jsonl` of each load: the undo needs it. Several loads are undone last first; the tool refuses otherwise.
- Load a longer file with the same command: buildings that are there are skipped.
- The loader takes up to 2.4 GB of memory. Run it on a PC, never on the app server (2 GB).
- A dry run takes the same lock as the load: other writers to the three tables wait, readers do not (slowest read during an
  undo of 30,001 rows: 113 ms).
- After the load: the app's caches hold old lists for up to 24 hours, or until the backend and Redis are restarted.
- The live load is a release: `docs/HANDOFF_ARCHIBE_DB.md` §8.

## What changes in the database

| Table | New rows | Rows that were there |
|---|---|---|
| `canonical_v2_buildings` | the new buildings | none |
| `building_images` | their pictures | none |
| `canonical_v2_architects` | offices that it does not have | an office that gets a new building: only the columns worked out from its buildings (`DERIVED` in the loader) and `updated_at` |
| `canonical_v2_tag_stats`, `_tag_centroids`, `_tag_vocabulary` | | made again in full |

One transaction. Before the commit the loader compares the row counts, counts the rows that it wrote itself, and reads the new
rows back.

`tools/vnext_building_images_apply.py sync` makes the table equal to its file: with the file of 2026-12-29 it would delete the
new pictures.

## Rules

- **Ids.** `bld_100000` + the number of the `vnx_bld_` id; offices `arch_100000` + place in the sorted list of firms. The old
  registry (not on this PC) counts on from about 040000, so the ranges cannot meet. Six digits, because the app's URLs accept
  nothing else. All 46,767 ids are in `ids.jsonl`, loaded or not; a rerun that gives other ids stops.
- **Only publishable rows are loaded**, by the present rules (`map_row`, `validate_rows`). The rest is in `left_out.jsonl` with
  every reason and its reserved id; the same tool loads it when the reason is gone.
- **Country and city** only from the building's own address. Without a sure city, or with only a state ("CA"): NULL. The office's country is not used.
- **Doubles.** Out: possible double of a building in the app; waiting for a decision; same name and office, or same cover, as
  one in the app. Of a pair inside the set the one with more pictures goes in.
- **Four offices** wait for the user's decision, reason `office_waits_for_a_decision` (`WAITING_OFFICES` in the builder): Luxury
  Antonovich Design, NEOHouse (two accounts), Yantram, JS Engineering. Why: "Offices" below. They can be loaded later.
- **Descriptions.** `tools/vnext_source_talk.py` takes out the sentences and clauses that talk about the source ("the source gives
  no further detail") or only say what is not known, before the embedding; `texts.jsonl` stays as it is. Fewer than 5 words left:
  the building stays out as `description_only_about_its_source`. See "Descriptions" below.
- **Office.** The app's office when its buildings come from the same Architizer firm, else a new one. The loader asks the
  live table again by firm.
- **Pictures.** Only those that downloaded, at `images.architizer.com`. `is_cover_default` only for photographs of tier 1 to 3, as in
  the present rows; a rendering can still be the shown cover.
- **Empty.** `image_derived` `{}` with `needs_image_derived_backfill`, the four R4 axes that a model fills NULL (`era` comes from
  the year), width, height and bytes NULL.
- **Embedding.** `embed_strict.make_embedding_text` and the same model, not normalised. Proof: of 500 present rows made again,
  94.2 % are equal (difference under 0.0001). The other 5.8 % have a stored vector of some other text (`bld_037904` is one): a
  flaw of the present data, not touched here.

## Counts

All 42,630 texts: **29,426 publishable of 46,767**; 442,564 pictures; 2,850 new offices, 1,954 present ones get
buildings. Without a city 1,449, without a typology 758; 1,061 of the descriptions in the file lost their talk about the source.

| Reason to stay out (first one that applies) | Buildings |
|---|---|
| address without a country | 8,940 |
| no description | 3,600 |
| office waits for a decision (four offices) | 1,968 |
| possible double of a building in the app | 840 |
| no suitable cover | 773 |
| double of another new building | 579 |
| no picture | 260 |
| possible double, waiting for a decision | 182 |
| material list is noise only | 178 |
| description says nothing about the building | 10 |
| same name and office as a building in the app | 8 |
| generic title | 3 |

A building can have several: 12,317 have no country in the address (12,283 have no address at all), 4,137 no description.

| File | Bytes | SHA-256 |
|---|---|---|
| `buildings.jsonl.gz` | 83,291,507 | `e6a73fbcd5121f95dcd78992fd9a0f029c236309929829a82bbbcd306660992a` |
| `building_images.jsonl.gz` | 16,556,293 | `c3e6aa55731f7cd8d1134a8e13aa2c5728ea870bdebd4527b3b72bcbc7d0237f` |
| `offices.jsonl` | 29,211,385 | `48f16b40efc6edc81970cb207f3e3428d65c7d4a18e934cd358ea1a3aaa9e542` |
| `ids.jsonl` | 7,404,340 | `5423c87ee00677aad0de78bf441e71e0446abd3c90f64fdffafbaa22ecddc804` |
| `left_out.jsonl` | 2,687,520 | `fda8987845c69cf1ceb389f8d79ebeb08d4886d94c8c1142978d09ca2dc1e5fc` |
| `tag_vocabulary_labels.json` | 25,078 | `f42538b230ab1b5350e9ca37885486b50a90e7b423fcf986ee6ee50c2647738c` |
| `manifest.json` | 2,454 | `b86799f4e6a7ea6804746e54d69cc3ed583d20df84cbf3d19f5b9a286bd18873` |

A copy is in the raw store under `new-buildings-v1/load/` (without `embeddings_cache.npz`); all seven files were read back, same
SHA-256. The loader's `read_bundle` and `validate_rows` pass: 29,426 rows, no failure, every building has pictures, every office
is known, file and `left_out.jsonl` add up to 46,767.

60 random covers (`random.Random("user-look-60")`) looked at: 43 show a building, garden or city view from outside, 15 an interior (one
of them a ferry). 2 show neither: `bld_121744` (a backpack on a concrete planter) and `bld_151544` (a sign of an installation among
trees). No portrait, logo or plain text.

## Descriptions

2,737 of the 42,630 descriptions change (the text run counted about 1,870 with a narrower word search). Read: 40 random ones
(`random.Random("source-talk")`), and of the 2,866 pieces that were cut all that hold a word outside the usual "no detail on
massing, materials or setting" (421), as a list of those words, and the doubtful ones in full.

- Wrong among the 40: none.
- 11 cut sentences also said something about the building ("the text describes understated, unostentatious houses"). About 100 more
  cut clauses held only a guess from the name or the type ("so it is characterized as a contemporary residence").
- 17 buildings have fewer than 5 words left ("Private residential house.").
- "The source identifies it as a shopping destination but gives no details" becomes "A shopping destination."
- `vnx_bld_031845`: "ㄷ-shaped plan" becomes "U-shaped plan".

## Offices

Share of buildings without a photograph of the outside (a rendering is not a photograph), all 46,767: 40 %.

| Office | New buildings | In the load file | Without an outside photograph | Texts that speak of interiors | Texts that speak of renderings or 3D |
|---|---|---|---|---|---|
| LUXURY ANTONOVICH DESIGN | 1,371 | 0 | 84 % | 87 % | 1 % |
| NEOHouse CTy Thiết Kế Kiến Trúc Biệt Thự-Nhà Đẹp | 382 | 0 | 75 % | 44 % | 8 % |
| Acuity | 233 | 0 | 62 % | no text | no text |
| Ronald Lu & Partners | 154 | 52 | 31 % | 16 % | 0 % |
| KPF (Kohn Pedersen Fox) | 143 | 99 | 18 % | 10 % | 0 % |
| Gensler | 134 | 102 | 52 % | 42 % | 2 % |
| WTA Architecture and Design Studio | 134 | 27 | 73 % | 19 % | 1 % |
| Aedas | 134 | 110 | 42 % | 7 % | 0 % |
| Projectstroy drawings log cabins / home / projects buildings | 128 | 0 | 67 % | 31 % | 1 % |
| Yantram Architectural Design Studio | 109 | 0 | 98 % | 66 % | 93 % |
| DIN Interiorismo | 103 | 68 | 80 % | 85 % | 1 % |
| Bergmeyer | 99 | 74 | 41 % | 55 % | 0 % |
| HED | 97 | 93 | 34 % | 31 % | 0 % |
| HL Design Group | 97 | 10 | 69 % | 75 % | 0 % |
| Sulkin Askenazi | 96 | 0 | 94 % | no text | no text |

Luxury Antonovich Design really is interiors: 87 % of its texts speak of interiors, bedrooms, kitchens or fit-out, and of 15 random
covers (`random.Random("antonovich")`) 11 show a room and 4 show people; none shows a
building from outside. Many carry a logo. Its Architizer categories say "Residential, Private House" and do not show this.

Left out like it (decided 2027-01-02), 488 buildings that were in the first full file:

- **NEOHouse** (373, accounts `cong-ty-kien-truc-xay-dung-neohouse` and `nehouse`): 231 of the names are blog lists or sample
  designs ("Top 15+ mẫu nhà ...").
- **Yantram** (72) and **JS Engineering** (43, `jmsd`): adverts for 3D renderings and floor plans.

The app already has 67 older buildings of these offices: NEOHouse 36, Yantram 17, Antonovich 8, JS Engineering 6.

## Trial

Throwaway PostgreSQL 16.15 with pgvector 0.8.6 on the office PC, filled from the dump of 2027-01-02 (39,478 buildings, 699,038
pictures). Live is 17.12. The dump has no offices, so 14,216 were made up from the buildings: the names and facts of the real
offices, and how many of them the loader finds by firm, are **not** checked.

Dry run, load, check, second load (0 inserted), undo: all as expected. After the dry run and after the undo the md5 over all rows
of buildings, offices, pictures and tag tables is the same as before; after the load it is the same for the old buildings and
pictures.

**The first full file, still with those 488** (2027-01-02 22:45, same database): load 2 min (buildings 29,914, pictures 448,646, new offices 2,850, present offices
changed 1,958), check PASS, undo 15 s; md5 as above, again the same. This time without the dry run and the second load. After the load:
69,392 buildings, 66,587 publishable, 6,552 offices that can be recommended (before 4,356), 37,638 rows in each tag table
(before 15,655), database 1,487 MB, HNSW index 135 MB. The tag tables warn that `scale` and `facade_pattern` cover 55 % and 50 %
of the publishable buildings: these come from the picture description, which the new ones do not have.

### Size and speed, measured earlier with 30,001 copies of the first 3,494

The rows are the 3,494 repeated under new ids with disturbed vectors. So the lists of different materials and tags do not grow
as they do with the full file, whose tag tables are larger (above).

| | Before | After |
|---|---|---|
| Database on disk | 928 MB | 1,443 MB |
| `canonical_v2_buildings` with indexes | 438 MB | 645 MB |
| its HNSW index | 76 MB | 135 MB |
| `building_images` with indexes | 383 MB | 624 MB |
| Nearest 10 (median) | 3.4 ms | 2.7 ms |
| Nearest 450, the pool of a session (median) | 46 ms | 55 ms |
| Pages read for the nearest 450 | 11,265 | 11,528 |
| Ten word tags over all buildings | 610 ms | 1,168 ms |
| Material counts over all buildings | 64 ms | 133 ms |
| Id lists and 400 tag arrays in one backend worker | 23 MB | 41 MB |

- **Disk:** 0.5 GB more, and as much write-ahead log for a while (0.9 GB in the trial). 20 GB is enough.
- **Database memory (2 GB):** HNSW index and table heap, which a search needs, grow from 151 to 263 MB. That fits in its cache.
- **Backend memory (2 GB):** at most 18 MB more per worker, 54 MB for the three.
- Searches stay as fast; whatever reads every building takes twice as long. The app does that in the background or once a day.
- Time of the live load: not measured. The server has 2 small cores and the rows go over the network; expect 10 to 20 minutes.

### Where the new buildings show up in the app

- **Home feed: almost never.** `discovery_feed.py` and `discovery_pool.py` take `TABLESAMPLE SYSTEM (2) ... LIMIT 120` (or 400). The
  sample comes in the order of the table and the limit cuts off its end, where new rows are. In the trial 0.3 % and 0.7 % of the
  drawn buildings were new, at a share of 45 %. The present rows at the end have the same problem. It needs a change in `backend/`.
- **Start by tags:** on equal score, buildings from more sources and a better tier come first; the new ones have one source and
  tier T3, so they come last.
- **Nearest neighbours, the random part of a session, offices:** they take part like any other.

## `material_visual`

85 % of the material words of the first 3,494 are also in the building's own source text; 66 % of the buildings have all of theirs there,
13 % none. "Glass" is the most common one that is not (789 buildings). The values are loaded as they are (decided 2027-01-02). The app reads them live
from the buildings (start tags, counts of the cards) and does not read the three tag tables, so leaving them out of those tables
would change nothing.
The picture classes say nothing about materials, so they cannot check it.
