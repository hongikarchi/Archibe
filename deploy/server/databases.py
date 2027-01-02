"""Prepares the databases on RDS, as its admin, who is no superuser. May be repeated: what is there stays.

Makes the logins with the made passwords and both databases, empty, then runs the marked part of trial-init.sql. That part lets the
admin join make_db_loader, which owns archi_data; at the end the admin is shut out again. Settings: `settings.py databases`.
"""
import os
import re
import subprocess
import sys

import psycopg2
from psycopg2.extensions import encrypt_password

admin = psycopg2.connect(dbname='postgres')   # address and login: PGHOST and the others, for psql too
admin.autocommit = True


def rows(sql, args=None):
    with admin.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall() if cur.description else None


def create_database(name, owner):
    if rows('SELECT 1 FROM pg_database WHERE datname = %s', (name,)):
        print(f'{name}: exists')
        return
    create = f"CREATE DATABASE {name} OWNER {owner} TEMPLATE template0 ENCODING 'UTF8' "
    wanted = "LOCALE_PROVIDER libc LC_COLLATE 'C.UTF-8' LC_CTYPE 'C.UTF-8'"
    try:
        rows(create + wanted)
    except psycopg2.Error as error:
        if 'locale name' not in str(error):
            raise
        # the same order, from PostgreSQL itself instead of the system's library
        wanted = "LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8' LC_COLLATE 'C' LC_CTYPE 'C'"
        rows(create + wanted)
    print(f'{name}: made with {wanted}')


def psql(sql):
    subprocess.run(['psql', '-qX', '-v', 'ON_ERROR_STOP=1', '-d', 'user_data'], input=sql, text=True, check=True)


with open('/trial-init.sql', encoding='utf-8') as f:
    script = f.read().partition('-- From here on:')[2].partition('\n')[2]
existing = {name for (name,) in rows('SELECT rolname FROM pg_roles')}


def login(match):   # only a verifier is sent: statements can end up in the server's log
    name = match[1]
    verifier = encrypt_password(os.environ[f'PASSWORD_{name.upper()}'], name, admin, 'scram-sha-256')
    return f"{'ALTER' if name in existing else 'CREATE'} ROLE {name} LOGIN PASSWORD '{verifier}';"


script, logins = re.subn(r"CREATE ROLE (\w+) +LOGIN PASSWORD 'local';", login, script)
before, made, after = script.partition('CREATE DATABASE archi_data OWNER make_db_loader;')
if logins != 3 or not made or "'local'" in script:
    sys.exit('STOPPED: trial-init.sql has changed, this script no longer understands it')
create_database('user_data', os.environ['PGUSER'])
psql(before)
create_database('archi_data', 'make_db_loader')
psql(after)
rows('REVOKE make_db_loader FROM CURRENT_USER')
print('logins and grants: done')
