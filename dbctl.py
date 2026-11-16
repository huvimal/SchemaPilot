"""Dedicated user-owned PostgreSQL cluster; never edits system databases/services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import urllib.request
import zipfile
import time

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / 'private'
DATA = PRIVATE / 'pgdata'
BIN = PRIVATE / 'postgres/pgsql/bin'
URL = 'https://get.enterprisedb.com/postgresql/postgresql-17.12-1-windows-x64-binaries.zip'


def config():
    return json.loads((PRIVATE / 'db.json').read_text(encoding='utf-8'))


def call(name, *args):
    subprocess.run([str(BIN / (name + '.exe')), *map(str, args)], check=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)


def prepare():
    PRIVATE.mkdir(exist_ok=True)
    if not (BIN / 'initdb.exe').exists():
        archive = PRIVATE / 'postgres-17.12.zip'
        if not archive.exists():
            with urllib.request.urlopen(URL, timeout=120) as r, archive.with_suffix('.part').open('wb') as f:
                for chunk in iter(lambda: r.read(1024 * 1024), b''):
                    f.write(chunk)
            archive.with_suffix('.part').replace(archive)
        dest = (PRIVATE / 'postgres').resolve()
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                if not member.filename.startswith(('pgsql/bin/', 'pgsql/lib/', 'pgsql/share/')):
                    continue
                if not (dest / member.filename).resolve().is_relative_to(dest):
                    raise ValueError('Invalid archive path')
                z.extract(member, dest)
        (PRIVATE / 'postgres-artifact.json').write_text(json.dumps({'url': URL,
            'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'source': 'EDB official binary distribution; TLS download, no independent signed-checksum verification.'}, indent=2), encoding='utf-8')
    if not (PRIVATE / 'db.json').exists():
        settings = {'host': '127.0.0.1', 'port': 55432, 'dbname': 'schemapilot',
            'admin_user': 'schemapilot_admin', 'admin_password': secrets.token_urlsafe(32),
            'reader_user': 'schemapilot_reader', 'reader_password': secrets.token_urlsafe(32)}
        (PRIVATE / 'db.json').write_text(json.dumps(settings, indent=2), encoding='utf-8')
    settings = config()
    if not (DATA / 'PG_VERSION').exists():
        pw = PRIVATE / 'init-password.txt'
        pw.write_text(settings['admin_password'], encoding='utf-8')
        try:
            call('initdb', '-D', DATA, '-U', settings['admin_user'], '--pwfile', pw,
                 '--auth', 'scram-sha-256', '--encoding', 'UTF8', '--locale', 'C')
        finally:
            pw.unlink(missing_ok=True)
        with (DATA / 'postgresql.conf').open('a', encoding='utf-8') as f:
            f.write("\nlisten_addresses = '127.0.0.1'\nport = 55432\nmax_connections = 20\nshared_buffers = '64MB'\ntimezone = 'UTC'\n")
    print('Dedicated PostgreSQL cluster prepared. Credentials remain under ignored private/.', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['prepare', 'start', 'serve', 'stop', 'status'])
    args = p.parse_args()
    if args.action == 'prepare':
        prepare()
    elif args.action in ('start','serve'):
        if subprocess.run([str(BIN / 'pg_ctl.exe'), '-D', str(DATA), 'status'], capture_output=True).returncode == 0:
            print('Dedicated cluster already running')
        else:
            call('pg_ctl', '-D', DATA, '-l', PRIVATE / 'postgres.log', '-w', 'start')
        if args.action=='serve':
            print('Dedicated PostgreSQL running on 127.0.0.1:55432. Keep this terminal open; Ctrl+C stops this cluster.',flush=True)
            try:
                while True:time.sleep(1)
            except KeyboardInterrupt:
                call('pg_ctl','-D',DATA,'-m','fast','-w','stop')
    elif args.action == 'stop':
        call('pg_ctl', '-D', DATA, '-m', 'fast', '-w', 'stop')
    else:
        call('pg_ctl', '-D', DATA, 'status')
