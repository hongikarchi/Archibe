"""persona_arch.py -- which parts a board's persona arch is put together from.

Rules approved 2026-12-31 (issue #641). `decide_persona_arch` is a port of
`decide` in the mockup's arch-parts.js; the client draws the parts. No model
call: the same liked buildings and scores always give the same arch.

The arch is
    {'body', 'color', 'head', 'side', 'v': 1}
with None for "nothing there". `color` is set only when body == 'color'.
"""
import math
import re

from django.db import connections

from ..report_signature import liked_ids_of
from .persona_place import choose_place

LIMITS = {
    'share': 0.4,          # share of liked buildings for a clear material
    'rare': 0.25,          # the same for brick and earth
    'times': 1.2,          # times the share in all buildings
    'lean': 0.15,          # axis score that counts as leaning
    'garden_little': 0.2,
    'garden_lot': 0.35,
    'extra': 0.3,          # axis score that puts something on the head
}
_TOLERANCE = 1e-9

_NATURAL = ('wood', 'stone', 'brick', 'earth')
_MANMADE = ('concrete', 'glass', 'metal', 'plaster')
_MATERIALS = _NATURAL + _MANMADE  # also the order that settles ties

# Share of all publishable buildings (36,864 development rows, 2026-12-31,
# matched with the patterns below). Recompute after a large change of the corpus.
_USUAL_MATERIAL = {
    'metal': 0.2885, 'concrete': 0.2965, 'glass': 0.4274, 'brick': 0.1011,
    'earth': 0.0401, 'wood': 0.3752, 'stone': 0.2518, 'plaster': 0.1242,
}
# A material tag belongs to the first group that matches it.
_TAG_PATTERNS = tuple(
    (group, re.compile(rf'\b(?:{pattern})\b'))
    for group, pattern in (
        ('metal', r'steel\w*|metal\w*|alumin(?:i)?um|iron(?:work)?|zinc|copper|brass|titanium|corten'),
        ('concrete', r'concrete|\w*cement'),
        ('glass', r'glass|glazing|curtain walls?'),
        ('brick', r'\w*brick\w*'),
        ('earth', r'earth\w*|rammed|adobe|clay|terracotta|mud'),
        ('wood', r'\w*wood(?!land)\w*|\w*timber\w*|bamboo|oak|cedar|larch|pine|walnut|birch|cork|logs?'),
        ('stone', r'\w*stone\w*|masonry|granite|marble|limestone|travertine|slate|rocks?|rocky|bedrock|basalt'),
        ('plaster', r'plaster\w*|stucco|render(?:ed|ing)?'),
        ('garden', r'vegetation|plant(?:s|ed|ers?|ings?)?|greenery|green roofs?|green walls?|trees?'
                   r'|landscap(?:e|es|ed|ing)|gardens?|grass(?:es|land)?|moss|ivy'),
    )
)

_SCORE_AXES = ('materiality', 'scale', 'energy', 'tradition')


def tag_group(tag):
    """Material name or 'garden' for one material_visual tag, else None."""
    if not isinstance(tag, str):
        return None
    text = tag.lower()
    return next((group for group, pattern in _TAG_PATTERNS if pattern.search(text)), None)


def _at_least(value, limit):
    return value >= limit - _TOLERANCE


def _arch(body, color=None, head=None, side=None):
    return {'body': body, 'color': color, 'head': head, 'side': side, 'v': 1}


def decide_persona_arch(facts):
    """The arch for `facts`:
    {n, materials: {name: buildings}, garden, materiality, scale, energy,
    tradition (score -1..1 or None), prop: thing beside the arch or None}.
    """
    n = facts['n']
    if n < 3:
        return _arch('basic')

    def score(axis):
        value = facts.get(axis)
        return 0 if value is None else value

    materiality = score('materiality')
    energy = score('energy')
    tradition = score('tradition')
    scale = score('scale')

    if _at_least(-materiality, LIMITS['lean']):
        allowed = _NATURAL
    elif _at_least(materiality, LIMITS['lean']):
        allowed = _MANMADE
    else:
        allowed = _MATERIALS

    # The clear material: the highest multiple of the usual share.
    body, best = None, 0.0
    counts = facts.get('materials') or {}
    for name in _MATERIALS:
        count = counts.get(name, 0)
        share = count / n
        times = share / _USUAL_MATERIAL[name]
        limit = LIMITS['rare'] if name in ('brick', 'earth') else LIMITS['share']
        if (name in allowed and count >= 2 and _at_least(share, limit)
                and _at_least(times, LIMITS['times']) and times > best):
            body, best = name, times
    if body is None and facts.get('materiality') is None:
        return _arch('basic')

    # Head: the garden, else the strongest of the first three, else of the last three.
    def strongest(candidates):
        passing = [c for c in candidates if _at_least(c[1], LIMITS['extra'])]
        return max(passing, key=lambda c: c[1])[0] if passing else None  # first of equals

    garden = (facts.get('garden') or 0) / n
    if _at_least(garden, LIMITS['garden_lot']):
        head = 'vine'
    elif _at_least(garden, LIMITS['garden_little']):
        head = 'little'
    else:
        head = (
            strongest((('roof', -tradition), ('antenna', tradition), ('chimney', -scale)))
            or strongest((('castle', scale), ('pinwheel', energy), ('bird', -energy)))
        )

    side = facts.get('prop')

    if body is not None:
        return _arch(body, head=head, side=side)
    bold = _at_least(tradition, LIMITS['lean'])
    if bold or _at_least(materiality, LIMITS['lean']):
        if energy >= 0:
            color = 'coral' if bold else 'sunny'
        else:
            color = 'violet' if bold else 'mint'
        return _arch('color', color=color, head=head, side=side)
    return _arch('plaster', head=head, side=side)


def _axis_score(axis_scores, axis):
    """The stored score of one axis. Legacy flat formats have none."""
    entry = axis_scores.get(axis) if isinstance(axis_scores, dict) else None
    value = entry.get('score') if isinstance(entry, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def fetch_arch_rows(building_ids):
    """{canonical_bld_id: (material_visual, typology_primary)} of the publishable ones, one query."""
    if not building_ids:
        return {}
    with connections['buildings'].cursor() as cur:
        cur.execute(
            """
            SELECT canonical_bld_id, material_visual, typology_primary
            FROM canonical_v2_buildings
            WHERE canonical_bld_id = ANY(%s)
              AND is_publishable = true
            """,
            [list(building_ids)],
        )
        return {bld_id: (materials, typology) for bld_id, materials, typology in cur.fetchall()}


def arch_from_rows(liked_ids, axis_scores, rows):
    """The arch of one board, from rows already fetched by `fetch_arch_rows`."""
    found = [rows[b] for b in dict.fromkeys(liked_ids_of(liked_ids)) if b in rows]
    materials, garden = {}, 0
    for tags, _ in found:
        groups = {tag_group(tag) for tag in (tags or [])} - {None}
        if 'garden' in groups:
            garden += 1
            groups.discard('garden')
        for group in groups:
            materials[group] = materials.get(group, 0) + 1
    place = choose_place([typology for _, typology in found])
    prop = place[4] if place else None  # the place the persona name uses
    facts = {'n': len(found), 'materials': materials, 'garden': garden, 'prop': prop}
    facts.update({axis: _axis_score(axis_scores, axis) for axis in _SCORE_AXES})
    return decide_persona_arch(facts)


def persona_arch_for(liked_ids, axis_scores):
    """The arch of one board (liked_ids entries: dicts or plain id strings)."""
    return arch_from_rows(liked_ids, axis_scores, fetch_arch_rows(liked_ids_of(liked_ids)))
