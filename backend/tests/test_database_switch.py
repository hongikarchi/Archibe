"""The switch in tests/database.py that puts the tests on PostgreSQL."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.db import connection

from tests.database import ON_POSTGRES, configure_test_databases


def _databases(host):
    return {
        'default': {'ENGINE': 'django.db.backends.postgresql', 'HOST': host, 'NAME': 'app'},
        'buildings': {'ENGINE': 'django.db.backends.postgresql', 'HOST': 'db.invalid', 'NAME': 'bld'},
    }


@pytest.mark.django_db
def test_this_run_uses_the_database_the_switch_names():
    expected = 'postgresql' if os.environ.get(ON_POSTGRES) == '1' else 'sqlite'
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    assert connection.vendor == expected


@pytest.mark.parametrize('environ', [{}, {ON_POSTGRES: ''}, {ON_POSTGRES: '0'}])
def test_off_is_sqlite_whatever_the_address(environ):
    databases = _databases('db.invalid')
    configure_test_databases(databases, environ)
    assert {d['ENGINE'] for d in databases.values()} == {'django.db.backends.sqlite3'}
    assert 'db.invalid' not in str(databases)


@pytest.mark.parametrize('host', ['localhost', '127.0.0.1'])
def test_on_keeps_a_local_address_for_both_aliases(host):
    databases = _databases(host)
    configure_test_databases(databases, {ON_POSTGRES: '1'})
    assert {d['HOST'] for d in databases.values()} == {host}
    assert databases['buildings']['TEST'] == {'MIRROR': 'default'}


@pytest.mark.parametrize('host', [
    'db.invalid', '', '192.0.2.1', 'localhost.db.invalid', 'localhost,db.invalid',
])
def test_on_refuses_any_other_address(host):
    with pytest.raises(RuntimeError, match='another computer'):
        configure_test_databases(_databases(host), {ON_POSTGRES: '1'})


def test_an_unknown_value_is_refused():
    with pytest.raises(RuntimeError, match='must be 1'):
        configure_test_databases(_databases('localhost'), {ON_POSTGRES: 'true'})


def test_a_real_run_stops_before_the_first_test():
    run = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'tests/test_pagination.py'],
        cwd=Path(__file__).parent.parent, capture_output=True, text=True, timeout=60,
        env={**os.environ, ON_POSTGRES: '1', 'DB_HOST': 'db.invalid'},
    )
    output = run.stdout + run.stderr
    assert run.returncode != 0
    assert 'Tests never run against a database on another computer' in output
    assert 'passed' not in output and 'db.invalid' not in output
