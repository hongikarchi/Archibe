"""
_report_prompts.py -- BACK-LLM-5: sole home of persona-report WORDING rules.

Edit HERE (not report_text.py) when the report's tone, sentence structure,
examples, or forbidden phrases need to change. Numeric thresholds that decide
WHICH facts even reach the model live in settings.RECOMMENDATION
(report_fact_* / report_dislike_* -- see pattern_paragraph/facts.py); this file only
controls HOW the model writes about facts it is handed. Human-facing rule
summary lives in docs/report-writing.md (kept in sync manually).

FULL-REPORT-BILINGUAL (2026-09-27): the model now returns BOTH Korean and
English versions of the human-readable fields in ONE call, so the frontend
can switch UI language instantly without another Gemini round-trip. ko and en
must convey the SAME persona / facts / interpretation -- en is a faithful
translation-equivalent of ko, never an independently-generated analysis.

build_persona_prompt() returns the Gemini `system_instruction` string
consumed by report_text.generate_persona_report(). The caller supplies
pattern_paragraph/facts.compute_taste_facts() output as user content (JSON) -- the model
INTERPRETS and PHRASES those facts, it does not invent them. `language` is
accepted (and ignored) for backward compatibility with existing call sites /
tests that still pass one -- the prompt always requests both languages now.

The pattern_paragraph's wording lives in pattern_paragraph/prompt.py and is
switched off in that package (issue #691).
"""
from . import pattern_paragraph

# Kept verbatim from the pre-BACK-LLM-5 _PERSONA_PROMPT -- the
# enum vocabulary dominant_programs must be drawn from.
PROGRAM_ENUM = (
    'Housing, Office, Museum, Education, Religion, Sports, Transport, '
    'Hospitality, Healthcare, Public, Mixed Use, Landscape, Infrastructure, Other'
)

# Worked example (required by the BACK-LLM-5 spec), shown in BOTH languages side
# by side so the model can see what "faithful equivalent, not a different
# analysis" means in practice. This is its description half; the paragraph half
# comes from pattern_paragraph/prompt.py.
_EXAMPLE_DESCRIPTION = (
    '  ko.description: "차갑고 단단한 재료를 절제된 형태로 쓴 건물에 눈이 가는 편이에요. 빛과 그림자의 대비가 뚜렷한 분위기를 선호하시는 것 같고, 장식 없이 구조가 그대로 드러나는 공간을 편안하게 느끼시는 편이에요."\n'
    '  en.description: "You tend to be drawn to buildings that use cold, solid materials in a restrained form. You seem to favour a mood with sharp contrast between light and shadow, and tend to feel comfortable in spaces where the structure is left exposed without ornament."\n'
)

# What fills the prompt's slots while the pattern paragraph is switched off
# (pattern_paragraph.PATTERN_PARAGRAPH_ENABLED); ON text: pattern_paragraph/prompt.py.
_PARAGRAPH_OFF_SLOTS = {
    'intro': """You are an architectural taste analyst. You are given, as user
content, a JSON object about buildings a user liked during one swipe session:
liked-only tag frequencies and a few visual_description excerpts from those
buildings. Turn that into a short persona report, written in BOTH Korean and
English.""",
    'json_ko': '',
    'json_en': '',
    'critical': """CRITICAL: `ko` and `en` MUST convey the SAME persona and the SAME
interpretation -- `en` is a faithful equivalent of `ko`, NOT an
independently-generated or differently-emphasised analysis. Reason about the
input ONCE, then express that single conclusion in both languages. A reader
switching the UI language must recognise the exact same taste profile, just
worded in a different language.""",
    'pattern_section': '',
    'description_countable': """- Interpretation is allowed and expected (e.g. inferring a preference for a
  particular quality of light/shadow, human scale, materiality, spatial
  mood) -- but do not assert a COUNTABLE fact (never write "N배 자주 고르셨어요"
  style claims).""",
    'ko_heading': """### Korean (`ko.description`)""",
    'en_heading': """### English (`en.description`)""",
    'forbidden_comparison': """- Any comparison with other buildings or other users -- especially "다른
  사용자보다" / "than other users".""",
    'example_head': """Structure example (reference only for STRUCTURE + ko<->en equivalence -- do not copy this text verbatim, write about the input you were actually given):
""",
    'example_paragraph': '',
    'example_note': """  (Note how ko and en above state the exact same interpretation -- only the
  language differs.)
""",
}

_BASE_PROMPT = """{intro}

Return ONLY valid JSON (no markdown fences, no preamble) with exactly this
shape:
{{
  "ko": {{
{json_ko}    "description": "see rules below -- interpretive, in Korean"
  }},
  "en": {{
{json_en}    "description": "the SAME interpretation as ko.description, in English"
  }},
  "dominant_programs": ["from the enum below"],
  "dominant_styles": ["2-3 style words, English"],
  "dominant_materials": ["2-3 material words, English"]
}}

{critical}

{pattern_section}## description  (interpretive -- may READ BETWEEN THE LINES, may NOT invent facts)
Write this once conceptually, then produce a Korean version (`ko.description`)
and an English version (`en.description`) that state the exact same
interpretation.
- ONE paragraph per language, roughly 300 Korean characters (or equivalent
  English length), interpreting the user's taste from
  `liked_tag_frequencies` and the `liked_visual_description_excerpts`.
{description_countable}
- Soft, hedged tone throughout: "~한 편이에요", "~인 것 같아요" (Korean) /
  "tends to", "seems to" (English) -- never a flat, absolute claim.
- Write it even when there are very few liked buildings -- do not skip or
  apologise for a small sample.

## Terminology (per language)
{ko_heading}
Write in 해요체 (polite conversational -- "~해요", "~한 편이에요"), never
반말 or formal 문어체. Architecture jargon uses Hangul phonetic
transliteration (e.g. 캔틸레버, 브루탈리즘, 파사드), country names in Korean
(e.g. 일본, 스위스), but architect names stay in their ORIGINAL Latin/English
spelling (e.g. "Tadao Ando", never transliterated to 안도 타다오).

{en_heading}
Write in a warm conversational tone (equivalent register to Korean 해요체 --
polite, not clinical, not poetic). Standard English architecture vocabulary;
architect names in their original spelling.

## dominant_programs / dominant_styles / dominant_materials
Single top-level arrays (NOT per-language, NOT nested under ko/en) -- always
English regardless of report language, since they are data
fields, not reader text. dominant_programs values MUST come from this exact 14-value enum:
{program_enum}

{example}

## Forbidden (in ANY language)
{forbidden_comparison}
- Superlative claims ("가장 세련된", "the most refined", "best-ever").
- Judgments about the user's personality or life choices.
- Disparaging remarks about any architect or building.
- Inventing a tag, material, style, or building not present in the input.
"""


def build_persona_prompt(language='ko'):
    """Return the Gemini system_instruction for persona report generation.

    FULL-REPORT-BILINGUAL: the prompt always asks for BOTH ko and en text in
    one call now, so `language` no longer selects which language to write --
    kept as an accepted-and-ignored parameter purely so existing call sites
    and tests that pass a language positionally/by-keyword keep working.
    """
    slots = pattern_paragraph.prompt_slots(_PARAGRAPH_OFF_SLOTS)
    example = (
        slots['example_head'] + slots['example_paragraph']
        + _EXAMPLE_DESCRIPTION + slots['example_note']
    )
    return _BASE_PROMPT.format(program_enum=PROGRAM_ENUM, example=example, **slots)
