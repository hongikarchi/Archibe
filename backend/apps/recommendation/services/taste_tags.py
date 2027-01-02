"""
taste_tags.py -- the taste axes and how a building row's values are read for them.

PURE module (no Django, DB or LLM). report_text.py counts liked-only tag
frequencies with it (for the `description` paragraph), and
pattern_paragraph/facts.py uses the same extraction, so the two counts stay
axis-for-axis consistent.
"""
# Axis order is the base (pre-sort) candidate order, and therefore the
# deterministic tie-break order when a comparator returns 0 (equal ratio AND
# equal support) -- Python's sort is stable, so ties keep this ordering.
AXES = (
    'style',
    'atmosphere',
    'color_tone',
    'program',
    'typology_primary',
    'material_visual',
    'typology_tags',
    'architectural_elements',
    'architect_names',
    'decade',
    'location_country',
)

# Axes whose row value is a single scalar (TEXT column).
_SCALAR_AXES = frozenset({
    'style', 'atmosphere', 'color_tone', 'program', 'typology_primary', 'location_country',
})

# Axes whose row value is an array (TEXT[] column) -- a card "has" every
# distinct normalised element.
_ARRAY_AXES = frozenset({
    'material_visual', 'typology_tags', 'architectural_elements', 'architect_names',
})

# 'decade' is derived from project_year (INTEGER) -- handled specially in
# extract_axis_values, not a DB column name.
_DERIVED_AXES = frozenset({'decade'})


def _normalise(value):
    """lowercase + strip a single tag value; '' for null/empty/non-string-able input."""
    if value is None:
        return ''
    text = str(value).strip().lower()
    return text


def extract_axis_values(row, axis):
    """Return the set of normalised values `row` carries for `axis`.

    Skips null/empty values. Returns an empty set for an axis the row has
    no usable data for.
    """
    if axis in _DERIVED_AXES:
        year = row.get('project_year')
        if year is None:
            return set()
        try:
            year_int = int(year)
        except (TypeError, ValueError):
            return set()
        decade = (year_int // 10) * 10
        return {f'{decade}s'}

    if axis in _ARRAY_AXES:
        raw = row.get(axis) or []
        out = set()
        for item in raw:
            norm = _normalise(item)
            if norm:
                out.add(norm)
        return out

    if axis in _SCALAR_AXES:
        norm = _normalise(row.get(axis))
        return {norm} if norm else set()

    return set()
