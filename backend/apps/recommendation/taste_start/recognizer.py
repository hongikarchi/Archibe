"""
recognizer.py -- Turn a user's newest message into structured, DB-grounded tags.

Primary path: JEV (jev_client.call_jev) answers one choice question per axis.
Fallback path: a local longest-keyword-first dictionary built from the vocab
hints, used only when JEV is unavailable.

Both paths produce the same intermediate `Mention` list, which then goes
through one shared pipeline: merge (use / Warm / Industrial), year resolution,
and single-value-axis dedupe.
"""
import functools
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from . import vocab
from .jev_client import JevUnavailable, call_jev
from .normalization import raw_country_values, raw_material_values
from .questions import build_questions, build_state, question_id
from .year_rule import current_year, find_years

logger = logging.getLogger('apps.recommendation')

# Axes that hold a single wanted value: the first want mention wins. Others hold several.
SINGLE_AXES = ('use', 'year', 'built')
# An answered country / *_out question also yields every other option at least this probable
# ("스페인과 포르투갈": 0.83 / 0.16; countries nobody named stay below 0.02).
_EXTRA_PICK_PROB = 0.1
# Exclude removes buildings, so a three-way "excluded" needs a surer answer than "wanted"
# ("공장은 빼고" leaked into the Industrial style at 0.69; real exclusions score 0.9+).
_MIN_EXCLUDE_PROB = 0.75


# -- data classes -------------------------------------------------------------
@dataclass
class Tag:
    """One recognized condition, grounded in building-DB column values.

    `match` maps DB columns to the values a building must have (or, for
    polarity 'exclude', must not have); step 2 turns it into filters/penalties.
    """
    axis: str
    value: object              # str, or (min, max) tuple for axis 'year'
    polarity: str = 'want'     # 'want' | 'exclude'
    label_ko: str = ''
    label_en: str = ''
    match: dict = field(default_factory=dict)
    prob: Optional[float] = None

    @property
    def key(self):
        return (self.axis, _hashable(self.value))

    def to_dict(self):
        return {
            'axis': self.axis,
            'value': list(self.value) if isinstance(self.value, tuple) else self.value,
            'polarity': self.polarity,
            'label_ko': self.label_ko,
            'label_en': self.label_en,
            'match': self.match,
            'prob': self.prob,
        }

    @classmethod
    def from_dict(cls, data):
        value = data['value']
        if data['axis'] == 'year' and isinstance(value, list):
            value = tuple(value)
        return cls(
            axis=data['axis'],
            value=value,
            polarity=data.get('polarity', 'want'),
            label_ko=data.get('label_ko', ''),
            label_en=data.get('label_en', ''),
            match=data.get('match') or {},
            prob=data.get('prob'),
        )


@dataclass
class RecognitionResult:
    tags: list
    source: str                         # 'jev' | 'dictionary'
    raw_probabilities: dict = field(default_factory=dict)


@dataclass
class Mention:
    """A raw hit before merging: what the message said, not yet a Tag."""
    axis: str                  # use|style|atmosphere|color|country|material|element|era|built|year
    value: object
    polarity: str = 'want'     # want | exclude | drop (drop only from the dictionary path)
    prob: Optional[float] = None
    kind: Optional[str] = None  # 'program' | 'typology' for axis 'use'
    pos: int = 0


def _hashable(value):
    return tuple(value) if isinstance(value, list) else value


# -- Tag construction ---------------------------------------------------------
def _year_labels(value):
    lo, hi = value
    if lo is not None and hi is not None:
        if hi - lo == 9 and lo % 10 == 0:
            return f'{lo}년대', f'{lo}s'
        return f'{lo}–{hi}년', f'{lo}-{hi}'
    if lo is not None:
        return f'{lo}년 이후', f'{lo} and later'
    return f'{hi}년 이전', f'up to {hi}'


