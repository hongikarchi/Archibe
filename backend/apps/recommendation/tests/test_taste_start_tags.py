"""
Tests for apps.recommendation.taste_start (tag recognition layer).

No network and no buildings DB: JEV (`call_jev`) is mocked, `requests.post` is
mocked for the client tests.
"""
from unittest import mock

import pytest
import requests
from django.test import override_settings

from apps.recommendation.taste_start import (
    JevUnavailable, Tag, parse_years, recognize_tags,
)
from apps.recommendation.taste_start import jev_client, recognizer, tag_io, vocab
from apps.recommendation.taste_start.normalization import (
    MATERIAL_GROUP_MAP, raw_country_values, raw_material_values,
)
from apps.recommendation.taste_start.questions import build_questions

CALL = 'apps.recommendation.taste_start.recognizer.call_jev'


def fake_jev(**picks):
    """Return a call_jev replacement answering `picks` (qid -> choice), defaults elsewhere."""
    def _call(state, questions):
        answers = {}
        for qid, q in questions.items():
            if qid in picks:
                choice = picks[qid]
            elif 'not_mentioned' in q['criteria']:
                choice = 'not_mentioned'
            else:
                choice = 'none'
            answers[qid] = {'type': 'choice', 'choice': choice, 'confidence': 0.9,
                            'probabilities': {choice: 0.9}}
        return answers
    return _call


def run(text, **picks):
    with mock.patch(CALL, side_effect=fake_jev(**picks)):
        return recognize_tags(text)


def by_axis(result):
    return {(t.axis, t.value if not isinstance(t.value, tuple) else t.value): t for t in result.tags}


# -- year rule ----------------------------------------------------------------
@pytest.mark.parametrize('text,want', [
    ('2010년대 일본 주택', (2010, 2019)),
    ('90년대 오피스', (1990, 1999)),
    ('2000년 이후 도서관', (2000, None)),
    ('1950년 이전 건물', (None, 1950)),
    ('since 2005 houses', None),   # 'since' only counts AFTER the number
    ('도서관', None),
    ('최근에 지어진 미술관', None),
    ('콘서트홀', None),
])
def test_parse_years(text, want):
    assert parse_years(text) == want


def test_parse_years_two_digit_2000s():
    assert parse_years('10년대') == (2010, 2019)


# -- vocab sanity -------------------------------------------------------------
def test_vocab_sizes():
    assert len(vocab.PROGRAM) == 13 and 'Other' not in vocab.PROGRAM
    assert len(vocab.TYPOLOGY) == 35
    assert len(vocab.COUNTRY) <= 254
    assert len(vocab.MATERIAL) == 11 and len(vocab.ELEMENT) == 13


def test_choice_questions_stay_under_limit_and_have_strict():
    q = build_questions()
    for qid in ('program', 'typology', 'country', 'program_out', 'typology_out', 'country_out'):
        assert len(q[qid]['criteria']) <= 255
        assert 'Judge ONLY the newest message' in q[qid]['instructions']


# -- use merge ----------------------------------------------------------------
def test_typology_wins_over_program():
    res = run('도서관', program='Public', typology='Library')
    use = [t for t in res.tags if t.axis == 'use']
    assert len(use) == 1
    assert use[0].value == 'Library'
    assert use[0].match == {'typology_primary': ['Library']}
    assert res.source == 'jev'


def test_program_only_when_no_typology():
    res = run('공공 건축', program='Public')
    (use,) = [t for t in res.tags if t.axis == 'use']
    assert use.match == {'program': ['Public']}


def test_no_tags_for_vague_message():
    assert run('그냥 멋진 거 보여줘').tags == []


# -- Warm / Industrial merge ---------------------------------------------------
def test_warm_atmosphere_and_color_merge_into_one_tag():
    res = run('따뜻한 색감의 따뜻한 공간', mood_Warm='wanted', color_Warm='wanted')
    warm = [t for t in res.tags if t.value == 'Warm']
    assert len(warm) == 1
    assert warm[0].axis == 'atmosphere'
    assert warm[0].match == {'atmosphere': ['Warm'], 'color_tone': ['Warm']}


def test_warm_color_alone_becomes_atmosphere_tag():
    res = run('따뜻한 색감', color_Warm='wanted')
    (t,) = res.tags
    assert (t.axis, t.value) == ('atmosphere', 'Warm')


