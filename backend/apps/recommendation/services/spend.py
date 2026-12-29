"""Daily totals for paid AI calls, for all accounts together.

The numbers are settings.PAID_CALLS_PER_DAY. A day is a UTC day.
"""
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from . import _gemini


class DailySpendReached(RuntimeError):
    """Today's total for this kind of paid call is used up."""


def take(kind):
    """Count one paid call; raise when the total of the day is reached."""
    key = f'paid:{kind}:{timezone.now():%Y%m%d}'
    cache.add(key, 0, 90000)  # 25 hours: outlives its day
    if cache.incr(key) > settings.PAID_CALLS_PER_DAY[kind]:
        raise DailySpendReached(f'daily total of {kind} calls reached')


def counted_call(func, *args, **kwargs):
    """Every paid text and image call passes here: count it, then make it.

    A retry inside the call is not counted again.
    """
    image_models = (settings.OPENAI_IMAGE_MODEL, settings.GEMINI_IMAGE_MODEL, settings.GEMINI_IMAGE_MODEL_FALLBACK)
    take('image' if kwargs.get('model') in image_models else 'text')
    return _gemini._retry_gemini_call(func, *args, **kwargs)
