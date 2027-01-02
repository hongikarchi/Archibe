"""persona_place.py -- the one place of a board, from its liked buildings.

The persona name (persona_name.py) and the thing beside the persona arch
(persona_arch.py) both read it from here, so the name and the drawing agree.
A place needs 25% of the liked buildings, a house 50% (approved 2027-01-03).
"""
from collections import Counter

_TOLERANCE = 1e-9

# Share of all publishable buildings (36,864 development rows, 2027-01-02).
# Recompute after a large change of the corpus. The order settles ties.
# (ko, en, usual share of its typologies together, typology_primary values, thing beside the arch)
PLACES = (
    ('집', 'House', 0.4088, ('House', 'Housing', 'Apartment', 'Student Housing'), 'mailbox'),
    ('전시관', 'Gallery', 0.0586, ('Museum', 'Gallery'), 'easel'),
    ('학교', 'School', 0.043, ('School', 'University'), 'books'),
    ('유치원', 'Kindergarten', 0.0079, ('Kindergarten',), 'books'),
    ('도서관', 'Library', 0.0132, ('Library',), 'bench'),
    ('사무실', 'Office', 0.0802, ('Office',), 'lamp'),
    ('예배당', 'Chapel', 0.0191, ('Religious Building',), 'bell'),
    ('공원', 'Park', 0.0354, ('Park',), 'plant'),
    ('극장', 'Theater', 0.0161, ('Theatre', 'Concert Hall'), 'bench'),
    ('호텔', 'Hotel', 0.0251, ('Hotel',), 'suitcase'),
    ('식당', 'Restaurant', 0.0349, ('Restaurant',), 'suitcase'),
    ('가게', 'Shop', 0.0394, ('Retail', 'Shopping Centre'), None),
    ('체육관', 'Gym', 0.0319, ('Sports Centre', 'Stadium'), 'ball'),
    ('기차역', 'Train Station', 0.0034, ('Train Station',), 'cone'),
    ('쉼터', 'Pavilion', 0.0211, ('Pavilion',), 'bench'),
    ('와이너리', 'Winery', 0.004, ('Winery',), 'suitcase'),
    ('공공건물', 'Civic Building', 0.0337, ('Civic Building',), 'bench'),
    ('공장', 'Factory', 0.0213, ('Industrial',), None),
    ('병원', 'Hospital', 0.0104, ('Hospital',), None),
    ('요양원', 'Care Home', 0.0036, ('Care Home',), None),
    ('다리', 'Bridge', 0.006, ('Bridge',), 'cone'),
    ('주차장', 'Car Park', 0.003, ('Car Park',), None),
    ('창고', 'Warehouse', 0.0025, ('Warehouse',), None),
    ('추모관', 'Memorial', 0.0024, ('Memorial',), 'bench'),
    ('공항', 'Airport', 0.0021, ('Airport',), 'cone'),
    ('은행', 'Bank', 0.0004, ('Bank',), 'lamp'),
)
PLACE_OF = {typology: row[0] for row in PLACES for typology in row[3]}


def pick(counts, table, usual_at, n, share, times, by_count=False):
    """The row of `table` (moods or PLACES) that passes both limits with the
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


def choose_place(typologies):
    """The PLACES row for the typology_primary of every liked building (None
    allowed), or None.
    """
    n = len(typologies)
    counts = Counter(PLACE_OF[typology] for typology in typologies if typology in PLACE_OF)
    # Houses are 4 in 10 of all buildings, so a house needs half of the likes.
    if n and counts['집'] / n < 0.5 - _TOLERANCE:
        del counts['집']
    return (pick(counts, PLACES, 2, n, 0.4, 1.2, by_count=True)
            or pick(counts, PLACES, 2, n, 0.25, 1.0))
