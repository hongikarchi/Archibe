# Result page recommendation: baseline and a new ranking (2026-12-27)

Question: a person likes a few buildings of one taste. How many of the 20 buildings the result page then shows are of
that taste? Measured offline; no user data. The new ranking is in the code but off (`RESULT_TASTE_VECTORS_ENABLED`).

## Yardstick

- Judge: theme collections made by Divisare's editors ("concrete houses", "chapels", ...), not by our models.
  333 collections of 30 to 800 live buildings; collections named after a place are kept apart ("one place").
- A made-up person likes 6 random buildings of one collection ("one taste") or 3 + 3 of two ("two tastes"). A hit is a
  shown building of the same collection(s). Candidates: the 28,667 live buildings that are in any collection.
- Collections were split in two halves by a hash of their name. All choices were made on half A (157), the figures below
  come from half B (176).
- Better = more hits on half B, with the 95 % interval of the difference (resampling whole collections) above zero,
  without clearly fewer architects among the 20 or more lists gathered in one country.

Half B was opened twice. First with the text + photograph vectors as they were: 7.3 hits, but 9 % of the lists had 15 or
more of 20 buildings from one country (today 3 %). The country share was then chosen on half A alone, and half B was
opened again with new draws (seed 2028) for the figures below.

## Result (half B, of 20 shown)

| Case | Today | Text only | Text + photographs, first version | **Text + photographs, less country** | Against today |
|---|---|---|---|---|---|
| One taste, 6 likes | 3.4 | 5.0 | 7.3 | **7.5** | +4.1 [3.7, 4.4] |
| Two tastes, 6 likes | 2.2 | 4.2 | 5.8 | **5.9** | +3.8 [3.6, 4.0] |
| One taste, 12 likes | 3.5 | 5.1 | 7.4 | **7.5** | +4.0 [3.6, 4.4] |
| Two tastes, 12 likes | 2.6 | 5.8 | not measured | **8.0** | +5.4 [5.0, 5.8] |
| One taste: lists without any hit | 22 % | 15 % | 6 % | **6 %** | |
| One taste: 15 or more of 20 from one country | 2.7 % | 7.4 % | 9.3 % | **2.4 %** | |
| Two tastes: 15 or more of 20 from one country | 0.9 % | 5.8 % | 7.9 % | **1.5 %** | |
| One place (52 collections) | 6.4 | 9.2 | not measured | **7.3** | +0.9 [0.4, 1.5] |

By chance: 0.2 (one taste), 0.3 (two tastes), 0.1 (one place). 3,520 made-up people per case with 6 likes, 880 with 12,
1,040 for places, the same for every method. From 11 likes on the app ranks by two KMeans centres instead of one; the
12-like rows go through the same steps.

Why today's ranking misses:
- The stored text vectors are about 3.3 long instead of 1, so the diversity penalty of 0.3 acts about three times too strong.
- The embedding text starts with name, architect, city, country and year and is cut at 128 tokens for every building.
- Photographs play no part.

## What was tried (half A)

| Change | Outcome | Kept |
|---|---|---|
| Take away half of what the buildings of one country have in common, when the vectors are built | 15+ from one country 8.0 % to 1.9 %, hits 7.5 to 7.6; people who like a place still get it | yes |
| Take away a quarter / three quarters / all of it | 3.8 % / 1.2 %; "all" halves the hits of place likers (3.7) | no |
| At most 10 to 14 buildings per country in a list | hides it only: 10 or more from one country stays at 32 % of the lists | no |
| Higher diversity penalty (0.3) | 5.7 %, fewer hits | no |
| Compare the single photographs too, for small features such as stairs | features 5.4 to 5.7, all themes +0.3; needs another table and more work per request | no |
| KMeans centres scaled to length 1 (12 likes) | no difference | no |

Small features did gain from the new ranking itself: 2.1 to 5.4 hits over the 30 "elements" collections of half A.
Single ones stay hard ("spiral stairs" below).

## What a person would notice

- Clearer themes. Average of 21 draws in the running app, today and new: concrete houses 6.0 and 12.5, wooden houses 4.5
  and 11.3, chapels 7.2 and 12.9, libraries 11.6 and 15.6.
- Nearly new lists: on average 2.4 of today's 20 stay.
- Little gain: courtyards 1.6 and 2.6, spiral stairs 0.9 and 1.5.
- Can get worse for a single city: Tokyo 7.1 and 5.5, although places gain on average.
- Slightly less spread of architects: 18.8 different ones instead of 19.7. More countries: 9.9 instead of 8.9.

## Time of the result page

GET of the result endpoint in the running app, 150 made-up sessions, same local PostgreSQL 16.15 + pgvector 0.8.6 with all
39,478 buildings, HNSW index on both columns, order of the two rankings alternated, busy PC:

| | Today: median / 95 % below / slowest | New |
|---|---|---|
| First time a session is opened | 28 / 37 / 43 ms | 32 / 47 / 53 ms |
| Again | 24 / 35 / 39 ms | 25 / 37 / 175 ms (one outlier) |
| Board recommendations (14 boards) | 24 / 30 / 34 ms | 26 / 29 / 30 ms |

The new ranking asks the buildings database one short question more per page. Where that database is on another machine,
one round trip comes on top; that was not measured.

## Limits

- Made-up likes, not real people. The swipe phase and Discovery were not measured and do not change.
- Divisare's collections only. The text vectors contain some Divisare types, which favours the text methods.
- Not everything outside a collection is wrong: editors do not list every fitting building.
- Half B is used up: a later choice needs another judge.
- The text vectors were computed again with the stored recipe, not read from the live database.

## In the code

- `pipeline/tools/reco_taste_vectors.py`: builds one 384-number vector per live building (36,673) from local files, no paid
  calls, and loads it into `building_taste_vectors` (dry run by default). `embedding` is not touched, because the swipe
  phase has thresholds tuned to it.
- A load fills a new table and swaps the names, about 25 s for 131 MB. Tried on the local database: 482 reads during a load,
  the slowest 35 ms. It refuses when a live building has no vector (tried with one).
- `pipeline/tools/reco_eval.py`: this yardstick, a few minutes with a graphics card.
- Backend: with the setting on, `build_predicted_cards` ranks by the new table; without the table, or when the likes have
  no such vector, it ranks as today. **The board recommendations use the same function and change too**; a board may show
  its old list for up to 10 minutes after a switch.
- Do not combine with `dpp_topk_enabled`: that would sort the new list by the text vectors again.

Before switching on: the user sees the figures and the lists, then says yes to the live load by name. New buildings need a
vector first (the averages, country shares and the projection are stored in the built file).
