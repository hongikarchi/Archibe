"""Every place in backend/apps that can write ``User.email`` (the admin gate compares it).

Reads the source, so a new writer fails here before it ships. When this fails: read the
audit note in ``permissions.py``, make sure the new place cannot store an address its owner
did not verify, then add it to the note and to WRITERS.
"""
import ast
import re
from collections import Counter
from pathlib import Path

import pytest

APPS = Path(__file__).resolve().parents[2]

# (file, function) -> number of writes
WRITERS = {
    ('accounts/views/auth.py', '_create_social_user'): 1,
    # calls that hand an address on to _create_social_user
    ('accounts/views/auth.py', 'GoogleLoginView.post'): 1,
    ('accounts/views/auth.py', 'KakaoLoginView.post'): 1,
    ('accounts/views/auth.py', 'NaverLoginView.post'): 1,
    ('accounts/views/auth.py', 'GuestPromoteView.post'): 1,
    ('accounts/views/auth.py', 'LinkEmailView.post'): 1,
    # always empty
    ('accounts/views/auth.py', 'GuestLoginView.post._create_guest'): 1,
    ('accounts/views/auth.py', 'RegisterView.post'): 1,
    # fixed addresses
    ('accounts/views/auth.py', 'DevLoginView.post'): 1,
    ('social/management/commands/seed_discovery.py', 'Command._seed'): 1,
    # test helper
    ('admin_dashboard/testing.py', 'make_operator_client'): 1,
}

_LOOKUPS = {'filter', 'exclude', 'get', 'Q'}
_USER_TABLE_SQL = re.compile(r'\b(update|insert\s+into)\s+"?auth_user\b', re.I)


def _name(node):
    return getattr(node, 'attr', None) or getattr(node, 'id', None)


def _is_email(node):
    return isinstance(node, ast.Constant) and node.value == 'email'


def _has_email_key(node):
    return isinstance(node, ast.Dict) and any(_is_email(k) for k in node.keys)


def _writes_email(node):
    if isinstance(node, ast.Attribute):  # x.email = ...
        return node.attr == 'email' and isinstance(node.ctx, ast.Store)
    if isinstance(node, ast.Call):
        if _name(node.func) == 'setattr':
            return len(node.args) > 1 and _is_email(node.args[1])
        if _name(node.func) in _LOOKUPS:
            return False
        return any(
            kw.arg == 'email'  # User(email=...), create_user(email=...), update(email=...)
            or (kw.arg in (None, 'defaults', 'create_defaults') and _has_email_key(kw.value))
            for kw in node.keywords)
    if isinstance(node, ast.ClassDef) and node.name == 'Meta':  # a ModelSerializer / ModelForm of User
        for stmt in node.body:
            if isinstance(stmt, ast.Assign) and _name(stmt.targets[0]) == 'model':
                value = stmt.value.func if isinstance(stmt.value, ast.Call) else stmt.value
                return _name(value) in ('User', 'get_user_model')
        return False
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and bool(_USER_TABLE_SQL.search(node.value))


def _find_writers(source):
    """Names of the functions / classes around each write, one entry per write."""
    found = []

    def walk(node, scope):
        if _writes_email(node):
            found.append('.'.join(scope))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = (*scope, node.name)
        for child in ast.iter_child_nodes(node):
            walk(child, scope)

    walk(ast.parse(source), ())
    return found


def test_no_new_writer_of_user_email():
    found = Counter()
    for path in APPS.rglob('*.py'):
        rel = path.relative_to(APPS)
        if 'tests' in rel.parts or 'migrations' in rel.parts:
            continue
        for scope in _find_writers(path.read_text(encoding='utf-8')):
            found[(rel.as_posix(), scope)] += 1
    assert dict(found) == WRITERS


@pytest.mark.parametrize('line', [
    'user.email = value',
    'user.email, x = value, 1',
    "setattr(user, 'email', value)",
    'User(username="a", email=value)',
    'User.objects.create_user("a", email=value)',
    'User.objects.filter(pk=1).update(email=value)',
    "User.objects.update_or_create(pk=1, defaults={'email': value})",
    "User.objects.create(**{'email': value})",
    "cursor.execute('UPDATE auth_user SET email = %s', [value])",
    'class Meta:\n        model = User',
    'class Meta:\n        model = get_user_model()',
])
def test_a_write_is_seen(line):
    assert _find_writers(f'def new_view():\n    {line}\n') == ['new_view']


@pytest.mark.parametrize('line', [
    'value = user.email',
    'User.objects.filter(email=value).first()',
    "info = {'email': value}",
    "value = info.get('email')",
    'class Meta:\n        model = UserProfile',
])
def test_a_read_is_not(line):
    assert _find_writers(f'def new_view():\n    {line}\n') == []
