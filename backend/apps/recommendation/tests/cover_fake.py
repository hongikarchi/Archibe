"""Fake 'buildings' connection for the views that show one cover per building."""
import re
import sqlite3
from unittest.mock import patch

from django.db import connections

ARCHITECT = 'arch_000001'

# (display_cover_url, cover_image_url_default, the picture that must be shown)
COVERS = [
    ('https://a/display.jpg', 'https://a/default.jpg', 'https://a/display.jpg'),
    (None, 'https://a/default.jpg', 'https://a/default.jpg'),
    ('', 'https://a/default.jpg', 'https://a/default.jpg'),
]


class _Cursor:
    """One building by ARCHITECT. The view's own select list runs on it in SQLite, so the
    cover is the one its SQL picks; the PostgreSQL-only rest of the query does not run."""

    def __init__(self, display, default):
        self.row = {
            'canonical_bld_id': 'bld_1', 'unnested_id': ARCHITECT,
            'display_cover_url': display, 'cover_image_url_default': default,
            **dict.fromkeys((
                'name', 'architect_names', 'architect_canonical_ids', 'location_country',
                'location_city', 'project_year', 'program', 'year_kind')),
        }

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params):
        if 'cover_image_url_default' in sql:
            select = re.search(r'SELECT(?: DISTINCT ON \(\w+\))?(.*?)FROM', sql, re.S)[1]
            columns = ', '.join(f':{c} AS {c}' for c in self.row)
            with sqlite3.connect(':memory:') as db:
                self.rows = db.execute(f'SELECT {select} FROM (SELECT {columns})', self.row).fetchall()
            db.close()
        elif 'AS cnt' in sql:
            self.rows = [(ARCHITECT, 1)]
        elif 'COUNT(*)' in sql:
            self.rows = [(1,)]
        else:  # canonical_v2_architects
            self.rows = []

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


def building_with_covers(display, default):
    return patch.object(connections['buildings'], 'cursor', lambda: _Cursor(display, default))
