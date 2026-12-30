"""
report_text.py -- persona report text (Gemini) grounded in swipe facts.

Sprint 4 §8: generate_persona_report.

Cross-module symbol access uses the late-bound package reference (_svc) so that
mock.patch('apps.recommendation.services.X') continues to work in tests.
"""
import json
import logging
from collections import Counter

from django.conf import settings
from google.genai import types

from ._pattern_text import (
    build_fallback_paragraph,
    numbers_allowed,
)
from ._report_prompts import build_persona_prompt
from .taste_facts import AXES as _TASTE_AXES
from .taste_facts import compute_taste_facts, extract_axis_values

logger = logging.getLogger('apps.recommendation')


_REPORT_TEXT_FIELDS = ('persona_type', 'one_liner', 'pattern_paragraph', 'description')


def _extract_lang_block(raw, lang_key):
    """Return a normalised {persona_type, one_liner, pattern_paragraph,
    description} dict from raw[lang_key], or None if that key is absent / not
    a dict / missing any required field entirely (a dict present but missing
    one field still counts -- missing fields default to '')."""
    block = raw.get(lang_key) if isinstance(raw, dict) else None
    if not isinstance(block, dict):
        return None
    return {field: block.get(field, '') for field in _REPORT_TEXT_FIELDS}


def _fetch_taste_rows(building_ids, embedding_ids=None):
    """Fetch the taste-axis attributes of `building_ids` (publishable-gated) in
    one query on the buildings connection. Returns a list of row dicts.

    `embedding_ids` (optional, subset of building_ids): additionally return
    `embedding_text` (embedding::text) for just those ids (NULL for the rest),
    so the report path can feed compute_axis_scores without a second query.
    """
    from apps.recommendation import services as _svc  # noqa: PLC0415

    if not building_ids:
        return []
    placeholders = ','.join(['%s'] * len(building_ids))
    params = list(building_ids)
    emb_select = ''
    embedding_ids = list(embedding_ids or [])
    if embedding_ids:
        emb_select = ', CASE WHEN canonical_bld_id = ANY(%s) THEN embedding::text END AS embedding_text'
        params = [embedding_ids] + params
    with _svc.connection.cursor() as cur:
        cur.execute(
            f'SELECT canonical_bld_id, program, style, atmosphere, color_tone,'
            f' material_visual, typology_primary, typology_tags, architectural_elements,'
            f' project_year, location_country, architect_names, architects_text,'
            f' visual_description{emb_select}'
            f' FROM canonical_v2_buildings'
            f' WHERE canonical_bld_id IN ({placeholders}) AND is_publishable = true',
            params,
        )
        return _svc._dictfetchall(cur)


def _gather_taste_facts(liked_building_ids, disliked_building_ids, embedding_sink):
    """Step 1: fetch the taste rows and compute the taste facts.

    Returns (rows_by_id, taste_facts), or None when no building row is found.
    Fills `embedding_sink` (if given) with the liked buildings' embeddings.
    """
    # Fetch attributes of liked+disliked buildings (publishable-gated) in one
    # query -- taste_facts needs BOTH sides to compute shown-set ratios.
    all_ids = list(dict.fromkeys(liked_building_ids + disliked_building_ids))
    rows = _fetch_taste_rows(
        all_ids, embedding_ids=liked_building_ids if embedding_sink is not None else None,
    )

    if not rows:
        return None

    if embedding_sink is not None:
        # Hand the liked buildings' embeddings (same ids, same publishable gate
        # as compute_axis_scores' own query) to the caller; keep them out of the
        # taste rows.
        for r in rows:
            emb = r.pop('embedding_text', None)
            if emb is not None and r.get('canonical_bld_id'):
                embedding_sink[r['canonical_bld_id']] = emb

    rows_by_id = {r['canonical_bld_id']: r for r in rows if r.get('canonical_bld_id')}

    taste_facts = compute_taste_facts(
        rows_by_id, liked_building_ids, disliked_building_ids, settings.RECOMMENDATION,
    )
    return rows_by_id, taste_facts


