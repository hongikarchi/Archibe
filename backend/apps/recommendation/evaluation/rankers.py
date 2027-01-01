"""Pure-numpy rankers. No DB."""
import numpy as np


def mmr_order(matrix, centroids, global_centroid, k, penalty):
    """Row indices of `matrix` in the order the result page would list them.

    In-memory copy of `engine.get_top_k_mmr` (what `session_service.build_predicted_cards`
    serves), which can only run as a buildings-DB query: the 3*k rows nearest the global
    centroid, re-ordered greedily by max-over-centroids relevance minus `penalty` x the
    highest similarity to a card already picked. The first `k` positions are the page.
    Rows outside those 3*k never reach the page; they follow in cosine order so that
    every row still has a rank. A test compares this with the engine function.
    """
    center = np.asarray(global_centroid, dtype=float)
    norm = np.linalg.norm(center)
    if norm > 0:
        center = center / norm
    by_cosine = np.argsort(-(matrix @ center), kind='stable')
    head, tail = by_cosine[:k * 3], by_cosine[k * 3:]
    if not len(head):
        return by_cosine
    vecs = matrix[head]

    # Identical rows are collapsed before any matrix product, as the engine does, so ties stay exact.
    unique_of, first, inverse = {}, [], np.empty(len(head), dtype=np.intp)
    for i in range(len(head)):
        u = unique_of.setdefault(vecs[i].tobytes(), len(unique_of))
        if u == len(first):
            first.append(i)
        inverse[i] = u
    unique = vecs[first]

    relevance = (unique @ np.stack(centroids).T).max(axis=1)[inverse]
    best = int(np.argmax(relevance)) if relevance.max() > -1 else 0
    picked = [best]
    available = np.ones(len(head), dtype=bool)
    available[best] = False
    redundancy = np.maximum(0.0, (unique @ unique[inverse[best]])[inverse])
    while available.any():
        best = int(np.argmax(np.where(available, relevance - penalty * redundancy, -np.inf)))
        picked.append(best)
        available[best] = False
        redundancy = np.maximum(redundancy, (unique @ unique[inverse[best]])[inverse])
    return np.concatenate([head[picked], tail])
