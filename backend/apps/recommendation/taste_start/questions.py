"""
questions.py -- Build the JEV `questions` + `state` payload for one user message.

Choice questions for what is WANTED (program, typology, country) and what is
ruled out (`*_out`), plus `built`. Every other axis asks one three-way question
(wanted / excluded / not_mentioned) per value: `mat_<group>`, `el_<element>`,
`style_<Value>`, `mood_<Value>`, `color_<Value>`, `era_<value>`, `region_<Value>`.

Prompt text is the validated spike prompt. STRICT is load-bearing: without it
accuracy collapsed (Korean text tagged country=South Korea, concrete tagged
Brutalist).
"""
from . import vocab

STRICT = (
    ' Judge ONLY the newest message. Answer an option only if the newest message explicitly names it'
    ' (the word itself or a close synonym). Do not infer it from other words — e.g. concrete does NOT mean Brutalist,'
    ' earth/mud does NOT mean Vernacular, an architect name does NOT mean a country. The language the message is'
    ' written in (Korean, English) says nothing about the country.'
    ' If not explicitly named, answer none.'
)
NOT_RULED_OUT = ' An item the user rules out (빼고, 말고, 제외) is not an answer.'

STRICT_THREE_WAY = (
    ' Judge only the newest message. Count it only if the message names it or a close synonym;'
    ' do not infer it from other words. The language of the message says nothing about the country.'
)
STRICT_ITEM = (
    ' Only THIS exact item (or a direct synonym) counts. Related items do NOT count:'
    ' courtyard (중정) is not garden (정원) is not atrium (아트리움); 중정 = Courtyard only,'
    ' 마당 = Courtyard only, 정원 = Garden only, 아트리움 = Atrium only. Do not infer the item'
    ' from the building type.'
)
STYLE_NOTE = (
    ' 모던, modern, 모더니즘 mean Modernist only; 현대, 현대적인, contemporary mean Contemporary only.'
)
ERA_NOTE = (
    ' Style words such as 모던, modern, modernist, 모더니즘, 현대적인, contemporary are STYLE,'
    ' not a period: answer not_mentioned for them. Numbers are handled elsewhere.'
)

PROGRAM_INSTRUCTION = 'Which building use (program) does the user want to see?'
TYPOLOGY_GENERIC = (
    ' Answer only for a specific type that is named'
    ' (e.g. 단독주택=House, 아파트=Apartment, 도서관=Library, 와이너리=Winery,'
    ' 유치원=Kindergarten, 기차역=Train Station). Generic words are NOT specific types and must be'
    ' answered none here (they belong to the broad-use question): 주거, 주거 건물, plain 주택,'
    ' 집합/공동 주거, housing, residential, 건물, 건축.'
)
RULE_OUT = ' does the user rule out (빼고, 말고, 제외, not, without)?'

NONE = 'none'
NOT_MENTIONED = 'not_mentioned'


def _choice(instructions, options):
    """Axis Choice question: options + a 'none' fallback, STRICT appended."""
    criteria = vocab.criteria(options)
    criteria[NONE] = 'Not explicitly named in the newest message'
    return {'type': 'choice', 'instructions': instructions + STRICT, 'criteria': criteria}


def _three_way(what, hint, extra=''):
    return {
        'type': 'choice',
        'instructions': f'What does the user say about this {what}: {hint}?' + STRICT_THREE_WAY + extra,
        'criteria': {
            'wanted': f'The user wants this {what}',
            'excluded': f'The user does NOT want this {what}'
                        ' (빼고, 말고, 제외한, 아닌, 하지 않은, not, without)',
            NOT_MENTIONED: 'Not mentioned in the newest message',
        },
    }


# (question id prefix, vocab, noun used in the prompt, extra instruction)
THREE_WAY = (
    ('mat_', vocab.MATERIAL, 'material', STRICT_ITEM),
    ('el_', vocab.ELEMENT, 'architectural element', STRICT_ITEM),
    ('style_', vocab.STYLE, 'architectural style', STYLE_NOTE),
    ('mood_', vocab.ATMOSPHERE, 'atmosphere or mood', ''),
    ('color_', vocab.COLOR, 'colour palette', ''),
    ('era_', vocab.ERA, 'period of construction', ERA_NOTE),
    ('region_', vocab.REGION, 'world region', ''),
)


def question_id(prefix, value):
    return prefix + (value.lower() if prefix == 'el_' else value)


def build_questions():
    """Return the JEV questions dict for one message."""
    q = {
        'program': _choice(PROGRAM_INSTRUCTION + NOT_RULED_OUT, vocab.PROGRAM),
        'program_out': _choice('Which building use (program)' + RULE_OUT, vocab.PROGRAM),
        'typology': _choice('Which SPECIFIC building type does the user ask for?' + TYPOLOGY_GENERIC
                            + NOT_RULED_OUT, vocab.TYPOLOGY),
        'typology_out': _choice('Which SPECIFIC building type' + RULE_OUT + TYPOLOGY_GENERIC,
                                vocab.TYPOLOGY),
        'country': _choice('Which country should the buildings be in?' + NOT_RULED_OUT, vocab.COUNTRY),
        'country_out': _choice('Which country' + RULE_OUT, vocab.COUNTRY),
        'built': {
            'type': 'choice',
            'instructions': 'Does the newest message say whether the buildings must be already built?'
                            ' Judge only the newest message; if it says nothing about built/unbuilt,'
                            ' answer not_mentioned.',
            'criteria': dict(vocab.criteria(vocab.BUILT),
                             **{NOT_MENTIONED: 'Nothing said about built vs unbuilt'}),
        },
    }
    for prefix, options, what, extra in THREE_WAY:
        for value, entry in options.items():
            q[question_id(prefix, value)] = _three_way(what, entry.hint, extra)
    return q


def build_state(text):
    """Context string sent as JEV `state`."""
    return f'Newest message from a user searching for architecture references:\n{text}'