def _build_llm_payload(lang, liked_building_ids, rows_by_id, taste_facts):
    """Step 2: build the model's user payload (facts, tag frequencies, excerpts)."""
    facts = taste_facts.get('facts', [])
    tier = taste_facts.get('tier', 'none')
    # 'facts' = like/dislike facts (strict or relaxed), 'composition' = liked-only
    # counts, 'interpretive' = no grounded fact -> number-free paragraph from tags.
    pattern_mode = {
        'strict': 'facts', 'relaxed': 'facts', 'composition': 'composition',
    }.get(tier, 'interpretive')

    # Liked-only tag frequencies (for the interpretive `description` paragraph
    # -- NOT the shown-vs-not-shown ratio math that drives `pattern_paragraph`,
    # which comes from `facts` above). Reuses taste_facts.extract_axis_values
    # so counting stays axis-for-axis consistent with the fact math.
    liked_id_set = set(liked_building_ids)
    liked_tag_frequencies = {}
    for axis in _TASTE_AXES:
        counter = Counter()
        for bid in liked_id_set:
            row = rows_by_id.get(bid)
            if not row:
                continue
            for value in extract_axis_values(row, axis):
                counter[value] += 1
        if counter:
            liked_tag_frequencies[axis] = dict(counter.most_common(10))

    # Up to 5 liked visual_description excerpts, truncated to ~300 chars each.
    liked_visual_excerpts = []
    for bid in liked_building_ids:
        row = rows_by_id.get(bid)
        vd = (row or {}).get('visual_description')
        if vd:
            liked_visual_excerpts.append(vd[:300])
        if len(liked_visual_excerpts) >= 5:
            break

    payload = {
        'language': lang,
        'liked_count': len(liked_id_set),
        'pattern_mode': pattern_mode,
        'facts': [
            {k: v for k, v in fact.items() if k != 'building_ids'}
            for fact in facts
        ],
        'liked_tag_frequencies': liked_tag_frequencies,
        'liked_visual_description_excerpts': liked_visual_excerpts,
    }
    return payload