def make_tag(axis, value, polarity='want', prob=None, kind=None):
    """Build a Tag with labels and DB `match` for (axis, value)."""
    if axis == 'use':
        entry = (vocab.TYPOLOGY if kind == 'typology' else vocab.PROGRAM)[value]
        col = 'typology_primary' if kind == 'typology' else 'program'
        match = {col: [value]}
        # Excluding a name both columns know also drops program-only buildings ("미술관 빼고").
        if (polarity == 'exclude' and value != 'Housing'
                and value in vocab.PROGRAM and value in vocab.TYPOLOGY):
            entry = vocab.PROGRAM[value]    # same labels whichever kind is rebuilt
            match = {'typology_primary': [value], 'program': [value]}
    elif axis == 'year':
        ko, en = _year_labels(value)
        return Tag('year', tuple(value), polarity, ko, en,
                   {'year_min': value[0], 'year_max': value[1]}, prob)
    else:
        entry = vocab.AXIS_VOCAB[axis][value]
        if axis == 'style':
            match = {'style': [value]}
            if value == 'Industrial':
                match['atmosphere'] = ['Industrial']
        elif axis == 'atmosphere':
            match = {'atmosphere': [value]}
            if value == 'Warm':
                match['color_tone'] = ['Warm']
        elif axis == 'color':
            match = {'color_tone': [value]}
        elif axis == 'material':
            match = {'material_visual': raw_material_values(value)}
        elif axis == 'country':
            match = {'location_country': raw_country_values(value)}
        elif axis == 'region':
            match = {'location_country': [raw for c in vocab.REGION_COUNTRIES[value]
                                          for raw in raw_country_values(c)]}
        elif axis == 'element':
            match = {'architectural_elements': [value],
                     'visual_description_contains': [value.lower()]}
        elif axis == 'built':
            match = {'built': value}
        else:
            raise ValueError(f'unsupported axis {axis!r}')
    return Tag(axis, value, polarity, entry.ko, entry.en, match, prob)


# -- shared pipeline ----------------------------------------------------------
_ERA_RANGES = {
    '21st_century': lambda: (2000, None),
    'modern_20th': lambda: (1900, 1999),
    'historic': lambda: (None, 1899),
    'recent': lambda: (current_year() - 5, None),
}


def _typology_first(mentions):
    """use: typology wins over program (never both)."""
    return [m for m in mentions if m.kind == 'typology'] or mentions


def _merge_mentions(mentions):
    """Apply the use / Warm / Industrial merge rules and single-axis dedupe."""
    uses = [m for m in mentions if m.axis == 'use']
    wanted = [m for m in uses if m.polarity == 'want']
    names = {m.value for m in wanted}
    ruled_out = [m for m in uses if m.polarity == 'exclude' and m.value not in names]
    # A broad use that only echoes a specific type is dropped: "도서관 빼고" must not remove
    # every Public building, "창고는 빼고 공장" must not remove Infrastructure.
    covered = {p for m in ruled_out if m.kind == 'typology'
               for p in vocab.TYPOLOGY_PROGRAMS.get(m.value, ()) if p != m.value}
    covered |= {p for m in wanted if m.kind == 'typology'
                for p in vocab.TYPOLOGY_PROGRAMS.get(m.value, ())}
    use = _typology_first(wanted) + [
        m for m in ruled_out if m.kind == 'typology' or m.value not in covered]
    rest = [m for m in mentions if m.axis != 'use']

    # Warm (atmosphere + color) and Industrial (style + atmosphere) -> one mention per polarity.
    for value, axes, axis in (('Warm', ('atmosphere', 'color'), 'atmosphere'),
                              ('Industrial', ('style', 'atmosphere'), 'style')):
        for polarity in ('want', 'exclude'):
            group = [m for m in rest
                     if m.value == value and m.axis in axes and m.polarity == polarity]
            if group:
                pos = min(m.pos for m in group)
                prob = max((m.prob for m in group if m.prob is not None), default=None)
                merged = {id(m) for m in group}
                rest = [m for m in rest if id(m) not in merged]
                rest.append(Mention(axis, value, polarity, prob, pos=pos))

    seen_single = set()
    out = []
    for m in sorted(use + rest, key=lambda m: m.pos):
        if m.axis in SINGLE_AXES and m.polarity == 'want':
            if m.axis in seen_single:
                continue
            seen_single.add(m.axis)
        out.append(m)
    return out


def _mention_to_tag(m):
    return make_tag(m.axis, m.value, m.polarity, m.prob, m.kind)


def _year_mentions(text, mentions):
    """Numeric range from the text wins; otherwise map JEV/dictionary era words."""
    era = [m for m in mentions if m.axis == 'era']
    mentions = [m for m in mentions if m.axis != 'era']
    found = find_years(text)
    if found is None:
        return mentions + [Mention('year', _ERA_RANGES[m.value](), m.polarity, m.prob, pos=m.pos)
                           for m in era]
    years, (start, end) = found
    polarity = _polarity_at(text.lower(), start, end)
    return mentions + [Mention('year', years, polarity)]


def _outranks(old, new):
    """Same value wanted and excluded: True when the earlier tag has the better probability."""
    if old.polarity == new.polarity or old.prob is None or new.prob is None:
        return False
    return old.prob > new.prob or (old.prob == new.prob and old.polarity == 'exclude')


