"""persona_name.py -- the persona report's name, built from tags (#642).

[mood or garden] + [material] + [place], e.g. "고요한 나무집". No model call:
the same liked buildings and arch always give the same name. The material and
the garden come from the persona arch, and the place from persona_place.py (as
does the thing beside the arch), so the name matches the drawing.

It is stored as the report's `persona_type`, which a board also takes as its
default name.
"""
import logging
from collections import Counter

from django.db import connections

from ..report_signature import liked_ids_of
from .persona_arch import LIMITS, tag_group
from .persona_place import choose_place, pick

logger = logging.getLogger('apps.recommendation')

_TOLERANCE = 1e-9

# Share of all publishable buildings (36,864 development rows, 2027-01-02).
# Recompute after a large change of the corpus. The order settles ties.
# (atmosphere, ko, en, usual share)
_MOODS = (
    ('Serene', '고요한', 'Quiet', 0.1995),
    ('Contemplative', '차분한', 'Calm', 0.1284),
    ('Intimate', '아늑한', 'Cozy', 0.127),
    ('Warm', '따뜻한', 'Warm', 0.0658),
    ('Urban', '도심 속', 'City', 0.1676),
    ('Dynamic', '역동적인', 'Dynamic', 0.0901),
    ('Playful', '톡톡 튀는', 'Playful', 0.0534),
    ('Rustic', '소박한', 'Rustic', 0.0484),
    ('Industrial', '공장 같은', 'Factory-Like', 0.0381),
    ('Monumental', '웅장한', 'Grand', 0.0366),
    ('Raw', '거친', 'Raw', 0.0262),
    ('Futuristic', '미래에서 온', 'Futuristic', 0.019),
)
_NO_PLACE = ('건물', 'Building')

# arch body -> (ko, en). 'color', 'basic' and None name no material.
_MATERIALS = {
    'metal': ('금속', 'Metal'),
    'concrete': ('콘크리트', 'Concrete'),
    'glass': ('유리', 'Glass'),
    'brick': ('벽돌', 'Brick'),
    'earth': ('흙', 'Earthen'),
    'wood': ('나무', 'Wooden'),
    'stone': ('돌', 'Stone'),
    'plaster': ('하얀', 'White'),
}
_ONE_WORD_HOMES = ('나무', '돌', '벽돌', '흙')  # 나무집, not 나무 집


def decide_persona_name(facts_rows, arch):
    """{'ko', 'en'} for the liked buildings' (atmosphere, typology_primary,
    material_visual) rows and their persona arch (or None).
    """
    rows = list(facts_rows)
    n = len(rows)
    arch = arch or {}

    place = choose_place([typology for _, typology, _ in rows])
    place_ko, place_en = place[:2] if place else _NO_PLACE

    moods = Counter(mood for mood, _, _ in rows)
    if place_ko == '공장':
        del moods['Industrial']  # no "공장 같은 공장"
    mood = (
        pick(moods, _MOODS, 3, n, 0.25, 1.3)
        or pick(moods, _MOODS, 3, n, 0.15, 1.0)
        or max((row for row in _MOODS if moods[row[0]]), key=lambda row: moods[row[0]], default=None)
    )

    body = arch.get('body')
    if body == 'plaster':
        # 'plaster' is also the arch's fallback when no material is clear.
        white = sum('plaster' in {tag_group(tag) for tag in (tags or [])} for _, _, tags in rows)
        if white < 2 or white / n < LIMITS['share'] - _TOLERANCE:
            body = None
    material_ko, material_en = _MATERIALS.get(body, ('', ''))

    garden = arch.get('head') == 'vine' and place_ko != '공원'
    first_ko = '정원이 있는' if garden else (mood[1] if mood else '')
    first_en = '' if garden or not mood else mood[2]
    joint = '' if place_ko == '집' and material_ko in _ONE_WORD_HOMES else ' '
    thing = joint.join(word for word in (material_ko, place_ko) if word)
    return {
        'ko': ' '.join(word for word in (first_ko, thing) if word),
        'en': ' '.join(word for word in (first_en, material_en, place_en) if word)
              + (' with a Garden' if garden else ''),
    }


def fetch_name_rows(ids):
    """{id: (atmosphere, typology_primary, material_visual)} of the publishable ones. Raises."""
    if not ids:
        return {}
    with connections['buildings'].cursor() as cur:
        cur.execute(
            """
            SELECT canonical_bld_id, atmosphere, typology_primary, material_visual
            FROM canonical_v2_buildings
            WHERE canonical_bld_id = ANY(%s)
              AND is_publishable = true
            """,
            [list(ids)],
        )
        return {row[0]: row[1:] for row in cur.fetchall()}


def persona_name_for(liked_ids, arch):
    """The name of one board. Never fails: without building rows it is still a name."""
    ids = list(dict.fromkeys(liked_ids_of(liked_ids)))
    rows = []
    try:
        rows = fetch_name_rows(ids).values()
    except Exception:
        logger.exception('Persona name: building tags not read')
    return decide_persona_name(rows, arch)


def apply_persona_name(report, name, language):
    """Write `name` ({'ko', 'en'}) into a report dict, in place."""
    report['persona_type'] = name.get(language) or name['ko']
    i18n = report.get('i18n')
    if isinstance(i18n, dict):
        for key, text in name.items():
            if isinstance(i18n.get(key), dict):
                i18n[key]['persona_type'] = text
    report['name_source'] = 'tags'  # the client hides its "AI" label by this
