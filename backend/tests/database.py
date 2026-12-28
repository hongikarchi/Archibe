"""The database behind the tests, for every app.

`configure_test_databases` (called by backend/conftest.py) picks it: SQLite in memory
by default, or with `TEST_ON_POSTGRES=1` the PostgreSQL that `DB_*` names, and only if
that is on this computer. pytest-django creates and drops a database there, and
`make test-local` passes the address of an online one.
"""
import json
from contextlib import contextmanager

import pytest
from django.db.backends.signals import connection_created

ON_POSTGRES = 'TEST_ON_POSTGRES'
LOCAL_HOSTS = ('localhost', '127.0.0.1')


def configure_test_databases(databases, environ):
    """Point settings.DATABASES at the test database (in place).

    Must run before django.setup(): loading the models creates the 'default' connection
    object, and a change after that no longer reaches it.
    """
    switch = environ.get(ON_POSTGRES, '')
    if switch not in ('', '0', '1'):
        raise RuntimeError(f'{ON_POSTGRES} must be 1 (PostgreSQL) or 0 (SQLite).')
    if switch == '1':
        default = databases['default']
        if default['HOST'] not in LOCAL_HOSTS:
            # The address itself stays out of the message: CI logs are public.
            raise RuntimeError(
                f'{ON_POSTGRES}=1 needs DB_HOST to be {" or ".join(LOCAL_HOSTS)}. '
                'Tests never run against a database on another computer.')
    else:
        default = {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}
        connection_created.connect(_add_postgres_functions)
    databases['default'] = default
    # Same server as 'default', whatever BUILDINGS_DB_* says.
    databases['buildings'] = {**default, 'TEST': {'MIRROR': 'default'}}


def _add_postgres_functions(connection, **kwargs):
    """The board lists count like_vectors with a PostgreSQL function SQLite lacks."""
    if connection.vendor == 'sqlite':
        connection.connection.create_function(
            'jsonb_array_length', 1,
            lambda value: None if value is None else len(json.loads(value)),
            deterministic=True,
        )


@contextmanager
def refused_by(*words):
    """The database itself refuses the write, and its message has all `words`: the kind
    of rule ('unique', 'check') and the rule's name or its columns."""
    from django.db import IntegrityError, transaction
    with pytest.raises(IntegrityError) as refusal, transaction.atomic():
        yield
    message = str(refusal.value).lower()
    assert all(word in message for word in words), message