def test_industrial_style_and_atmosphere_merge():
    res = run('인더스트리얼', style_Industrial='wanted', mood_Industrial='wanted')
    (t,) = res.tags
    assert t.axis == 'style'
    assert t.match == {'style': ['Industrial'], 'atmosphere': ['Industrial']}


# -- year / era ----------------------------------------------------------------
def test_numeric_year_wins_over_era_answer():
    res = run('2010년대 최근 건물', era_recent='wanted')
    (t,) = res.tags
    assert t.axis == 'year' and t.value == (2010, 2019)


@pytest.mark.parametrize('era,want', [
    ('21st_century', (2000, None)),
    ('modern_20th', (1900, 1999)),
    ('historic', (None, 1899)),
])
def test_era_words_map_to_ranges(era, want):
    (t,) = run('시대', **{f'era_{era}': 'wanted'}).tags
    assert t.axis == 'year' and t.value == want


def test_recent_era_is_current_year_minus_five():
    with mock.patch.object(recognizer, 'current_year', return_value=2026):
        (t,) = run('최근', era_recent='wanted').tags
    assert t.value == (2021, None)


# -- built ---------------------------------------------------------------------
def test_built_tags():
    (t,) = run('지어진 걸로', built='built_only').tags
    assert (t.axis, t.value) == ('built', 'built_only')
    (t,) = run('계획안만', built='unbuilt_only').tags
    assert t.value == 'unbuilt_only'
    assert run('계획안도 괜찮아', built='unbuilt_ok').tags == []
    assert run('아무말').tags == []


# -- materials / elements ------------------------------------------------------
def test_material_and_element_polarity():
    res = run('벽돌은 아니고 나무, 중정', mat_brick='excluded', mat_wood='wanted',
              el_courtyard='wanted', el_stair='excluded')
    tags = by_axis(res)
    assert tags[('material', 'brick')].polarity == 'exclude'
    assert tags[('material', 'wood')].polarity == 'want'
    assert 'timber' in tags[('material', 'wood')].match['material_visual']
    court = tags[('element', 'Courtyard')]
    assert court.match == {'architectural_elements': ['Courtyard'],
                           'visual_description_contains': ['courtyard']}
    assert tags[('element', 'Stair')].polarity == 'exclude'


def test_country_match_uses_raw_spellings():
    (t,) = run('튀르키예', country='Turkey').tags
    assert 'Türkiye' in t.match['location_country']
    assert t.prob == 0.9


# -- single message ------------------------------------------------------------
def test_single_value_axis_keeps_one_want():
    res = run('도서관과 미술관', era_historic='wanted', era_recent='wanted')
    assert len([t for t in res.tags if t.axis == 'year']) == 1


def test_styles_and_moods_can_be_several():
    res = run('x', style_Minimalist='wanted', style_Brutalist='excluded',
              mood_Serene='wanted', mood_Raw='wanted', color_Dark='excluded')
    got = {(t.axis, t.value, t.polarity) for t in res.tags}
    assert got == {('style', 'Minimalist', 'want'), ('style', 'Brutalist', 'exclude'),
                   ('atmosphere', 'Serene', 'want'), ('atmosphere', 'Raw', 'want'),
                   ('color', 'Dark', 'exclude')}


def jev_probs(**answers):
    """qid -> (choice, probabilities); everything else unanswered."""
    out = {qid: {'choice': c, 'probabilities': p} for qid, (c, p) in answers.items()}
    with mock.patch(CALL, return_value=out):
        return recognize_tags('x').tags


def test_country_takes_every_probable_option_but_never_none():
    tags = jev_probs(country=('Spain', {'Spain': 0.83, 'Portugal': 0.16, 'Italy': 0.01, 'none': 0.2}))
    assert [t.value for t in tags] == ['Spain', 'Portugal']
    assert jev_probs(country=('none', {'none': 0.8, 'Spain': 0.2})) == []


def test_unsure_exclusion_is_ignored_but_unsure_want_is_kept():
    tags = jev_probs(style_Industrial=('excluded', {'excluded': 0.69}),
                     mat_concrete=('excluded', {'excluded': 0.99}),
                     mood_Warm=('wanted', {'wanted': 0.5}))
    assert {(t.value, t.polarity) for t in tags} == {('concrete', 'exclude'), ('Warm', 'want')}


