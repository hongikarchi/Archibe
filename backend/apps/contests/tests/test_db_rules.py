"""The unique and CHECK rules of the contest tables refuse wrong rows in the database.

Contest.save() and ContestQuerySet refuse most of these first, so the rows go in through a
plain QuerySet, which has only the database behind it.
"""
from datetime import timedelta

import pytest
from django.db.models import QuerySet
from django.utils import timezone

from apps.contests.models import Contest, ContestInterest
from tests.database import refused_by

pytestmark = pytest.mark.django_db

HTTP_RULES = [
    ('source_url', 'contest_source_url_http'),
    ('listing_url', 'contest_listing_url_http'),
    ('poster_url', 'contest_poster_url_http'),
]


def _insert(**fields):
    [contest] = QuerySet(Contest).bulk_create([Contest(**{
        'title': 't', 'organizer': 'o',
        'submission_deadline': timezone.now() + timedelta(days=5), **fields,
    })])
    return contest


def test_import_key_is_unique_but_may_be_missing_twice():
    _insert(import_key='k1')
    _insert(import_key=None)
    _insert(import_key=None)
    with refused_by('unique', 'import_key'):
        _insert(import_key='k1')


@pytest.mark.parametrize('field, rule', HTTP_RULES)
def test_addresses_must_be_http(field, rule):
    for good in ('', 'http://example.com/', 'https://example.com/', 'HTTPS://EXAMPLE.COM/'):
        _insert(**{field: good})
    for bad in ('javascript:alert(1)', 'ftp://example.com/', 'example.com', ' https://example.com/'):
        with refused_by('check', rule):
            _insert(**{field: bad})
    contest = _insert()
    with refused_by('check', rule):
        QuerySet(Contest).filter(pk=contest.pk).update(**{field: 'javascript:alert(1)'})


def test_poster_may_be_missing():
    assert _insert(poster_url=None).pk


def test_published_needs_a_source():
    _insert(status='published', source_url='https://example.com/')
    draft = _insert(status='pending', source_url='')
    with refused_by('check', 'contest_published_has_source'):
        _insert(status='published', source_url='')
    with refused_by('check', 'contest_published_has_source'):
        QuerySet(Contest).filter(pk=draft.pk).update(status='published')


def test_interest_count_is_never_negative():
    contest = _insert()
    with refused_by('check', 'interest_count'):
        QuerySet(Contest).filter(pk=contest.pk).update(interest_count=-1)


def test_one_interest_per_person(user_a, user_b):
    contest = _insert()
    ContestInterest.objects.create(user=user_a[1], contest=contest)
    ContestInterest.objects.create(user=user_b[1], contest=contest)
    with refused_by('unique', 'user_id', 'contest_id'):
        ContestInterest.objects.create(user=user_a[1], contest=contest)
