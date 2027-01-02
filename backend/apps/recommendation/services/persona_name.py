"""persona_name.py -- the persona report's name, built from tags (#642).

[mood or garden] + [material] + [place], e.g. "고요한 나무집". No model call:
the same liked buildings and arch always give the same name. The material and
the garden come from the persona arch, so the name matches the drawing.

It is stored as the report's `persona_type`, which a board also takes as its
default name.
"""
import logging
from collections import Counter

from django.db import connections

from ..report_signature import liked_ids_of
from .persona_arch import LIMITS, tag_group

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
# (ko, en, usual share of its typologies together, typology_primary values)
_PLACES = (
    ('집', 'House', 0.4088, ('House', 'Housing', 'Apartment', 'Student Housing')),
    ('전시관', 'Gallery', 0.0586, ('Museum', 'Gallery')),
    ('학교', 'School', 0.043, ('School', 'University')),
    ('유치원', 'Kindergarten', 0.0079, ('Kindergarten',)),
    ('도서관', 'Library', 0.0132, ('Library',)),
    ('사무실', 'Office', 0.0802, ('Office',)),
    ('예배당', 'Chapel', 0.0191, ('Religious Building',)),
    ('공원', 'Park', 0.0354, ('Park',)),
    ('극장', 'Theater', 0.0161, ('Theatre', 'Concert Hall')),
    ('호텔', 'Hotel', 0.0251, ('Hotel',)),
    ('식당', 'Restaurant', 0.0349, ('Restaurant',)),
    ('가게', 'Shop', 0.0394, ('Retail', 'Shopping Centre')),
    ('체육관', 'Gym', 0.0319, ('Sports Centre', 'Stadium')),
    ('기차역', 'Train Station', 0.0034, ('Train Station',)),
    ('쉼터', 'Pavilion', 0.0211, ('Pavilion',)),
    ('와이너리', 'Winery', 0.004, ('Winery',)),
    ('공공건물', 'Civic Building', 0.0337, ('Civic Building',)),
    ('공장', 'Factory', 0.0213, ('Industrial',)),
    ('병원', 'Hospital', 0.0104, ('Hospital',)),
    ('요양원', 'Care Home', 0.0036, ('Care Home',)),
    ('다리', 'Bridge', 0.006, ('Bridge',)),
    ('주차장', 'Car Park', 0.003, ('Car Park',)),
    ('창고', 'Warehouse', 0.0025, ('Warehouse',)),
    ('추모관', 'Memorial', 0.0024, ('Memorial',)),
    ('공항', 'Airport', 0.0021, ('Airport',)),
    ('은행', 'Bank', 0.0004, ('Bank',)),
)
_NO_PLACE = ('건물', 'Building')
_PLACE_OF = {typology: ko for ko, _, _, typologies in _PLACES for typology in typologies}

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


def _pick(counts, table, usual_at, n, share, times, by_count=False):
    """The row of `table` (_MOODS or _PLACES) that passes both limits with the
    most times its usual share, ties to the higher count (`by_count`: with the
    most buildings). Full ties go to table order.
    """
    passing = []
    for row in table:
        key, usual = row[0], row[usual_at]
        count = counts.get(key, 0)
        if count < (2 if n >= 3 else 1):
            continue
        ratio = count / n / usual
        if count / n >= share - _TOLERANCE and ratio >= times - _TOLERANCE:
            passing.append((count if by_count else (ratio, count), row))
    return max(passing, key=lambda item: item[0])[1] if passing else None  # first of equals


def decide_persona_name(facts_rows, arch):
    """{'ko', 'en'} for the liked buildings' (atmosphere, typology_primary,
    material_visual) rows and their persona arch (or None).
    """
    rows = list(facts_rows)
    n = len(rows)
    arch = arch or {}

    places = Counter(_PLACE_OF[typology] for _, typology, _ in rows if typology in _PLACE_OF)
    place = (_pick(places, _PLACES, 2, n, 0.4, 1.2, by_count=True)
             or _pick(places, _PLACES, 2, n, 0.15, 1.0))
    place_ko, place_en = place[:2] if place else _NO_PLACE

    moods = Counter(mood for mood, _, _ in rows)
    if place_ko == '공장':
        del moods['Industrial']  # no "공장 같은 공장"
    mood = (
        _pick(moods, _MOODS, 3, n, 0.25, 1.3)
        or _pick(moods, _MOODS, 3, n, 0.15, 1.0)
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
