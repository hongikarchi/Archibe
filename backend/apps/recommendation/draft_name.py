"""Names of Discovery draft boards (issue #688). Pure, no DB.

The name is also how code recognises a draft. Boards made before #688 are named
'discovery_YYMMDD_HHMM' and keep that name, so both forms are recognised.
"""
import re

_LEGACY_PREFIX = 'discovery_'

# (first hour, Korean, English), in day order.
_DAY_PARTS = (
    (0, '새벽', 'early morning'),
    (6, '아침', 'morning'),
    (11, '낮', 'afternoon'),
    (17, '저녁', 'evening'),
    (21, '밤', 'night'),
)
_EN_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
              'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
_KO_FORMAT = '{month}월 {day}일 {part}의 탐색'
_EN_FORMAT = '{month} {day} {part} finds'

_NUMBER = '[0-9]{1,2}'
_SUFFIX = '( [0-9]+)?'

# Used by Python re and by PostgreSQL (name__regex): keep the syntax common to both.
DRAFT_NAME_PATTERN = '^{legacy}|^{ko}{suffix}$|^{en}{suffix}$'.format(
    legacy=_LEGACY_PREFIX,
    ko=_KO_FORMAT.format(
        month=_NUMBER, day=_NUMBER,
        part='({})'.format('|'.join(ko for _, ko, _en in _DAY_PARTS)),
    ),
    en=_EN_FORMAT.format(
        month='({})'.format('|'.join(_EN_MONTHS)), day=_NUMBER,
        part='({})'.format('|'.join(en for _, _ko, en in _DAY_PARTS)),
    ),
    suffix=_SUFFIX,
)


def is_discovery_draft_name(name):
    """Return True iff `name` is a discovery draft default name."""
    return bool(name) and re.search(DRAFT_NAME_PATTERN, name) is not None


def build_draft_name(local_dt, language, taken_names):
    """Name for a new draft made at `local_dt`, not in `taken_names`."""
    _, ko, en = [p for p in _DAY_PARTS if p[0] <= local_dt.hour][-1]
    if language == 'en':
        base = _EN_FORMAT.format(month=_EN_MONTHS[local_dt.month - 1], day=local_dt.day, part=en)
    else:
        base = _KO_FORMAT.format(month=local_dt.month, day=local_dt.day, part=ko)
    taken = set(taken_names)
    name, number = base, 1
    while name in taken:
        number += 1
        name = f'{base} {number}'
    return name
