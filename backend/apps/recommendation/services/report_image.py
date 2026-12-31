"""
report_image.py -- persona report image.

Gemini-native image generation: generate_persona_image (replaces Imagen 3).

Cross-module symbol access uses the late-bound package reference (_svc) so that
mock.patch('apps.recommendation.services.X') continues to work in tests.
"""
import base64
import logging
import time
from collections import Counter

from django.conf import settings
from google.genai import types

from .report_text import _fetch_taste_rows
from .taste_facts import compute_taste_facts, extract_axis_values

logger = logging.getLogger('apps.recommendation')


def _gen_native(client, prompt):
    """
    Attempt native image generation via the provider selected by
    settings.LLM_IMAGE_PROVIDER (gemini|openai, default gemini). Returns
    (raw_bytes, mime_type, used_model) on success, or (None, None, None) if
    no image part is found or all attempts fail (gemini branch only -- the
    openai branch re-raises instead, see below).

    raw_bytes is the raw image bytes (not base64) in both branches -- the
    openai branch base64-decodes resp.data[0].b64_json before returning.

    BACK-LLM-PROVIDER-2: LLM_IMAGE_PROVIDER is INDEPENDENT of LLM_PROVIDER (the
    text-parse switch) so text/image providers mix freely.

    gemini branch (default): tries settings.GEMINI_IMAGE_MODEL first, then
    settings.GEMINI_IMAGE_MODEL_FALLBACK on NotFound/InvalidArgument. Uses
    _svc._get_gemini_client() (always genai, separate singleton) -- the
    caller-supplied `client` is IGNORED here, exactly as before
    BACK-LLM-PROVIDER-2 (BACK-LLM-PROVIDER-1 behaviour preserved unchanged).

    openai branch: single model (settings.OPENAI_IMAGE_MODEL), NO fallback
    loop -- re-raises on failure. Uses _svc._get_openai_client() (always
    openai, separate singleton from the text-path client). gpt-image models
    always return b64_json (response_format is NOT a valid param for them),
    so the b64_json field is decoded directly; mime is always image/png.
    """
    from apps.recommendation import services as _svc  # noqa: PLC0415

    if settings.LLM_IMAGE_PROVIDER == 'openai':
        client = _svc._get_openai_client()
        resp = _svc._retry_gemini_call(
            client.images.generate,
            timeout=45.0,
            model=settings.OPENAI_IMAGE_MODEL,
            prompt=prompt,
            size='1536x1024',
            quality=settings.OPENAI_IMAGE_QUALITY,
        )
        raw = base64.b64decode(resp.data[0].b64_json)
        return raw, 'image/png', settings.OPENAI_IMAGE_MODEL

    client = _svc._get_gemini_client()

    for model in (settings.GEMINI_IMAGE_MODEL, settings.GEMINI_IMAGE_MODEL_FALLBACK):
        try:
            resp = _svc._retry_gemini_call(
                client.models.generate_content,
                model=model,
                contents=[prompt],
                config=types.GenerateContentConfig(
                    response_modalities=['TEXT', 'IMAGE'],
                    image_config=types.ImageConfig(aspect_ratio='16:9'),
                ),
                timeout=45.0,
            )
            # Empty/safety-filtered response (no candidates or no parts) -> try next model.
            cand = (resp.candidates or [None])[0]
            content = getattr(cand, 'content', None) if cand else None
            parts = getattr(content, 'parts', None) if content else None
            for part in (parts or []):
                idata = getattr(part, 'inline_data', None)
                if idata and getattr(idata, 'data', None):
                    return idata.data, idata.mime_type, model
        except Exception as e:
            if _svc._is_model_unavailable(e):
                logger.warning('image model %s rejected (%s); trying next', model, type(e).__name__)
                continue
            raise
    return None, None, None


def _to_webp(raw):
    """
    Convert raw image bytes to WebP format using Pillow.

    Returns (webp_bytes, 'image/webp') on success, or (raw, None) if Pillow
    fails (caller falls back to the native mime_type).
    """
    try:
        from io import BytesIO

        from PIL import Image
        img = Image.open(BytesIO(raw)).convert('RGB')
        buf = BytesIO()
        img.save(buf, format='WEBP', quality=82, method=6)
        return buf.getvalue(), 'image/webp'
    except Exception as e:
        logger.warning('webp convert failed: %s: %s', type(e).__name__, e)
        return raw, None


_FACTS_IMAGE_DEFAULT_ATMOSPHERE = 'serene and monumental'


