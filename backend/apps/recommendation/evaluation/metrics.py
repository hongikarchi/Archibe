"""Pure-numpy metrics. No DB, no settings."""
import numpy as np

_N_BOOT = 2000


def _rank(score_target, scores_negatives):
    """Negatives scoring above the target, ties counted as half."""
    neg = np.asarray(scores_negatives, dtype=float)
    return float((neg > score_target).sum() + 0.5 * (neg == score_target).sum())


def percentile_rank(score_target, scores_negatives):
    """Position of the target among the negatives: 0 = best, 0.5 = random, 1 = worst."""
    if len(scores_negatives) == 0:
        return None
    return _rank(score_target, scores_negatives) / len(scores_negatives)


def hit_at(score_target, scores_negatives, k):
    """1.0 when the target lands in the top k of {target} + negatives, else 0.0."""
    return 1.0 if _rank(score_target, scores_negatives) < k else 0.0


def auc(pos_scores, neg_scores):
    """Mann-Whitney AUC: P(positive scores above negative), ties = 0.5. None if a side is empty."""
    pos = np.asarray(pos_scores, dtype=float)
    neg = np.sort(np.asarray(neg_scores, dtype=float))
    if not len(pos) or not len(neg):
        return None
    below = np.searchsorted(neg, pos, side='left')
    upto = np.searchsorted(neg, pos, side='right')
    return float((below + 0.5 * (upto - below)).sum() / (len(pos) * len(neg)))


def summarize(values, seed=0, n_boot=_N_BOOT):
    """n / mean / median / p25 / p75 / seeded bootstrap 95% CI of the mean. None values are dropped."""
    arr = np.asarray([v for v in values if v is not None], dtype=float)
    if not len(arr):
        return {'n': 0, 'mean': None, 'median': None, 'p25': None, 'p75': None, 'ci95': None}
    rng = np.random.default_rng(seed)
    means = arr[rng.integers(0, len(arr), size=(n_boot, len(arr)))].mean(axis=1)
    return {
        'n': int(len(arr)),
        'mean': _r(arr.mean()),
        'median': _r(np.median(arr)),
        'p25': _r(np.percentile(arr, 25)),
        'p75': _r(np.percentile(arr, 75)),
        'ci95': [_r(np.percentile(means, 2.5)), _r(np.percentile(means, 97.5))],
    }


def _r(value):
    return round(float(value), 4)


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return _r(sum(values) / len(values)) if values else None