def _call_persona_model(payload, lang):
    """Step 3: call Gemini and read the ko/en blocks.

    Returns (raw, ko_block, en_block); one of the two blocks may be None.
    Raises ValueError / RuntimeError after emitting a 'failure' event.
    """
    from apps.recommendation import services as _svc  # noqa: PLC0415

    contents = json.dumps(payload, ensure_ascii=False)

    try:
        # USER DECISION 2026-08-05: persona text stays Gemini even when the
        # parse/board text provider is switched to openai (B pick).
        client = _svc._get_gemini_client()

        response = _svc.generate_content_with_fallback(
            client,
            provider='gemini',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=build_persona_prompt(lang),
                response_mime_type='application/json',
                temperature=0.7,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        raw = json.loads(response.text)
    except json.JSONDecodeError as e:
        logger.error('generate_persona_report JSON decode error: %s', e)
        _svc.event_log.emit_event(
            'failure',
            session=None,
            user=None,
            failure_type='gemini_parse',
            recovery_path='none',
            error_class='JSONDecodeError',
            error_message=str(e)[:200],
        )
        raise ValueError('Gemini returned an invalid response format. Please try again.')
    except Exception as e:
        logger.error('generate_persona_report failed after retries: %s: %s', type(e).__name__, e)
        _svc.event_log.emit_event(
            'failure',
            session=None,
            user=None,
            failure_type='gemini_parse',
            recovery_path='none',
            error_class=type(e).__name__,
            error_message=str(e)[:200],
        )
        raise RuntimeError(f'Persona report generation failed: {type(e).__name__}. Please try again later.')

    # FULL-REPORT-BILINGUAL: raw is expected to be {"ko": {...4 fields}, "en":
    # {...4 fields}, "dominant_programs": [...], ...}. Older model output (or
    # a model that ignored the ko/en instruction) may instead be the flat
    # pre-BACK-LLM-5-bilingual shape (the 4 text fields directly at the top
    # level) -- treat that as the single `lang` the caller requested.
    ko_block = _extract_lang_block(raw, 'ko')
    en_block = _extract_lang_block(raw, 'en')

    if ko_block is None and en_block is None:
        flat_block = (
            {field: raw.get(field, '') for field in _REPORT_TEXT_FIELDS}
            if isinstance(raw, dict) else {field: '' for field in _REPORT_TEXT_FIELDS}
        )
        if lang == 'en':
            en_block = flat_block
        else:
            ko_block = flat_block
    return raw, ko_block, en_block


def _assemble_report(raw, ko_block, en_block, lang, payload, taste_facts):
    """Step 4: fill blank blocks / fallback paragraph and assemble the report."""
    facts = taste_facts.get('facts', [])
    tier = taste_facts.get('tier', 'none')
    pattern_mode = payload['pattern_mode']
    liked_tag_frequencies = payload['liked_tag_frequencies']

    if ko_block is None:
        logger.warning(
            'generate_persona_report: ko block missing/malformed in Gemini output; filling from en',
        )
        ko_block = dict(en_block)
    elif en_block is None:
        logger.warning(
            'generate_persona_report: en block missing/malformed in Gemini output; filling from ko',
        )
        en_block = dict(ko_block)

    chosen = ko_block if lang == 'ko' else en_block
    report = {
        'persona_type': chosen['persona_type'],
        'one_liner': chosen['one_liner'],
        'pattern_paragraph': chosen['pattern_paragraph'],
        'description': chosen['description'],
        'dominant_programs': (raw.get('dominant_programs') or []) if isinstance(raw, dict) else [],
        'dominant_styles': (raw.get('dominant_styles') or []) if isinstance(raw, dict) else [],
        'dominant_materials': (raw.get('dominant_materials') or []) if isinstance(raw, dict) else [],
        'i18n': {'ko': ko_block, 'en': en_block},
    }

    # 2026-10-25 product decision: pattern_paragraph is ALWAYS present. Every
    # number must come from real data, so LLM text is guarded and blanks are
    # filled deterministically (see _pattern_text.py).
    pattern_source = {'strict': 'facts', 'relaxed': 'relaxed', 'composition': 'composition'}.get(
        tier, 'interpretive',
    )
    used_fallback = False
    for key in ('ko', 'en'):
        block = report['i18n'][key]
        text = (block.get('pattern_paragraph') or '').strip()
        if text and not numbers_allowed(text, facts, pattern_mode):
            logger.warning(
                'generate_persona_report: %s pattern_paragraph has ungrounded numbers (mode=%s); using fallback',
                key, pattern_mode,
            )
            text = ''
        if not text:
            text, kind = build_fallback_paragraph(facts, liked_tag_frequencies, key)
            used_fallback = True
            logger.warning(
                'generate_persona_report: blank/rejected %s pattern_paragraph; deterministic fallback (%s)',
                key, kind,
            )
        block['pattern_paragraph'] = text
    if used_fallback:
        pattern_source = 'fallback'
    report['pattern_paragraph'] = report['i18n'][lang]['pattern_paragraph']
    report['pattern_source'] = pattern_source
    # Backend-computed, not LLM. Not rendered directly by the frontend
    # (BACK-LLM-5 spec: "화면에는 표시하지 않습니다") -- but IS persisted on
    # project.final_report. The report is OWNER-ONLY: non-owners get
    # final_report/analysis_report/axis_scores nulled (report_stale False) from
    # ProjectSerializer, and /recommendations/ is owner-only. The owner still
    # receives it, and serializers.py's `disliked_ids` invariant (never exposed
    # to ANY caller, owner included) therefore applies here:
    # a dislike fact's `building_ids` are disliked
    # canonical_bld_ids, so they must be stripped before attaching. A like
    # fact's `building_ids` are liked ids, already exposed via the
    # `liked_ids` field on the same serializer, so those are kept (useful
    # for future audit/debug UIs without re-deriving them).
    report['taste_facts'] = {
        'summary': taste_facts['summary'],
        'tier': tier,
        'facts': [
            fact if fact.get('polarity') in ('like', 'composition')
            else {k: v for k, v in fact.items() if k != 'building_ids'}
            for fact in facts
        ],
    }
    return report


def generate_persona_report(liked_building_ids, disliked_building_ids=None, language='ko',
                            embedding_sink=None):
    """
    Generate an architect persona report from liked (+ optionally disliked)
    canonical_bld_ids. BACK-LLM-5: taste text is grounded in deterministic
    swipe facts (taste_facts.compute_taste_facts) rather than left to the LLM
    to infer unconstrained -- the model phrases/interprets facts it is handed,
    it does not invent them.

    FULL-REPORT-BILINGUAL (2026-09-27): ONE Gemini call now returns BOTH a
    Korean and an English version of the human-readable fields (see
    _report_prompts.build_persona_prompt). Both are stored under
    report['i18n']['ko'] / ['en'] (4 text fields each) so the frontend can
    switch UI language instantly without another API call. The top-level
    persona_type/one_liner/pattern_paragraph/description keys are ALSO kept,
    set to the `language`-matching version (fallback 'ko'), for backward
    compatibility with existing consumers (SaveBoardModal default name,
    generate_persona_image, share text, older frontend builds) that only
    ever read the flat top-level fields.

    Backward compatible: callers passing only `liked_building_ids` (the
    pre-BACK-LLM-5 call shape) still work -- disliked_building_ids defaults to
    none and language defaults to 'ko'.

    Returns a dict with persona fields (+ `taste_facts`, backend-attached, see
    below) on success. Raises an exception with a descriptive message on
    failure (caller handles response). Returns None only if no building data
    is found for the given ids.

    Args:
        liked_building_ids:    list[str] canonical_bld_id.
        disliked_building_ids: list[str] canonical_bld_id, or None.
        language:               'ko' or 'en' (UserProfile.language); used to
            pick which language populates the top-level (non-i18n) fields.
            Default 'ko'.
    """
    liked_building_ids = list(liked_building_ids or [])
    disliked_building_ids = list(disliked_building_ids or [])

    if not liked_building_ids:
        return None

    lang = language if language in ('ko', 'en') else 'ko'

    gathered = _gather_taste_facts(liked_building_ids, disliked_building_ids, embedding_sink)
    if gathered is None:
        return None
    rows_by_id, taste_facts = gathered

    payload = _build_llm_payload(lang, liked_building_ids, rows_by_id, taste_facts)
    raw, ko_block, en_block = _call_persona_model(payload, lang)
    return _assemble_report(raw, ko_block, en_block, lang, payload, taste_facts)