def test_region_wanted_country_excluded():
    tags = jev_probs(region_Asia=('wanted', {'wanted': 0.9}), country_out=('Japan', {'Japan': 0.9}))
    got = {(t.axis, t.value, t.polarity) for t in tags}
    assert got == {('region', 'Asia', 'want'), ('country', 'Japan', 'exclude')}


@pytest.mark.parametrize('want_p,out_p,expect', [(0.9, 0.5, 'want'), (0.5, 0.9, 'exclude')])
def test_wanted_and_excluded_keeps_the_more_probable(want_p, out_p, expect):
    (t,) = jev_probs(country=('Japan', {'Japan': want_p}), country_out=('Japan', {'Japan': out_p}))
    assert t.polarity == expect


def test_excluded_use_covers_both_columns_and_survives_rebuild():
    (t,) = run('미술관 빼고', program_out='Museum', typology_out='Museum').tags
    assert t.polarity == 'exclude'
    assert t.match == {'typology_primary': ['Museum'], 'program': ['Museum']}
    assert tag_io.rebuild_tag(t.to_dict()) == recognizer.make_tag(
        'use', 'Museum', 'exclude', kind='typology')
    (program,) = run('x', program_out='Museum').tags
    assert tag_io.rebuild_tag(program.to_dict()).match == t.match
    (housing,) = run('x', program_out='Housing').tags
    assert housing.match == {'program': ['Housing']}
    (single,) = run('x', typology_out='Library', program_out='Public').tags
    assert single.match == {'typology_primary': ['Library']}


def test_use_exclusion_never_cancels_the_wanted_use():
    (t,) = run('x', program='Housing', program_out='Housing').tags
    assert (t.value, t.polarity) == ('Housing', 'want')
    (t,) = run('x', program='Museum', typology_out='Museum').tags
    assert t.polarity == 'want'
    res = run('x', program='Housing', typology_out='Apartment')
    assert [(t.value, t.polarity) for t in res.tags] == [('Housing', 'want'), ('Apartment', 'exclude')]


def test_excluded_era_and_numeric_range():
    res = run('x', era_historic='excluded', era_recent='wanted')
    assert sorted((t.polarity, t.value[1] or 0) for t in res.tags) == [
        ('exclude', 1899), ('want', 0)]
    (t,) = run('2010년대', era_historic='excluded').tags
    assert (t.value, t.polarity) == ((2010, 2019), 'want')
    (t,) = dict_run('2000년 이전 건물은 빼고').tags
    assert (t.value, t.polarity) == ((None, 2000), 'exclude')


def test_warm_and_industrial_merge_per_polarity():
    res = run('x', mood_Warm='excluded', color_Warm='excluded',
              style_Industrial='excluded', mood_Industrial='excluded')
    assert [(t.axis, t.value, t.polarity) for t in res.tags] == [
        ('atmosphere', 'Warm', 'exclude'), ('style', 'Industrial', 'exclude')]


def test_region_countries_cover_the_country_vocab():
    assert set(vocab.REGION_COUNTRIES) == set(vocab.REGION)
    listed = {c for names in vocab.REGION_COUNTRIES.values() for c in names}
    assert listed <= set(vocab.COUNTRY)
    assert set(vocab.COUNTRY) - listed <= {'Antarctica'}


def test_region_tag_matches_every_raw_spelling():
    tag = recognizer.make_tag('region', 'Middle East')
    assert {'Turkey', 'Türkiye', 'Egypt'} <= set(tag.match['location_country'])
    assert tag_io.rebuild_tag(tag.to_dict()) == tag


def test_new_keywords():
    assert ('element', 'Courtyard') in by_axis(dict_run('마당 있는 집'))
    assert ('atmosphere', 'Monumental') in by_axis(dict_run('상징적인 건물'))
    assert ('region', 'Latin America') in by_axis(dict_run('남미 건축'))
    assert [t.value for t in dict_run('남아프리카공화국').tags] == ['South Africa']


