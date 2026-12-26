# Result page recommendation: baseline and two improvements (2026-12-27)

Question: a person likes a few buildings of one taste. How many of the 20 buildings the result page then shows are of
that taste? Measured offline; no user data. The new ranking is in the code but off (`result_taste_vectors_enabled`).

## Yardstick

- Judge: theme collections made by Divisare's editors ("concrete houses", "chapels", ...), not by our models.
  333 collections of 30 to 800 live buildings; collections named after a place are left out.
- A made-up person likes 6 random buildings of one collection ("one taste") or 3 + 3 of two ("two tastes"). A hit is a
  shown building of the same collection(s). Candidates: the 28,667 live buildings that are in any collection.
- Collections were split in two halves by a hash of their name. All choices were made on half A (157). Half B (176) was
  opened once, after the two candidates were frozen; 3,520 made-up people per case, the same for every method.
- Better = more hits on half B, with the 95 % interval of the difference (resampling whole collections) above zero,
  without clearly fewer architects among the 20.

## Result (half B, of 20 shown)

| Method | One taste: hits | Against today | No hit at all | Two tastes: hits | Against today | No hit at all |
|---|---|---|---|---|---|---|
| Today | 3.4 | | 23 % | 2.2 | | 23 % |
| Text only: average vector subtracted, length 1, penalty 0.1 | 5.0 | +1.6 [1.3, 1.8] | 15 % | 4.2 | +2.0 [1.8, 2.3] | 13 % |
| **Text + photographs**, penalty 0.1 | **7.3** | **+3.9 [3.6, 4.2]** | **6 %** | **5.8** | **+3.6 [3.4, 3.8]** | **5 %** |

By chance: 0.2 and 0.3. Text + photographs was better than today in 174 of 176 collections (one taste).

Why today's ranking misses:
- The stored text vectors are about 3.3 long instead of 1, so the diversity penalty of 0.3 acts about three times too strong.
- The embedding text starts with name, architect, city, country and year and is cut at 128 tokens for every building.
- Photographs play no part.

## What a person would notice

- Clearer themes. Middle draw of "concrete houses": 5 of 20 today, 13 of 20 new; "chapels": 5 and 12.
- Nearly new lists: only 2.6 of today's 20 stay.
- Slightly less spread: 18.5 different architects instead of 19.7, 7.8 countries instead of 8.9. In 9 % of the lists
  (2.6 % today) at least 15 of the 20 are in one country.
- Small details stay hard: "spiral stairs" 0.9 today, 1.4 new.

## Limits

- Made-up likes, not real people. Only the 20 of the result page; the swipe phase and Discovery were not measured.
- Divisare's collections only. The text vectors contain some Divisare types, which favours the text methods.
- Not everything outside a collection is wrong: editors do not list every fitting building.
- Half B is used up: a later choice needs new draws or another judge.
- The text vectors were computed again with the stored recipe, not read from the live database.

## In the code

- `pipeline/tools/reco_taste_vectors.py`: builds one 384-number vector per live building (36,673) from local files,
  about 90 s, no paid calls; loads it into `building_taste_vectors` (dry run by default). `embedding` is not touched,
  because the swipe phase has thresholds tuned to it.
- `pipeline/tools/reco_eval.py`: this yardstick, about 15 s.
- Backend: with the setting on, `build_predicted_cards` ranks by the new table; without the table, or when the likes have
  no such vector, it ranks as today.
- Tried on a throwaway local PostgreSQL 16 with all live buildings: the app gave the same lists as the yardstick in
  150 of 150 sessions, setting off and on (exact search). With the HNSW index: 99.6 % the same buildings, 23 ms per result
  instead of 169 ms. Loading: 43 s, 190 MB.

Before switching on: load the table into the test database, let people look at the lists, then decide. New buildings need a
vector first (the averages and the projection are stored in the built file).