def build_image_report_from_facts(liked_building_ids, disliked_building_ids=None):
    """FULL-REPORT-IMG-1: build a pseudo persona report for generate_persona_image
    from Python-computed taste facts ONLY (no LLM, no stored final_report), so
    the persona image can start generating in parallel with the report.

    Returns the dict shape generate_persona_image reads --
    {dominant_styles, dominant_programs, dominant_materials, one_liner} -- or
    None when none of the ids resolve to a publishable building row.

    Each dominant_* list is led by the values of the `like` facts on the
    matching axis (compute_taste_facts: strongest liked-vs-shown signal),
    then topped up with the most frequent value among LIKED buildings so a
    short swipe session (no fact clears its thresholds) still yields a
    grounded prompt. `one_liner` is a deterministic phrase from the liked
    atmosphere (fallback color_tone) values -- no LLM call.
    """
    liked_building_ids = list(liked_building_ids or [])
    disliked_building_ids = list(disliked_building_ids or [])
    if not liked_building_ids:
        return None

    all_ids = list(dict.fromkeys(liked_building_ids + disliked_building_ids))
    rows = _fetch_taste_rows(all_ids)
    if not rows:
        return None
    rows_by_id = {r['canonical_bld_id']: r for r in rows if r.get('canonical_bld_id')}

    taste_facts = compute_taste_facts(
        rows_by_id, liked_building_ids, disliked_building_ids, settings.RECOMMENDATION,
    )
    like_facts = [f for f in taste_facts.get('facts', []) if f.get('polarity') == 'like']

    liked_unique = list(dict.fromkeys(liked_building_ids))

    def _top_values(axis, limit):
        values = [f['value'] for f in like_facts if f.get('axis') == axis]
        counter = Counter()
        for bid in liked_unique:  # ordered iteration keeps ties deterministic
            row = rows_by_id.get(bid)
            if row:
                for value in sorted(extract_axis_values(row, axis)):
                    counter[value] += 1
        for value, _count in counter.most_common():
            if value not in values:
                values.append(value)
        return values[:limit]

    atmosphere = _top_values('atmosphere', 2) or _top_values('color_tone', 2)
    return {
        'dominant_styles': _top_values('style', 1),
        'dominant_programs': _top_values('program', 1),
        'dominant_materials': _top_values('material_visual', 3),
        'one_liner': ', '.join(atmosphere) if atmosphere else _FACTS_IMAGE_DEFAULT_ATMOSPHERE,
    }


def generate_persona_image(report):
    """
    Generate an AI architecture image from a persona report using Gemini-native
    image generation (response_modalities=['TEXT','IMAGE']).

    Falls back from settings.GEMINI_IMAGE_MODEL to settings.GEMINI_IMAGE_MODEL_FALLBACK
    on model rejection.  Output is converted to WebP when settings.GEMINI_IMAGE_FORMAT
    == 'webp' (default) using Pillow.

    Returns {'image_data': base64_str, 'mime_type': str, 'prompt': str} or None on
    failure.  Emits 'persona_image_timing' event with latency + outcome.
    """
    from apps.recommendation import services as _svc  # noqa: PLC0415

    if not report:
        return None

    t_img_start = time.perf_counter()
    used_model = None
    outcome = 'none'

    try:
        style = (report.get('dominant_styles') or ['Contemporary'])[0]
        program = (report.get('dominant_programs') or ['Housing'])[0]
        materials = ', '.join(report.get('dominant_materials') or ['concrete'])
        one_liner = report.get('one_liner') or 'serene and monumental'

        prompt = (
            f"A photorealistic architectural photograph of a building. "
            f"{style} style, {program} typology, atmosphere: {one_liner}. "
            f"Materials: {materials}. "
            f"Professional architectural photography, golden hour lighting, "
            f"high quality, 8k resolution. Wide 16:9 cinematic aspect ratio."
        )

        client = _svc._get_client()

        raw, native_mime, used_model = _gen_native(client, prompt)
        if raw is None:
            outcome = 'model_failure'
            return None

        if settings.GEMINI_IMAGE_FORMAT == 'webp':
            out, mime = _to_webp(raw)
            if mime is None:
                # Pillow conversion failed — use native bytes + native mime
                mime = native_mime
                outcome = 'convert_fallback'
            else:
                outcome = 'success'
        else:
            out, mime = raw, native_mime
            outcome = 'success'

        return {
            'image_data': base64.b64encode(out).decode('utf-8'),
            'mime_type': mime,
            'prompt': prompt,
        }
    except Exception as e:
        logger.error('generate_persona_image error: %s: %s', type(e).__name__, e)
        outcome = 'model_failure'
        return None
    finally:
        gemini_image_ms = round((time.perf_counter() - t_img_start) * 1000, 2)
        _svc.event_log.emit_event(
            'persona_image_timing',
            session=None,
            user=None,
            gemini_image_ms=gemini_image_ms,
            model=used_model,
            outcome=outcome,
        )