def _combine(mentions, text):
    """Mentions from one message -> final tag list."""
    mentions = _year_mentions(text, mentions)
    # 'drop' = dictionary path: "상관없어" with nothing to drop
    mentions = _merge_mentions([m for m in mentions if m.polarity != 'drop'])

    result = []
    for m in mentions:
        tag = _mention_to_tag(m)
        if any(t.key == tag.key and _outranks(t, tag) for t in result):
            continue
        if tag.axis in SINGLE_AXES and tag.polarity == 'want':
            result = [t for t in result if not (t.axis == tag.axis and t.polarity == 'want')]
        result = [t for t in result if t.key != tag.key]
        result.append(tag)
    return result


# -- JEV path -----------------------------------------------------------------
def _prob(answer, choice):
    probs = answer.get('probabilities') or {}
    p = probs.get(choice)
    return float(p) if isinstance(p, (int, float)) else None


def _parse_jev(answers):
    """JEV answers -> (mentions, raw probabilities)."""
    mentions, raw = [], {}
    axis_q = (
        ('program', 'use', vocab.PROGRAM, 'program', 'want'),
        ('program_out', 'use', vocab.PROGRAM, 'program', 'exclude'),
        ('typology', 'use', vocab.TYPOLOGY, 'typology', 'want'),
        ('typology_out', 'use', vocab.TYPOLOGY, 'typology', 'exclude'),
        ('country', 'country', vocab.COUNTRY, None, 'want'),
        ('country_out', 'country', vocab.COUNTRY, None, 'exclude'),
    )
    for qid, ans in answers.items():
        if isinstance(ans, dict):
            raw[qid] = ans.get('probabilities') or {}
    for qid, axis, options, kind, polarity in axis_q:
        ans = answers.get(qid) or {}
        choice = ans.get('choice')
        picks = [choice] if choice in options else []
        if picks and (axis == 'country' or polarity == 'exclude'):
            picks += [v for v in options
                      if v != choice and (_prob(ans, v) or 0) >= _EXTRA_PICK_PROB]
        if polarity == 'exclude' and sum(_prob(ans, v) or 0 for v in picks) < _MIN_EXCLUDE_PROB:
            continue
        mentions += [Mention(axis, v, polarity, _prob(ans, v), kind) for v in picks]
    ans = answers.get('built') or {}
    if ans.get('choice') in ('built_only', 'unbuilt_only'):
        mentions.append(Mention('built', ans['choice'], 'want', _prob(ans, ans['choice'])))
    for prefix, axis, options in (('mat_', 'material', vocab.MATERIAL),
                                  ('el_', 'element', vocab.ELEMENT),
                                  ('style_', 'style', vocab.STYLE),
                                  ('mood_', 'atmosphere', vocab.ATMOSPHERE),
                                  ('color_', 'color', vocab.COLOR),
                                  ('era_', 'era', vocab.ERA),
                                  ('region_', 'region', vocab.REGION)):
        for value in options:
            ans = answers.get(question_id(prefix, value)) or {}
            choice = ans.get('choice')
            if choice == 'excluded' and (_prob(ans, choice) or 0) < _MIN_EXCLUDE_PROB:
                continue
            if choice in ('wanted', 'excluded'):
                mentions.append(Mention(axis, value, 'want' if choice == 'wanted' else 'exclude',
                                        _prob(ans, choice)))
    return mentions, raw


# -- dictionary fallback ------------------------------------------------------
_DROP_RE = re.compile(r'^\s*(일|이|가|은|는|도)?\s*(필요\s*(는|가)?\s*없|아니어도|아니라도|상관\s*없|안\s*중요|중요하지\s*않)')
# One short noun may sit between the keyword and the negation ("콘크리트 건물을 제외한").
# None of these nouns is a keyword, and punctuation never matches, so nothing else is crossed.
_NOUNS = '건물|건축물|건축|공간|재료|소재|마감|느낌|분위기|스타일|양식|색감|색|톤|사례|작품|프로젝트|나라|시대|것|거|곳'
_EXCLUDE_RE = re.compile(
    r'^\s*(?:스타일|풍|식|적인|인|한|로\s*(?:된|만든|지은))?\s*(?:[은는이가을를도의]\s*)?'
    r'(?:(?:' + _NOUNS + r')들?\s*(?:[은는이가을를도만]\s*)?)?'
    r'(?:아니|아닌|말고|빼(?!어[나난남날]|곡)|뺀|싫|제외|없이|없는|(?:하|스럽|적이)?지\s*(?:는|도)?\s*않)')
