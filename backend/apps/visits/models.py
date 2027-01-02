"""Visit counts per social channel, kept as daily sums only (VISIT-SOURCES-669).

What is counted:
- A visit is one browser tab, from opening to closing. The browser sends each step
  at most once per visit.
- login / report / follow belong to the visit in which they happen, so a sign-in on a
  later visit counts under that later visit's source.
- `day` is the Korean day on which the step happened.
- Sums are not unique people. Moving from an in-app browser to Safari / Chrome counts
  two visits, but the later steps once.

Why: docs/decisions/2027-01-02-visit-counts.md
"""
from zoneinfo import ZoneInfo

from django.db import connections, models
from django.utils import timezone

SOURCES = ('instagram', 'youtube', 'x', 'threads', 'tistory', 'unknown')
STEPS = ('visit', 'login', 'report', 'follow')
_KOREA = ZoneInfo('Asia/Seoul')


def korean_today():
    return timezone.now().astimezone(_KOREA).date()


class VisitCount(models.Model):
    # Four columns only. No created_at / updated_at: a time on a row with count 1
    # would trace one person.
    pk = models.CompositePrimaryKey('day', 'source', 'step')
    day = models.DateField()
    source = models.CharField(max_length=16)
    step = models.CharField(max_length=8)
    count = models.PositiveIntegerField(default=0)


def add_one(source, step):
    """Add 1 to today's sum in one atomic statement (PostgreSQL and SQLite)."""
    table = VisitCount._meta.db_table
    with connections['default'].cursor() as cursor:
        cursor.execute(
            f'INSERT INTO {table} (day, source, step, count) VALUES (%s, %s, %s, 1) '
            f'ON CONFLICT (day, source, step) DO UPDATE SET count = {table}.count + 1',
            [korean_today(), source, step],
        )
