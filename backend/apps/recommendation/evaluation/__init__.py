"""Offline taste evaluation (ALGO-ACCURACY-1, #367). Read-only: it measures, it does not tune.

`metrics` is pure numpy; `corpus` (buildings DB) and `loaders` (app DB) are the only
readers; `replay` and `simulate` hold the two modes of `manage.py evaluate_taste`.
"""