# "A랑 B는 빼고" / "not A or B": the words allowed between two list items.
_KO_LIST_RE = re.compile(r'\s*(?:와|과|랑|이랑|하고|나|이나|및)\s*')
_EN_LIST_RE = re.compile(r'\s*(?:or|nor)\s+(?:an?\s+|the\s+)?')
_EN_NEG_RE = re.compile(r'\b(not|no|without)\s+(an?\s+|the\s+)?$')
_SPLIT_RE = re.compile(r'[,/;—]')
_PAREN_RE = re.compile(r'\([^)]*\)')
_HANGUL_RE = re.compile(r'[가-힣]')


def _keywords(entry, axis):
    """Dictionary keywords for one vocab entry (from hint + English label)."""
    words = {entry.en.lower()} if axis != 'era' else set()
    for tok in _SPLIT_RE.split(_PAREN_RE.sub('', entry.hint)):
        tok = tok.strip().lower()
        if not tok or any(c.isdigit() for c in tok) or len(tok.split()) > 3:
            continue
        words.add(tok)
    if axis in ('atmosphere', 'color', 'style'):
        # Bare Korean adjective stems: '따뜻한 분위기' -> '따뜻한', '따뜻'; '차분한' -> '차분'.
        for w in list(words):
            first = w.split()[0]
            if _HANGUL_RE.match(first) and first.endswith('한'):
                words.add(first)
                if len(first) >= 3:
                    words.add(first[:-1])
    out = set()
    for w in words:
        if len(w) >= 2 or (axis == 'material' and _HANGUL_RE.match(w)):
            out.add(w)
    return out


@functools.lru_cache(maxsize=1)
def _keyword_table():
    """[(compiled regex, keyword_len, [(axis, value, kind)])] longest keyword first."""
    sources = (
        ('use', vocab.PROGRAM, 'program'), ('use', vocab.TYPOLOGY, 'typology'),
        ('style', vocab.STYLE, None), ('atmosphere', vocab.ATMOSPHERE, None),
        ('color', vocab.COLOR, None), ('country', vocab.COUNTRY, None),
        ('material', vocab.MATERIAL, None), ('element', vocab.ELEMENT, None),
        ('era', vocab.ERA, None), ('region', vocab.REGION, None),
    )
    by_kw = {}
    for axis, options, kind in sources:
        for value, entry in options.items():
            for kw in _keywords(entry, axis):
                by_kw.setdefault(kw, []).append((axis, value, kind))
    table = []
    for kw in sorted(by_kw, key=len, reverse=True):
        if kw.isascii():
            pat = re.compile(r'(?<![a-z0-9])' + re.escape(kw) + r'(?![a-z0-9])')
        else:
            pat = re.compile(re.escape(kw))
        table.append((pat, by_kw[kw]))
    return table


def _polarity_at(text, start, end):
    tail = text[end:end + 20]
    if _DROP_RE.match(tail):
        return 'drop'
    if _EXCLUDE_RE.match(tail) or _EN_NEG_RE.search(text[max(0, start - 12):start]):
        return 'exclude'
    return 'want'


def _spread_exclusion(text, hits):
    """Carry an exclusion across a list. `hits` are [start, end, polarity, targets] in order."""
    for first, second in zip(hits[-2::-1], hits[::-1]):      # Korean: backwards from the negation
        if (second[2], first[2]) == ('exclude', 'want') and _KO_LIST_RE.fullmatch(text, first[1], second[0]):
            first[2] = 'exclude'
    for first, second in zip(hits, hits[1:]):                # English: forwards from "not"
        if (first[2], second[2]) == ('exclude', 'want') and _EN_LIST_RE.fullmatch(text, first[1], second[0]):
            second[2] = 'exclude'


def _dictionary_mentions(text):
    """Longest-keyword-first substring matching with span masking."""
    low = text.lower()
    masked = low
    hits = []
    for pat, targets in _keyword_table():
        for start, end in [m.span() for m in pat.finditer(masked)]:
            hits.append([start, end, _polarity_at(low, start, end), targets])
            masked = masked[:start] + '\x00' * (end - start) + masked[end:]
    _spread_exclusion(low, sorted(hits, key=lambda h: h[0]))
    return [Mention(axis, value, pol, None, kind, pos=start)
            for start, _, pol, targets in hits
            for axis, value, kind in targets]


# -- public entry point -------------------------------------------------------
def recognize_tags(text):
    """Recognize tags in one message `text` (every message is a fresh search)."""
    try:
        answers = call_jev(build_state(text), build_questions())
    except JevUnavailable as exc:
        logger.info('taste_start: JEV unavailable (%s), using dictionary fallback', exc)
        mentions = _dictionary_mentions(text)
        return RecognitionResult(_combine(mentions, text), 'dictionary', {})
    mentions, raw = _parse_jev(answers)
    return RecognitionResult(_combine(mentions, text), 'jev', raw)