@pytest.mark.parametrize('text,axis,value', [
    ('콘크리트 건물을 제외한', 'material', 'concrete'),
    ('일본 건축은 빼고', 'country', 'Japan'),
    ('콘크리트로 된 건물은 말고', 'material', 'concrete'),
    ('모던하지 않은', 'style', 'Modernist'),
    ('콘크리트가 없는', 'material', 'concrete'),
    ('유럽은 제외', 'region', 'Europe'),
])
def test_dictionary_exclusion_past_a_short_noun(text, axis, value):
    assert [(t.axis, t.value, t.polarity) for t in dict_run(text).tags] == [(axis, value, 'exclude')]


def test_dictionary_concrete_excluded_cozy_housing():
    tags = by_axis(dict_run('콘크리트 건물을 제외한 아늑한 주거'))
    assert tags[('material', 'concrete')].polarity == 'exclude'
    assert tags[('atmosphere', 'Intimate')].polarity == 'want'
    assert tags[('use', 'Housing')].polarity == 'want'


def test_dictionary_negation_does_not_cross_punctuation_or_keywords():
    tags = by_axis(dict_run('벽돌 건물, 일본은 빼고'))
    assert tags[('material', 'brick')].polarity == 'want'
    assert tags[('country', 'Japan')].polarity == 'exclude'
    tags = by_axis(dict_run('콘크리트 주택 말고 벽돌'))
    assert tags[('material', 'concrete')].polarity == 'want'
    assert tags[('material', 'brick')].polarity == 'want'


def test_dictionary_region_wanted_country_excluded():
    tags = by_axis(dict_run('아시아 건축, 일본은 빼고'))
    assert tags[('region', 'Asia')].polarity == 'want'
    assert tags[('country', 'Japan')].polarity == 'exclude'


def test_no_prev_questions_generated():
    assert not [qid for qid in build_questions() if qid.startswith('prev_')]


# -- dictionary fallback --------------------------------------------------------
def dict_run(text):
    with mock.patch(CALL, side_effect=JevUnavailable('down')):
        return recognize_tags(text)


def test_dictionary_source_and_basic_tags():
    res = dict_run('일본의 미술관')
    assert res.source == 'dictionary'
    tags = by_axis(res)
    assert ('country', 'Japan') in tags
    assert ('use', 'Museum') in tags


def test_dictionary_brick_does_not_also_match_stone():
    res = dict_run('벽돌로 지은 주택')
    mats = [t.value for t in res.tags if t.axis == 'material']
    assert mats == ['brick']


def test_dictionary_drop_negation_yields_no_tag():
    res = dict_run('일본일 필요는 없는 것 같아')
    assert res.tags == []


def test_dictionary_exclude_negation():
    res = dict_run('벽돌은 아니고')
    (t,) = res.tags
    assert (t.axis, t.value, t.polarity) == ('material', 'brick', 'exclude')


def test_dictionary_english_negation():
    (t,) = dict_run('not brick please').tags
    assert (t.value, t.polarity) == ('brick', 'exclude')


def test_dictionary_year_and_use_merge():
    res = dict_run('2010년대 도서관')
    tags = by_axis(res)
    assert tags[('year', (2010, 2019))]
    (use,) = [t for t in res.tags if t.axis == 'use']
    assert use.value == 'Library'


# -- Tag serialisation ----------------------------------------------------------
def test_tag_round_trip():
    tags = [
        recognizer.make_tag('country', 'Turkey', prob=0.8),
        recognizer.make_tag('year', (2010, 2019)),
        recognizer.make_tag('year', (None, 1899)),
        recognizer.make_tag('material', 'wood', 'exclude'),
        recognizer.make_tag('element', 'Courtyard'),
        recognizer.make_tag('use', 'Library', kind='typology'),
    ]
    import json
    for t in tags:
        again = Tag.from_dict(json.loads(json.dumps(t.to_dict())))
        assert again == t


# -- normalization --------------------------------------------------------------
def test_country_aliases():
    assert 'Türkiye' in raw_country_values('Turkey')
    assert raw_country_values('Turkey')[0] == 'Turkey'
    assert raw_country_values('Chile') == ['Chile']
    assert 'Tabriz' in raw_country_values('Iran')


def test_material_groups():
    assert 'timber' in raw_material_values('wood')
    assert 'textile' not in raw_material_values('tile')
    assert 'textile' in raw_material_values('fabric')
    assert MATERIAL_GROUP_MAP['polycarbonate'] == 'plastic'
    assert 'water' not in MATERIAL_GROUP_MAP and 'vegetation' not in MATERIAL_GROUP_MAP


