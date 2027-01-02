"""
The persona report's pattern_paragraph: the switch and what the report code calls.

facts.py   counts the swipe facts
text.py    model-request fields, numeric guard, fallback sentences
prompt.py  prompt text
"""
from . import prompt
from .facts import compute_taste_facts
from .text import fill_paragraph, request_fields

# OFF (issue #691): the report has no pattern_paragraph. The swipes are not
# counted (no report['taste_facts'], disliked buildings are not fetched), the
# prompt does not ask for a paragraph, the model request carries no
# facts/pattern_mode, and no guard or fallback runs ('' is stored,
# pattern_source 'off'). The frontend has its own switch in
# frontend/src/components/PatternParagraph.tsx.
PATTERN_PARAGRAPH_ENABLED = False


def prompt_slots(off_slots):
    """The prompt's slot texts; `off_slots` is the wording without the paragraph."""
    return prompt.PROMPT_SLOTS if PATTERN_PARAGRAPH_ENABLED else off_slots


def ids_to_fetch(liked_ids, disliked_ids):
    """Disliked buildings are needed only for the counting."""
    if not PATTERN_PARAGRAPH_ENABLED:
        return list(dict.fromkeys(liked_ids))
    return list(dict.fromkeys(liked_ids + disliked_ids))


def count_taste_facts(rows_by_id, liked_ids, disliked_ids, rc):
    """The counted swipe facts, or None while switched off."""
    if not PATTERN_PARAGRAPH_ENABLED:
        return None
    return compute_taste_facts(rows_by_id, liked_ids, disliked_ids, rc)


def payload_fields(taste_facts):
    """The paragraph's part of the model request; {} while switched off."""
    if not PATTERN_PARAGRAPH_ENABLED:
        return {}
    return request_fields(taste_facts)


def apply_to_report(report, lang, taste_facts, liked_tag_frequencies):
    """Set the paragraph keys and, while ON, report['taste_facts']."""
    if not PATTERN_PARAGRAPH_ENABLED:
        for key in ('ko', 'en'):
            report['i18n'][key]['pattern_paragraph'] = ''
        report['pattern_paragraph'] = ''
        report['pattern_source'] = 'off'
        return
    fill_paragraph(report, lang, taste_facts, liked_tag_frequencies)
    report['taste_facts'] = _stored_facts(taste_facts)


def _stored_facts(taste_facts):
    """What is persisted as report['taste_facts']."""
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
    return {
        'summary': taste_facts['summary'],
        'tier': taste_facts.get('tier', 'none'),
        'facts': [
            fact if fact.get('polarity') in ('like', 'composition')
            else {k: v for k, v in fact.items() if k != 'building_ids'}
            for fact in taste_facts.get('facts', [])
        ],
    }
