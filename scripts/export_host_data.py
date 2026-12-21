"""Offline conversion of an existing BEI-X backup for a future relational host.

No network, provider credentials, administrator password hashes or sessions.
The result contains PRIVATE drafts, guest records and guest password hashes.
Never put the result in the repository, static site, or a public object store.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.backup_site import restore
from server.app import Store, MAX_FILE, MAX_STORAGE, sniff
from server.design import read_design
from server.dialogue_ai import validate_backup

FORMAT = 'beix-private-host-export-v1'
MEDIA_CHUNK = 512 * 1024
HEX64 = re.compile(r'[0-9a-f]{64}')
ALLOWED_STATUS = {'public', 'pending', 'hidden', 'deleted'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(',', ':')).encode('utf-8')


def valid_guest(row):
    if not (type(row['id']) is str and re.fullmatch(r'[0-9a-f]{24}', row['id'])
            and type(row['nickname']) is str and 1 <= len(row['nickname']) <= 40
            and type(row['body']) is str and 1 <= len(row['body']) <= 2000
            and type(row['secret']) is int and row['secret'] in (0, 1)
            and type(row['salt']) is str and re.fullmatch(r'[0-9a-f]{32}', row['salt'])
            and type(row['hash']) is str and re.fullmatch(r'[0-9a-f]{128}', row['hash'])
            and row['status'] in ALLOWED_STATUS
            and type(row['reply']) is str and len(row['reply']) <= 2000
            and type(row['created']) is str and len(row['created']) <= 64):
        raise ValueError('Invalid guest record')
    created = datetime.fromisoformat(row['created'])
    if created.tzinfo is None:
        raise ValueError('Guest timestamp requires timezone')
    row['secret'] = bool(row['secret'])
    return row


def export(backup_path, output_path):
    """Read a verified existing backup and produce an exclusive private ZIP."""
    output = Path(output_path)
    if not output.name.endswith('.backup.zip'):
        raise ValueError('Use a .backup.zip suffix (excluded from version control)')
    for public_dir in (ROOT / 'dist', ROOT / 'prototype', ROOT / 'public'):
        if output.resolve().is_relative_to(public_dir.resolve()):
            raise ValueError('Never export private data to a public directory')
    if output.exists():
        raise FileExistsError('Output already exists')
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / 'restored'
        restore(backup_path, local)
        store = Store(local)  # initialize only missing legacy tables in temporary copy
        try:
            db = store.db
            db.execute('PRAGMA trusted_schema=OFF')
            validate_backup(db)
            if db.execute('SELECT COUNT(*) FROM admin').fetchone()[0] or db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]:
                raise ValueError('Administrator credentials and sessions prohibited')
            ai = dict(db.execute('SELECT revision,config,history,day,used FROM dialogue_ai WHERE id=1').fetchone())
            for key in ('config', 'history'):
                ai[key] = json.loads(ai[key])
            approval = db.execute('SELECT approval FROM settings WHERE id=1').fetchone()[0]
            if type(approval) is not int or approval not in (0, 1):
                raise ValueError('Invalid guestbook settings')
            guests = [valid_guest(dict(row)) for row in db.execute(
                'SELECT id,nickname,body,secret,salt,hash,status,reply,created FROM guest ORDER BY id')]
            media = []
            total = 0
            for row in db.execute('SELECT id,mime,size FROM media ORDER BY id'):
                if not HEX64.fullmatch(row['id']) or not 0 < row['size'] <= MAX_FILE:
                    raise ValueError('Invalid media row')
                raw = (local / 'media' / row['id']).read_bytes()
                total += len(raw)
                if len(raw) != row['size'] or digest(raw) != row['id'] or not sniff(row['mime'], raw) or total > MAX_STORAGE:
                    raise ValueError('Invalid media contents')
                chunks = [
                    {'index': i // MEDIA_CHUNK, 'size': len(raw[i:i + MEDIA_CHUNK]),
                     'sha256': digest(raw[i:i + MEDIA_CHUNK])}
                    for i in range(0, len(raw), MEDIA_CHUNK)
                ]
                media.append({**dict(row), 'chunks': chunks})
            records = {
                'site': store.site(), 'design': read_design(db),
                'environment': store.environment(), 'dialogue_ai': ai,
                'settings': {'approval': bool(approval)}, 'guests': guests,
                'media': media,
            }
            record_bytes = canonical(records)
            manifest = {
                'format': FORMAT, 'private': True,
                'records_sha256': digest(record_bytes),
                'records_size': len(record_bytes),
                'media_bytes': total, 'media_count': len(media),
                'guest_count': len(guests),
                'chunk_max_bytes': MEDIA_CHUNK,
            }
            # Existing files must never be overwritten. A failed export is removed.
            fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                with os.fdopen(fd, 'wb') as target, ZipFile(target, 'w', ZIP_DEFLATED) as archive:
                    archive.writestr('manifest.json', canonical(manifest))
                    archive.writestr('records.json', record_bytes)
                    for item in media:
                        with (local / 'media' / item['id']).open('rb') as source:
                            for chunk in item['chunks']:
                                raw = source.read(chunk['size'])
                                if digest(raw) != chunk['sha256']:
                                    raise ValueError('Media changed during export')
                                archive.writestr(f"media/{item['id']}/{chunk['index']:04d}.bin", raw)
                            if source.read(1):
                                raise ValueError('Media changed during export')
            except BaseException:
                output.unlink(missing_ok=True)
                raise
            return manifest
        finally:
            store.db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('existing_backup')
    parser.add_argument('private_output')
    args = parser.parse_args()
    result = export(args.existing_backup, args.private_output)
    # Only counts; never print contents, names, hashes or password data.
    print(f"Private export written: {result['guest_count']} guest records, "
          f"{result['media_count']} media files, {result['media_bytes']} media bytes")