# -- jev_client -----------------------------------------------------------------
@override_settings(TYPESAFE_API_KEY='')
def test_client_missing_key():
    with pytest.raises(JevUnavailable):
        jev_client.call_jev('s', {})


@override_settings(TYPESAFE_API_KEY='k', JEV_API_URL='http://x', JEV_TIMEOUT_SECONDS=1.0)
def test_client_failure_modes():
    with mock.patch.object(jev_client.requests, 'post', side_effect=requests.Timeout()):
        with pytest.raises(JevUnavailable):
            jev_client.call_jev('s', {})
    with mock.patch.object(jev_client.requests, 'post', side_effect=requests.ConnectionError()):
        with pytest.raises(JevUnavailable):
            jev_client.call_jev('s', {})
    resp = mock.Mock(status_code=500)
    with mock.patch.object(jev_client.requests, 'post', return_value=resp):
        with pytest.raises(JevUnavailable):
            jev_client.call_jev('s', {})
    resp = mock.Mock(status_code=200)
    resp.json.side_effect = ValueError('bad')
    with mock.patch.object(jev_client.requests, 'post', return_value=resp):
        with pytest.raises(JevUnavailable):
            jev_client.call_jev('s', {})


@override_settings(TYPESAFE_API_KEY='k', JEV_API_URL='http://x', JEV_TIMEOUT_SECONDS=1.5,
                   JEV_MODEL='jev-latest')
def test_client_success_sends_bearer_and_timeout():
    resp = mock.Mock(status_code=200)
    resp.json.return_value = {'answers': {'a': {'choice': 'none'}}}
    with mock.patch.object(jev_client.requests, 'post', return_value=resp) as post:
        out = jev_client.call_jev('state', {'a': {}})
    assert out == {'a': {'choice': 'none'}}
    kwargs = post.call_args.kwargs
    assert kwargs['headers']['Authorization'] == 'Bearer k'
    assert kwargs['timeout'] == 1.5
    assert kwargs['json']['model'] == 'jev-latest'


@override_settings(TYPESAFE_API_KEY='')
def test_recognize_without_key_falls_back_to_dictionary():
    res = recognize_tags('벽돌 주택')
    assert res.source == 'dictionary'


# -- prompt-text guards ---------------------------------------------------------
def test_era_instruction_separates_style_words():
    q = build_questions()['era_modern_20th']
    assert 'STYLE' in q['instructions'] and '모던' in q['instructions']
    assert 'answer not_mentioned' in q['instructions']
    assert 'NOT the style words' in q['instructions']


def test_three_way_questions_and_style_note():
    q = build_questions()
    for qid in ('style_Minimalist', 'mood_Serene', 'color_Dark', 'era_recent', 'region_Asia',
                'mat_wood', 'el_courtyard'):
        assert set(q[qid]['criteria']) == {'wanted', 'excluded', 'not_mentioned'}
    assert 'Modernist only' in q['style_Contemporary']['instructions']
    assert '마당 = Courtyard only' in q['el_courtyard']['instructions']


def test_element_and_material_questions_are_strict():
    q = build_questions()
    for qid in ('el_courtyard', 'el_garden', 'el_atrium', 'mat_wood'):
        ins = q[qid]['instructions']
        assert 'THIS exact item' in ins
    assert '중정 = Courtyard only' in q['el_garden']['instructions']


def test_typology_instruction_rejects_generic_words():
    q = build_questions()['typology']
    assert '주거' in q['instructions'] and 'answered none' in q['instructions']
    assert 'NOT generic' in q['criteria']['House']
    assert 'NOT plain' in q['criteria']['Housing']


def test_question_ids_unchanged():
    ids = set(build_questions())
    assert {'program', 'typology', 'country', 'program_out', 'typology_out', 'country_out',
            'built', 'mat_wood', 'el_courtyard', 'style_Brutalist', 'mood_Warm', 'color_Warm',
            'era_historic', 'region_North America'} <= ids
    assert len(ids) == 74


