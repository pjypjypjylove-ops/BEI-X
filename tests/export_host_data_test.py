"""Offline migration regression tests. All data is synthetic."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
import wave
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.backup_site import backup
from scripts.export_host_data import export, MEDIA_CHUNK, FORMAT
from server.app import Store
from server import dialogue_ai


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'data')
        self.addCleanup(self.store.db.close)
        self.src = self.root / 'source.backup.zip'
        self.dest = self.root / 'converted.backup.zip'

    def fixture(self):
        s = self.store
        s.setup('synthetic-password')
        s.login('synthetic-password', 'test')
        site = s.site()
        site['draft']['profiles']['beili']['name'] = '비공개 테스트'
        s.save(site)
        s.db.execute('UPDATE settings SET approval=1')
        guest = s.guest_create(dict(nickname='테스트', body='비공개 본문', secret=True,
                                    password='synthetic-guest-password'), 'test')
        s.db.execute('UPDATE guest SET reply=? WHERE id=?', ('테스트 답변', guest['id']))
        config = dialogue_ai.default_config()
        config['beili'] = '실험 기록 담당'
        dialogue_ai.save_config(s.db, {'revision': 0, 'config': config})
        dialogue_ai.reserve(s.db)
        dialogue_ai.record(s.db, {'kind':'beili','situation':'실험 기록','previous':''},
                           [{'speaker':'beili','text':'기록 완료.'}])
        buf = BytesIO()
        with wave.open(buf, 'wb') as sound:
            sound.setnchannels(1)
            sound.setsampwidth(1)
            sound.setframerate(16000)
            sound.writeframes(bytes(MEDIA_CHUNK + 123))
        self.raw = buf.getvalue()
        self.media_id = hashlib.sha256(self.raw).hexdigest()
        (s.media / self.media_id).write_bytes(self.raw)
        s.db.execute('INSERT INTO media VALUES(?,?,?)',
                     (self.media_id, 'audio/wav', len(self.raw)))
        s.db.commit()
        self.guest = dict(s.guest(guest['id']))
        backup(s.path, self.src)

    def test_preserves_private_state_and_excludes_admin(self):
        self.fixture()
        manifest = export(self.src, self.dest)
        with ZipFile(self.dest) as z:
            records_raw = z.read('records.json')
            records = json.loads(records_raw)
            self.assertEqual(manifest['format'], FORMAT)
            self.assertTrue(manifest['private'])
            self.assertEqual(manifest['records_sha256'], hashlib.sha256(records_raw).hexdigest())
            self.assertEqual(records['site'], self.store.site())
            self.assertEqual(records['site']['public']['profiles']['beili']['name'], 'Beili')
            self.assertEqual(records['site']['draft']['profiles']['beili']['name'], '비공개 테스트')
            self.assertEqual(records['environment'], self.store.environment())
            self.assertEqual(records['settings'], {'approval': True})
            self.assertEqual(records['guests'], [{**self.guest, 'secret': True}])
            self.assertEqual(records['dialogue_ai']['used'], 1)
            self.assertEqual(records['dialogue_ai']['history'][0]['lines'][0]['text'], '기록 완료.')
            self.assertEqual(records['dialogue_ai']['revision'], 1)
            self.assertEqual(records['design']['revision'], 0)
            self.assertEqual(set(records), {'site','design','environment','dialogue_ai','settings','guests','media'})
            admin_hash = self.store.db.execute('SELECT hash FROM admin').fetchone()[0]
            token_hash = self.store.db.execute('SELECT token FROM sessions').fetchone()[0]
            self.assertNotIn(admin_hash.encode(), records_raw)
            self.assertNotIn(token_hash.encode(), records_raw)

    def test_chunk_checksums_and_permissions(self):
        self.fixture()
        manifest = export(self.src, self.dest)
        with ZipFile(self.dest) as z:
            item = json.loads(z.read('records.json'))['media'][0]
            chunks = []
            for chunk in item['chunks']:
                raw = z.read(f"media/{self.media_id}/{chunk['index']:04d}.bin")
                self.assertLessEqual(len(raw), MEDIA_CHUNK)
                self.assertEqual(len(raw), chunk['size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), chunk['sha256'])
                chunks.append(raw)
            self.assertEqual(len(chunks), 2)
            self.assertEqual(b''.join(chunks), self.raw)
            self.assertEqual(manifest['media_bytes'], len(self.raw))
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o600)
        before = self.dest.read_bytes()
        with self.assertRaises(FileExistsError):
            export(self.src, self.dest)
        self.assertEqual(self.dest.read_bytes(), before)

    def test_corrupt_backup_rejected(self):
        self.fixture()
        corrupt = self.root / 'broken.backup.zip'
        with ZipFile(self.src) as source, ZipFile(corrupt, 'w') as out:
            for name in source.namelist():
                data = source.read(name)
                out.writestr(name, data + b'X' if name.startswith('media/') else data)
        with self.assertRaises(ValueError):
            export(corrupt, self.dest)
        self.assertFalse(self.dest.exists())

    def test_invalid_guest_rejected(self):
        self.fixture()
        self.store.db.execute("UPDATE guest SET hash='invalid'")
        self.store.db.commit()
        self.src.unlink()
        backup(self.store.path, self.src)
        with self.assertRaises(ValueError):
            export(self.src, self.dest)
        self.assertFalse(self.dest.exists())

    def test_public_location_rejected(self):
        self.fixture()
        with self.assertRaises(ValueError):
            export(self.src, Path(__file__).resolve().parents[1] / 'dist' / 'private.backup.zip')
        with self.assertRaises(ValueError):
            export(self.src, self.root / 'public.zip')


if __name__ == '__main__':
    unittest.main()