# -- dictionary: bare adjective stems -------------------------------------------
@pytest.mark.parametrize('text,axis,value', [
    ('따뜻한 나무 도서관', 'atmosphere', 'Warm'),
    ('따뜻 한 느낌', 'atmosphere', 'Warm'),
    ('차분한 미술관', 'atmosphere', 'Serene'),
    ('고요한 공간', 'atmosphere', 'Serene'),
    ('모던한 미술관', 'style', 'Modernist'),
])
def test_dictionary_bare_adjectives(text, axis, value):
    assert (axis, value) in by_axis(dict_run(text))


def test_dictionary_modern_is_not_era():
    assert not [t for t in dict_run('모던한 미술관').tags if t.axis == 'year']


def test_dictionary_plain_housing_is_program():
    (use,) = [t for t in dict_run('벽돌로 지은 주거').tags if t.axis == 'use']
    assert use.match == {'program': ['Housing']}


# -- exclusion review fixes ----------------------------------------------------
def excluded(tags):
    return {t.value for t in tags if t.polarity == 'exclude'}


def test_typology_programs_map_is_valid():
    assert set(vocab.TYPOLOGY_PROGRAMS) <= set(vocab.TYPOLOGY)
    assert {p for ps in vocab.TYPOLOGY_PROGRAMS.values() for p in ps} <= set(vocab.PROGRAM)


def test_program_exclusion_kept_unless_it_echoes_a_type():
    assert excluded(run('x', typology_out='Museum', program_out='Office').tags) == {'Museum', 'Office'}
    assert excluded(run('x', typology_out='Library', program_out='Public').tags) == {'Library'}
    res = run('창고는 빼고 공장', typology='Industrial', typology_out='Warehouse',
              program_out='Infrastructure')
    assert excluded(res.tags) == {'Warehouse'}
    res = run('주거 중 아파트 빼고', program='Housing', typology_out='Apartment')
    assert [(t.value, t.polarity) for t in res.tags] == [('Housing', 'want'), ('Apartment', 'exclude')]
    assert excluded(dict_run('도서관 빼고').tags) == {'Library'}


def test_out_questions_take_every_probable_option():
    tags = jev_probs(typology_out=('Museum', {'Museum': 0.6, 'Library': 0.35, 'Hotel': 0.02}))
    assert excluded(tags) == {'Museum', 'Library'}
    tags = jev_probs(program_out=('Office', {'Office': 0.5, 'Sports': 0.4}))
    assert excluded(tags) == {'Office', 'Sports'}
    assert jev_probs(typology_out=('none', {'none': 0.6, 'Museum': 0.4})) == []


@pytest.mark.parametrize('qid,value', [
    ('typology_out', 'Museum'), ('program_out', 'Office'), ('country_out', 'Japan'),
])
def test_unsure_out_answer_is_ignored(qid, value):
    assert jev_probs(**{qid: (value, {value: 0.6, 'none': 0.4})}) == []


@pytest.mark.parametrize('text,years,polarity', [
    ('2000년 이전은 빼고 2010년대', (2010, 2019), 'want'),
    ('2010년대는 빼고', (2010, 2019), 'exclude'),
])
def test_year_polarity_comes_from_the_parsed_span(text, years, polarity):
    (t,) = [t for t in dict_run(text).tags if t.axis == 'year']
    assert (t.value, t.polarity) == (years, polarity)


@pytest.mark.parametrize('text,value', [
    ('노출 콘크리트가 빼어난 건물', 'concrete'), ('벽돌이 빼곡한 주택', 'brick'),
])
def test_dictionary_pae_words_that_are_not_negations(text, value):
    assert by_axis(dict_run(text))[('material', value)].polarity == 'want'


@pytest.mark.parametrize('text', ['벽돌 빼고', '벽돌 빼줘', '벽돌은 빼 주세요', '벽돌 뺀 건물'])
def test_dictionary_pae_negations(text):
    assert excluded(dict_run(text).tags) == {'brick'}


@pytest.mark.parametrize('text,values', [
    ('아파트랑 오피스는 빼고', {'Apartment', 'Office'}),
    ('미술관이랑 사무실은 빼고', {'Museum', 'Office'}),
    ('벽돌과 나무 및 유리는 제외', {'brick', 'wood', 'glass'}),
    ('not brick or wood', {'brick', 'wood'}),
    ('no brick nor a courtyard', {'brick', 'Courtyard'}),
])
def test_dictionary_exclusion_spreads_over_a_list(text, values):
    tags = dict_run(text).tags
    assert excluded(tags) == values and len(tags) == len(values)
